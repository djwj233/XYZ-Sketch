"""Paired snapshot reconciliation. Input parsing and ground truth stay outside timers."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess

from measure import ROOT, build, fresh, run, save, sha
from snapshots import CACHE, pairs

METHODS = ['xyz','external_iblt','iblt_sc']
HERE = Path(__file__).resolve().parent


def profiles():
    table = {}
    for key in ('main-comparison','compact-baselines'):
        for line in (ROOT/'scripts/jobs'/(key+'.jsonl')).read_text().splitlines():
            j = json.loads(line)
            a = j['args']
            if j['engine']=='xyz':
                v = ('xyz',int(a[5]),int(a[2]),int(a[7]),float(a[6]))
            elif j['engine']=='iblt-compact' and key=='compact-baselines':
                v = (a[1],int(a[2]),int(a[3]),int(a[4]),0)
            else:
                continue
            old = table.setdefault(j['d'],{}).setdefault(v[0],v[1:])
            if old!=v[1:]:
                raise ValueError('inconsistent archive settings')
    if not all(set(x)==set(METHODS) for x in table.values()):
        raise ValueError('incomplete reference profiles')
    return table


def config(table,d,method,attempt):
    # A common known bound. Use the closest smaller archived scale's resources
    # per difference, 5% headroom, and the original degree and coupling length.
    base = max([n for n in table if n<=d] or [min(table)])
    resource,k,z,a = table[base][method]
    count = math.ceil(resource*max(d,base)*1.05/base) * (2**attempt)
    return dict(base=base,resource=count,k=k,z=z,a=a)


def trial(exes,table,p,meta,method,seed,rep,cpu,bound=None,max_attempts=3,*,known_upper=None):
    attempts = []
    for i in range(max_attempts):
        c = config(table,meta['d'] if bound is None else bound,method,i)
        if method=='xyz':
            cmd = [exes['xyz'],'--run',p,c['k'],6,'circular',c['resource'],c['a'],c['z'],seed]
            # A guess sizes the message only. Unknown-size runs use M*ell.
            limit = meta['d'] if bound is None else known_upper
            cmd += ['--work-limit', 'auto' if limit is None else limit]
            r = run(cmd,cpu)[0]
            if r['payload_bits']!=184*c['resource']:
                raise RuntimeError('XYZ message size mismatch')
        else:
            cmd = [exes['iblt-compact'],p,method,c['resource'],c['k'],c['z'],seed,1,rep%2]
            rows = run(cmd,cpu)
            r, = [x for x in rows if x['algorithm']=='compact_count']
        if r['payload_bits']%8 or r['failure']=='wrong_output':
            raise RuntimeError('invalid payload or incorrect directed recovery')
        attempts.append(dict(config=c,**r))
        if r['success'] or r['failure']!='decode_failed':
            break
    # The tail is sent once. A reported peeling failure requests a larger table.
    return dict(method=method,seed=seed,repetition=rep,attempts=attempts,
                success=r['success'],first_success=attempts[0]['success'],
                wire_bytes=meta['tail_bytes']+len(attempts)-1+sum(x['payload_bits']//8 for x in attempts),
                build_s=meta['partition_s']+sum(x['update_alice']+x['update_bob'] for x in attempts),
                decode_s=meta['tail_decode_s']+sum(x['sender']+x['transfer']+x['receiver'] for x in attempts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
    args = parser.parse_args()
    manifest = json.loads((HERE/'snapshots.json').read_text())
    paths = {}
    for entry in manifest['files']:
        path = (CACHE/entry['file']).with_suffix('.keys')
        if sha(path)!=entry['keys_sha256']:
            raise ValueError('unexpected prefix data')
        paths[entry['file']]=path
    exes = {name:build(name) for name in ('xyz','iblt-compact')}
    out = fresh('routeviews',args.out)
    prep = ROOT/'results/build/prefix_pair'
    subprocess.run(['g++','-std=gnu++17','-O3','-DNDEBUG',str(HERE/'prefix_pair.cpp'),
                    '-lcrypto','-o',str(prep)],check=True)
    table=profiles()
    save(out/'protocol.json',dict(profiles=table,executables={k:sha(v) for k,v in exes.items()},
         prep=sha(prep),cpu=args.cpu,manifest=sha(HERE/'snapshots.json'),seed=223,
         capacity='known full d, scale floor from synthetic main comparison, 5% margin; double on decode_failed (max two retries)',
         tail='newer prefixes longer than /28, exact 4 byte count + 5 bytes per key; 1 byte per retry',
         timing='three processes per method; both complete snapshots; UTF/MRT parsing, file IO and truth checks excluded'))
    order=random.Random(223)
    windows=list(pairs())
    order.shuffle(windows)
    with (out/'raw.jsonl').open('x') as f:
        for h,old,new in windows:
            seed=int.from_bytes(hashlib.sha256((old+new).encode()).digest()[:8],'big')
            p=CACHE/(old+'-'+str(h)+'.bin')
            for rep in range(3):
                data=subprocess.check_output(['taskset','-c',str(args.cpu),str(prep),
                      str(paths[new]),str(paths[old]),str(p)],text=True)
                meta=json.loads(data)
                methods=METHODS.copy()
                order.shuffle(methods)
                hashes=set()
                for m in methods:
                    row=trial(exes,table,p,meta,m,seed,rep,args.cpu)
                    if row['success']:
                        last=row['attempts'][-1]
                        hashes.add((last['alice_hash'],last['bob_hash']))
                    print(json.dumps(dict(hours=h,old=old,new=new,**meta,**row)),file=f,flush=True)
                if len(hashes)>1:
                    raise ValueError('methods disagree on directed differences')
            print(h,old,meta['d'],flush=True)


if __name__=='__main__':
    main()
