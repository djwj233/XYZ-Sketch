"""Matched preparation: measure first attempts with one and twelve workers."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import os
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/final'))
from benchmark import CHECK, METHODS, attempt, build, physical, resolve, schedule, sha, save

D = 100000


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    p.add_argument('--serial-cpu',type=int,default=10)
    p.add_argument('--workers',type=int,default=12)
    args=p.parse_args()
    if args.serial_cpu not in os.sched_getaffinity(0) or args.workers<2:
        p.error('choose an available serial CPU and at least two parallel workers')
    stages={'serial':[args.serial_cpu], 'parallel':physical(args.workers)}
    inputs=json.loads((ROOT/'scripts/final/inputs.json').read_text())
    exes={'xyz':build('xyz'),'iblt-compact':build('iblt-compact-only')}
    gen=build('dataset')
    paths={v['trial']:resolve(args.data_root,key,v,gen)
           for key,v in inputs.items() if v['d']==D}
    ids=list(range(35,65))
    if sorted(paths)!=ids: raise ValueError('incomplete input cohort')
    out=args.out
    out.mkdir(parents=True,exist_ok=False)
    save(out/'protocol.json',dict(cpus=stages,d=D,trials=ids,script=sha(Path(__file__)),
         executables={k:sha(v) for k,v in exes.items()},
         timing='first attempt only, original relative order; no codec warm-up; verify IBLT roundtrip after timing'))
    for stage,cpus in stages.items():
        def worker(cpu,part):
            for i in part:
                ref=json.loads((ROOT/f'results/final/full/{D}-{i}.json').read_text())
                rows={}
                for name in schedule(D,i):
                    if name not in METHODS: continue
                    r=attempt(exes,paths[i],D,i,cpu,name,0)
                    if any(r[k]!=ref['rows'][name][0][k] for k in CHECK):
                        raise ValueError(f'trace differs at {stage} {i} {name}')
                    rows[name]=r
                save(out/f'{stage}-{i}.json',dict(trial=i,cpu=cpu,rows=rows,input_sha256=ref['input_sha256']))
                print(stage,i,flush=True)
        with ThreadPoolExecutor(len(cpus)) as pool:
            tasks=[pool.submit(worker,cpu,ids[j::len(cpus)]) for j,cpu in enumerate(cpus)]
            for task in tasks:task.result()

if __name__=='__main__': main()
