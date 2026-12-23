"""Counterbalanced first attempts. One fresh process per method, pinned to the same CPU."""
import argparse
import itertools
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/final'))
from benchmark import CHECK, PROFILES, build, resolve, save, sha
from run_measurements import parse

D = 100000

def plan():
    rng = random.Random(3223)
    trials = list(range(35,65))
    rng.shuffle(trials)
    orders = list(itertools.permutations(('xyz','scan','queue')))
    for block in range(5):
        rng.shuffle(orders)
        yield from zip(trials[block*6:block*6+6],orders)

def measure(cmd, cpu):
    # wait4 reports the peak RSS of this process, including the untimed input read.
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        with subprocess.Popen(['taskset','-c',str(cpu),*map(str,cmd)],stdout=stdout,stderr=stderr) as p:
            _,status,usage = os.wait4(p.pid,0)
            p.returncode = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)
        stdout.seek(0)
        stderr.seek(0)
        diag = stderr.read().decode()
        if p.returncode:
            raise RuntimeError(diag)
        row, = parse(stdout.read().decode())
        row['peak_rss_kib'] = usage.ru_maxrss
        if '--work-limit' in cmd:
            row['work'] = json.loads(diag)
        else:
            row['visits'],row['peeled'],row['queue_bytes'] = map(int,diag.split())
        if row['affinity'] != str(cpu):
            raise ValueError('CPU mismatch')
        return row

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    p.add_argument('--cpu',type=int,default=10)
    a=p.parse_args()
    if a.cpu not in os.sched_getaffinity(0):
        p.error('choose an available CPU')
    exes={k:build(k) for k in ('xyz','iblt-compact-only','dataset')}
    inputs=json.loads((ROOT/'scripts/final/inputs.json').read_text())
    files={v['trial']:(key,v) for key,v in inputs.items() if v['d']==D}
    a.out.mkdir(parents=True,exist_ok=False)
    save(a.out/'protocol.json',dict(plan=list(plan()),cpu=a.cpu,script=sha(Path(__file__)),
         executables={k:sha(v) for k,v in exes.items()},profiles=PROFILES[D],
         compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0]))
    with (a.out/'runs.jsonl').open('x') as f:
        for i,order in plan():
            key,info=files[i]
            path=resolve(a.data_root,key,info,exes['dataset'])
            ref=json.loads((ROOT/f'results/final/full/{D}-{i}.json').read_text())
            if ref['input_sha256']!=info['sha256']: raise ValueError('wrong input')
            for method in order:
                base='xyz' if method=='xyz' else 'iblt_sc'
                r=ref['rows'][base][0]
                m,k,z,alpha=PROFILES[D][base]
                if base=='xyz':
                    cmd=[exes['xyz'],'--run',path,k,6,'circular',m,alpha,z,r['seed'],'--work-limit',D]
                else:
                    cmd=[exes['iblt-compact-only'],path,base,m,k,z,r['seed'],1,0,method]
                row=measure(cmd,a.cpu)
                if any(row[k]!=r[k] for k in CHECK):
                    raise ValueError(f'trace mismatch {i} {method}')
                print(json.dumps(dict(trial=i,method=method,seed=r['seed'],input_sha256=info['sha256'],**row)),file=f,flush=True)
            print(i,order,flush=True)

if __name__=='__main__':
    main()
