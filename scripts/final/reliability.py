"""Paired recovery on fresh differences, plus directed and hash sensitivity tests."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor
from benchmark import HERE, PLAN, PROFILES, seed, physical, save, sha, build

HEADER='scenario d trial alice_only input_seed decoder_seed salt xyz external_iblt iblt_sc xyz_64 sc_462'.split()


def cases():
    for d,n in PLAN['reliability'].items():
        yield 'balanced',int(d),int(d)//2,n
    for d in (300,1000):
        for p in (0,10,90,100):
            yield f'alice{p}',d,d*p//100,1000
        yield 'fixed_keys',d,d//2,2000


def identity(label,d,na,i):
    fixed=label=='fixed_keys'
    return [label,d,i,na,seed('keys',label,d,0 if fixed else i),
            seed('decoder',label,d,0 if fixed else i),
            1+seed('salt',d,i)%(2**32-1) if fixed else 0]


def methods(label,d):
    if label=='fixed_keys': return HEADER[7:8]
    return HEADER[7:] if label=='balanced' and d==300 else HEADER[7:10]


def chunks():
    for label,d,na,n in cases():
        step=max(1,min(250,1000000//d))
        for start in range(0,n,step):
            yield label,d,na,start,min(n,start+step)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,default=4)
    args=p.parse_args()
    exe=build('paired-recovery')
    out=args.out
    cpus=physical(args.workers)
    out.mkdir(parents=True,exist_ok=True)
    meta=dict(protocol=sha(HERE/'protocol.json'),script=sha(Path(__file__)),seed_source=sha(HERE/'benchmark.py'),
              driver=sha(HERE/'paired.cpp'),exe=sha(exe),cases=list(map(list,cases())))
    header=out/'protocol.json'
    if header.exists():
        if json.loads(header.read_text())!=meta: raise ValueError('incompatible run')
    else:
        save(header,meta)

    def worker(task):
        label,d,na,start,end=task
        dest=out/f'{label}-{d}-{start}.csv'
        if dest.exists(): return
        profile=PROFILES[d]
        m,k,z,a=profile['xyz']
        budget=profile['external_iblt'][0]
        sc,degree,length,_=profile['iblt_sc']
        if k!=2: raise ValueError('unexpected degree')
        cmd=[exe,d,na,m,z,a,budget,sc,degree,length]
        ids=[identity(label,d,na,i) for i in range(start,end)]
        data=''.join(' '.join(map(str,r[4:]))+'\n' for r in ids)
        lines=subprocess.check_output(list(map(str,cmd)),input=data,text=True).splitlines()
        if len(lines)!=len(ids): raise ValueError('missing trials')
        with dest.with_suffix('.part').open('w') as f:
            w=csv.writer(f)
            w.writerow(HEADER)
            for key,row in zip(ids,lines):
                statuses=row.split(',')
                if len(statuses)!=len(methods(label,d)) or set(statuses)-{'success','decode_failed','wrong_output'}:
                    raise ValueError(row)
                w.writerow(key+statuses+['']*(len(HEADER)-len(key)-len(statuses)))
        dest.with_suffix('.part').replace(dest)
        print(dest.name,flush=True)

    tasks=sorted(chunks(),key=lambda x:-x[1])
    with ThreadPoolExecutor(len(cpus)) as pool:
        list(pool.map(worker,tasks))
    with (out/'trials.csv').open('w') as f:
        w=csv.writer(f)
        w.writerow(HEADER)
        for label,d,na,start,end in chunks():
            with (out/f'{label}-{d}-{start}.csv').open() as chunk:
                reader=csv.reader(chunk)
                if next(reader)!=HEADER: raise ValueError('bad columns')
                w.writerows(reader)

if __name__=='__main__': main()
