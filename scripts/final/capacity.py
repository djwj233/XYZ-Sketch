"""Paired old/new comparisons on the same 30 full inputs, without success screening."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
from benchmark import HERE,ROOT,seed,save,sha,run,physical,build,resolve,CHECK
from measure import baseline

JOBS=ROOT/'scripts/jobs/optimized-parameters.jsonl'


def configs():
    return sorted({tuple(j['args'][2:-1]) for j in map(json.loads,JOBS.read_text().splitlines())
                   if j['d']==100000 and int(j['args'][3]) in (8,10)})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    p.add_argument('--baseline-source',type=Path,default=ROOT/'baseline-0a963d6')
    p.add_argument('--workers',type=int,default=4)
    args=p.parse_args()
    cpus=physical(args.workers)
    gen=build('dataset')
    exes={'original':baseline(args.baseline_source,ROOT/'results/build'),'revised':build('xyz')}
    out=args.out
    out.mkdir(parents=True,exist_ok=False)
    pairs=[(k,v) for k,v in json.loads((HERE/'inputs.json').read_text()).items() if v['d']==100000]
    cfgs=configs()
    save(out/'protocol.json',dict(inputs=sha(HERE/'inputs.json'),jobs=sha(JOBS),driver=sha(Path(__file__)),
         cpus=cpus,executables={k:sha(v) for k,v in exes.items()},configs=cfgs))
    def worker(cpu,tasks):
        for k,info in tasks:
            i=info['trial']
            path=resolve(args.data_root,k,info,gen)
            rnd=seed('capacity',i)
            order=random.Random(rnd)
            cfg_order=cfgs[:]
            order.shuffle(cfg_order)
            with (out/f'{i}.jsonl').open('x') as f:
                for cfg in cfg_order:
                    pair=list(exes)
                    order.shuffle(pair)
                    hashes=set()
                    for name in pair:
                        r,=run([exes[name],'--run',path,*cfg,rnd],cpu)
                        hashes.add(tuple(r[k] for k in CHECK))
                        print(json.dumps(dict(variant=name,trial=i,input_sha256=info['sha256'],cfg=cfg,
                                              seed=rnd,**r)),file=f,flush=True)
                    if len(hashes)!=1: raise ValueError('optimization changed a directed result or wire state')
            print(i,flush=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        jobs=[pool.submit(worker,cpu,pairs[j::len(cpus)]) for j,cpu in enumerate(cpus)]
        for job in jobs:job.result()

if __name__=='__main__':main()
