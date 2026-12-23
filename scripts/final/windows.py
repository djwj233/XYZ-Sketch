"""Paired IPv4 experiments with a known size, a fixed initial guess, or a factor-two error."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import subprocess
import tempfile

from benchmark import ROOT, HERE, PROFILES, METHODS, seed, build, sha, save, physical
from routeviews import trial
from snapshots import CACHE, pairs

REV=HERE.parent/'revision'
REPETITIONS={'known':3,'fixed500':3,'half':1,'double':1}
LIMIT=7


def estimate(policy,d):
    if policy=='fixed500': return 500
    return {'known':d,'half':(d+1)//2,'double':2*d}[policy]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,default=2)
    args=p.parse_args()
    cpus=physical(args.workers)
    paths={}
    for f in json.loads((REV/'snapshots.json').read_text())['files']:
        path=(CACHE/f['file']).with_suffix('.keys')
        if sha(path)!=f['keys_sha256']: raise ValueError('wrong snapshot')
        paths[f['file']]=path
    exes={name:build(name) for name in ('xyz','iblt-compact')}
    out=args.out
    out.mkdir(parents=True,exist_ok=False)
    prep=ROOT/'results/build/prefix_pair_v2'
    subprocess.run(['g++','-std=gnu++17','-O3','-DNDEBUG',str(REV/'prefix_pair.cpp'),
                    '-lcrypto','-o',str(prep)],check=True)
    save(out/'protocol.json',dict(protocol=sha(HERE/'protocol.json'),repetitions=REPETITIONS,
         executables={k:sha(v) for k,v in exes.items()},cpus=cpus,prep=sha(prep),limit=LIMIT,
         driver=sha(Path(__file__)),helper=sha(REV/'routeviews.py'),manifest=sha(REV/'snapshots.json'),
         work='known: full d; all estimates: M*ell for each table; queue bound M+k*item_limit',
         size='fixed500 uses no current d. Half and double perturb true d. Add 5% before doubling.',
         accounting='send the tail once; rebuild and resend the table on decode_failed, plus one request byte'))
    tasks=list(pairs())
    random.Random(223).shuffle(tasks)
    def worker(cpu,windows):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'keys.bin'
            for h,old,new in windows:
                rnd=seed('route',old,new)
                order=random.Random(rnd)
                with (out/f'{h}-{old}.jsonl').open('x') as f:
                    for rep in range(max(REPETITIONS.values())):
                        meta=json.loads(subprocess.check_output(['taskset','-c',str(cpu),str(prep),
                            str(paths[new]),str(paths[old]),str(path)],text=True))
                        jobs=[(policy,m) for policy,n in REPETITIONS.items() if rep<n for m in METHODS]
                        order.shuffle(jobs)
                        for policy,m in jobs:
                            bound=estimate(policy,meta['d'])
                            row=trial(exes,PROFILES,path,meta,m,rnd,rep,cpu,bound,LIMIT,
                                      known_upper=bound if policy=='known' else None)
                            if any(x['failure'] not in ('decode_failed','success') for x in row['attempts']):
                                raise ValueError('invalid result')
                            print(json.dumps(dict(hours=h,old=old,new=new,policy=policy,bound=bound,
                                                  cpu=cpu,**meta,**row)),file=f,flush=True)
                print(h,old,meta['d'],flush=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        futures=[pool.submit(worker,cpu,tasks[i::len(cpus)]) for i,cpu in enumerate(cpus)]
        for job in futures: job.result()

if __name__=='__main__': main()
