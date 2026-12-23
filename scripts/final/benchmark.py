"""Paired, full-set benchmark. The plan and trial list are fixed before timing."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import random
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
from measure import run, build, save, sha, CHECK
from ablation import resolve
from routeviews import METHODS

PLAN=json.loads((HERE/'protocol.json').read_text())
PROFILES={int(k):v for k,v in PLAN['profiles'].items()}
OLD={'xyz_64':'xyz','sc_462':'iblt_sc','repeated':'external_iblt'}


def seed(*labels):
    key='|'.join(map(str,[PLAN['seed_domain'],*labels]))
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8],'big')


def physical(n):
    cpus={}
    for cpu in sorted(os.sched_getaffinity(0)):
        topology=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list')
        cpus.setdefault(topology.read_text().strip(),cpu)
    if not 1<=n<=len(cpus):
        raise ValueError('choose at most one worker per physical core')
    return list(cpus.values())[:n]


def schedule(d,i):
    names=METHODS[:]
    if d==300:
        names+=['xyz_64','sc_462']
    if d==100000:
        names+=['repeated']
    random.Random(seed('order',d,i)).shuffle(names)
    return names


def attempt(exes,path,d,i,cpu,method,step):
    mode=OLD.get(method,method)
    resource,k,z,a=PROFILES[d][mode]
    resource={'xyz_64':64,'sc_462':462}.get(method,resource)*(1<<step)
    rnd=seed('internal',d,i)
    if mode=='xyz':
        cmd=[exes['xyz'],'--run',path,k,6,'circular',resource,a,z,rnd]
        r,=run(cmd,cpu)
        if r['payload_bits']!=184*resource:
            raise ValueError('incorrect XYZ message size')
    else:
        exe=exes['iblt-compact-original' if method=='repeated' else 'iblt-compact']
        rows=run([exe,path,mode,resource,k,z,rnd,1,i%2],cpu)
        r,=[x for x in rows if x['algorithm']=='compact_count']
    if r['payload_bits']%8 or r['failure'] not in ('success','decode_failed'):
        raise ValueError('invalid message or directed difference')
    return dict(resource=resource,seed=rnd,**r)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    p.add_argument('--workers',type=int,default=4)
    args=p.parse_args()
    cpus=physical(args.workers)
    exes={k:build(k) for k in ('xyz','iblt-compact','iblt-compact-original','dataset')}
    inputs=json.loads((HERE/'inputs.json').read_text())
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    meta=dict(protocol=sha(HERE/'protocol.json'),inputs=sha(HERE/'inputs.json'),
              script=sha(Path(__file__)),cpus=cpus,executables={k:sha(v) for k,v in exes.items()})
    header=out/'protocol.json'
    if header.exists():
        if json.loads(header.read_text())!=meta:
            raise ValueError('cannot mix runs with different binaries or settings')
    else:
        save(header,meta)
    tasks=list(inputs.items())
    random.Random(223).shuffle(tasks)
    def worker(cpu,part):
        for idx,(key,info) in enumerate(part):
            d,i=info['d'],info['trial']
            dst=out/f'{d}-{i}.json'
            if dst.exists():
                continue
            path=resolve(args.data_root,key,info,exes['dataset'])
            rows={}
            for name in schedule(d,i):
                rows[name]=[attempt(exes,path,d,i,cpu,name,0)]
            for name in rows:
                if not rows[name][0]['success']:
                    rows[name].append(attempt(exes,path,d,i,cpu,name,1))
            if 'repeated' in rows:
                if [[r[k] for k in CHECK] for r in rows['repeated']]!=[[r[k] for k in CHECK] for r in rows['external_iblt']]:
                    raise ValueError('IBLT reference and optimized traces disagree')
            if len({(r['alice_hash'],r['bob_hash']) for seq in rows.values() for r in seq if r['success']})>1:
                raise ValueError('inconsistent recovery')
            temp=dst.with_suffix('.part')
            temp.write_text(json.dumps(dict(d=d,trial=i,cpu=cpu,input_sha256=info['sha256'],rows=rows))+'\n')
            temp.replace(dst)
            if idx%5==0: print(cpu,idx+1,len(part),flush=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        jobs=[pool.submit(worker,cpu,tasks[j::len(cpus)]) for j,cpu in enumerate(cpus)]
        for job in as_completed(jobs):
            job.result()

if __name__=='__main__':
    main()
