"""Evaluate every parameter point on the same 100 archived full evaluation pairs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path

from ablation import balanced_order, HERE, ROOT, build, fresh, resolve, run, save, sha


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--workers',type=int,default=8)
    args=parser.parse_args()
    cpus=sorted(os.sched_getaffinity(0))[:args.workers]
    if len(cpus)!=args.workers or args.workers<1:
        parser.error('invalid worker count')
    out=fresh('parameter-check',args.out)
    exe,gen=build('xyz'),build('dataset')
    inputs=json.loads((HERE/'ablation-inputs.json').read_text())
    cases=[(k,v) for k,v in inputs.items() if v['stage']=='evaluation_epoch0' and v['d']==100000]
    jobs=ROOT/'scripts/jobs/optimized-parameters.jsonl'
    configs=sorted({tuple(r['args'][2:-1]) for r in map(json.loads,jobs.read_text().splitlines()) if r['d']==100000})
    assert len(cases)==100 and len(configs)==12
    save(out/'protocol.json',dict(jobs=sha(jobs),binary=sha(exe),cpus=cpus,
         order='balanced_order, seed=223, trial ID',cohort='evaluation_epoch0',inputs=sha(HERE/'ablation-inputs.json'),configs=configs))
    def check(item):
        i,(key,info)=item
        data=resolve(args.data_root,key,info,gen)
        seed=int(info['sha256'][:16],16)
        rows=[]
        for cfg in balanced_order(configs,info['trial'],223):
            k,ell,mode,cells,a,z=cfg
            result=run([exe,'--run',data,*cfg,seed],cpus[i%len(cpus)])[0]
            rows.append(dict(trial=info['trial'],k=int(k),ell=int(ell),M=int(cells),
                             seed=seed,**result))
        return rows
    with (out/'raw.jsonl').open('x') as f,ThreadPoolExecutor(len(cpus)) as pool:
        for i,rows in enumerate(pool.map(check,enumerate(cases))):
            for r in rows:
                print(json.dumps(r),file=f,flush=True)
            if i%10==9:
                print(i+1,'of',len(cases),flush=True)


if __name__=='__main__':
    main()
