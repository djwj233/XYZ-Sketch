"""Repeat the 100-pair residual check with a locally compiled executable."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from benchmark import HERE, build, physical, save, sha
import full_pair


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--workers',default=4,type=int)
    args=p.parse_args()
    out=args.out
    out.mkdir(parents=True,exist_ok=False)
    full_pair.cpus=physical(args.workers)
    full_pair.exe=build('xyz')
    full_pair.gen=build('dataset')
    full_pair.a='0.7243668166820519'
    save(out/'protocol.json',dict(N=10000000,d=300,k=2,ell=6,M=[64,65],z=2,a=full_pair.a,
         trials=100,cpus=full_pair.cpus,source=sha(HERE/'full_pair.py'),driver=sha(Path(__file__)),
         generator=sha(full_pair.gen),xyz=sha(full_pair.exe)))
    with (out/'raw.jsonl').open('x') as f,ThreadPoolExecutor(args.workers) as pool:
        for row in pool.map(full_pair.trial,range(100)):
            print(json.dumps(row),file=f,flush=True)

if __name__=='__main__':main()
