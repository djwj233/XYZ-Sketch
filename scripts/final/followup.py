"""Independent follow-up after the original SC budget missed at one million."""
import argparse
import csv
import json
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from benchmark import (ROOT,HERE,PROFILES,PLAN,METHODS,seed,build,save,sha,resolve,
                       physical,attempt,schedule)
from reliability import HEADER

D=1000000
SC=1070000
COUNT=100


def keys(i):
    return ['followup',D,i,D//2,seed('new-holdout',D,i),seed('new-decoder',D,i),0]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    args=p.parse_args()
    cpus=physical(args.workers)
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    exes={name:build(name) for name in ('xyz','iblt-compact','paired-recovery','dataset')}
    # Only this standalone process uses the supplementary profile.
    PROFILES[D]['iblt_sc']=[SC,5,51,0]
    meta=dict(protocol=sha(HERE/'protocol.json'),script=sha(Path(__file__)),inputs=sha(HERE/'inputs.json'),
              d=D,profile=PROFILES[D],fresh_trials=COUNT,cpus=cpus,
              executables={k:sha(v) for k,v in exes.items()})
    header=out/'protocol.json'
    if header.exists():
        if meta!=json.loads(header.read_text()): raise ValueError('incompatible protocol')
    else: save(header,meta)
    pairs=[(k,v) for k,v in json.loads((HERE/'inputs.json').read_text()).items() if v['d']==D]
    random.Random(223).shuffle(pairs)
    def worker(cpu,j,tasks):
        for k,v in tasks:
            i=v['trial']
            f=out/f'full-{i}.json'
            if f.exists():continue
            path=resolve(args.data_root,k,v,exes['dataset'])
            rr={name:[attempt(exes,path,D,i,cpu,name,0)] for name in schedule(D,i)}
            for name,seq in rr.items():
                if not seq[0]['success']: seq.append(attempt(exes,path,D,i,cpu,name,1))
            save(f,dict(d=D,trial=i,cpu=cpu,input_sha256=v['sha256'],rows=rr))
            print('timing',i,flush=True)
        m,_,z,a=PROFILES[D]['xyz']
        cmd=['taskset','-c',cpu,exes['paired-recovery'],D,D//2,m,z,a,
             PROFILES[D]['external_iblt'][0],SC,5,51]
        for i in range(j,COUNT,len(cpus)):
            f=out/f'recovery-{i}.json'
            if f.exists():continue
            key=keys(i)
            data=' '.join(map(str,key[4:]))+'\n'
            row=subprocess.check_output(list(map(str,cmd)),input=data,text=True).strip().split(',')
            if len(row)!=3:raise ValueError(row)
            save(f,dict(zip(HEADER,key+row)))
            print('recovery',i,flush=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        jobs=[pool.submit(worker,cpu,j,pairs[j::len(cpus)]) for j,cpu in enumerate(cpus)]
        for job in jobs:job.result()

if __name__=='__main__':main()
