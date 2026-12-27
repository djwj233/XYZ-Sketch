"""Select capacity from archived sweeps, validate and time independent full inputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess

from measure import ROOT, build, fresh, run, save, sha

HERE = Path(__file__).resolve().parent
MODES = ['iid','naive','circular']
SCALES = [10000,100000]


def wilson(s,n):
    z = 1.959963984540054
    p = s/n
    half = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))
    return [(p+z*z/(2*n)+h)/(1+z*z/n) for h in (-half,half)]


def balanced_order(configs, trial, seed):
    """Randomize both labels and starting positions in each Latin-square block."""
    n=len(configs)
    block,offset=divmod(trial,n)
    rng=random.Random(seed+block)
    labels=list(configs)
    starts=list(range(n))
    rng.shuffle(labels)
    rng.shuffle(starts)
    j=starts[offset]
    return labels[j:]+labels[:j]


def choose():
    configs = []
    for path,d in zip([ROOT/'results/sharp/summary.json',HERE/'calibration-d100000.json'],SCALES):
        rows = json.loads(path.read_text())
        for mode in MODES:
            ok = [r for r in rows if r['mode']==mode and r['d']==d and
                  wilson(r['successes'],r['trials'])[0]>=.90]
            r = min(ok,key=lambda a:a['total_payload_bits'])
            assert r['k']==2 and r['ell']==6 and r['trials']==100
            configs.append({k:r[k] for k in ('mode','d','M','a','z','successes','trials','set_size_A')})
    return configs


def resolve(root,key,info,gen):
    p = root/key
    if not p.is_file():
        p.parent.mkdir(parents=True,exist_ok=True)
        seeds = [str(info['seeds'][k]) for k in ('identity','alice_order','bob_order')]
        subprocess.run([str(gen),str(p),'full',str(info['d']),'10000000',*seeds],
                       check=True,capture_output=True)
    if sha(p)!=info['sha256']:
        raise ValueError('input SHA-256 mismatch: '+key)
    return p


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--data-root',default=ROOT/'results/inputs',type=Path)
    parser.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--validation-only',action='store_true')
    args = parser.parse_args()
    available = sorted(os.sched_getaffinity(0))
    if args.cpu not in available or not 1<=args.workers<=len(available):
        parser.error('invalid CPU or worker count')
    out = fresh('ablation',args.out)
    configs = choose()
    exe,gen = build('xyz'),build('dataset')
    inputs = json.loads((HERE/'ablation-inputs.json').read_text())
    assert len(set(v['sha256'] for v in inputs.values()))==len(inputs)
    save(out/'protocol.json',dict(configs=configs,target=.90,
         rule='least archived payload with pointwise Wilson 95% lower endpoint >= 0.90',
         validation='100 new-to-selection full pairs per d, shared across placements',
         order='balanced_order, seed=223000+d, trial ID within scale',
         timing='validation only' if args.validation_only else 'first five jointly successful timing pairs per d, three repetitions, retain failures',
         cpu=args.cpu,workers=args.workers,binary=sha(exe),inputs=sha(HERE/'ablation-inputs.json')))
    def measure(p,info,c,rep,cpu):
        trial,d = info['trial'],info['d']
        seed = int.from_bytes(hashlib.sha256(('223:'+info['sha256']).encode()).digest()[:8],'big')
        row = run([exe,'--run',p,2,6,c['mode'],c['M'],c['a'],c['z'],seed],cpu)[0]
        if row['payload_bits']!=184*c['M']:
            raise ValueError('wire accounting')
        return dict(d=d,mode=c['mode'],M=c['M'],trial=trial,repetition=rep,seed=seed,**row)

    def validate(item):
        i,(key,info) = item
        p=resolve(args.data_root,key,info,gen)
        group=[c for c in configs if c['d']==info['d']]
        return [measure(p,info,c,0,available[i%args.workers])
                for c in balanced_order(group,info['trial'],223000+info['d'])]

    cases = [(k,v) for k,v in inputs.items() if v['stage']=='evaluation_epoch0']
    with (out/'validation.jsonl').open('x') as f,ThreadPoolExecutor(args.workers) as pool:
        for i,rows in enumerate(pool.map(validate,enumerate(cases))):
            for row in rows:
                print(json.dumps(row),file=f,flush=True)
            if i%25==24:
                print('evaluated input pairs',i+1,flush=True)
    if args.validation_only: return
    rng = random.Random(223)
    selected = {}
    with (out/'timing.jsonl').open('x') as f:
        for d in SCALES:
            successful = []
            cohort = [(k,v) for k,v in inputs.items() if v['stage']=='timing_final' and v['d']==d]
            for key,info in sorted(cohort,key=lambda kv:kv[1]['trial']):
                cfg = [c for c in configs if c['d']==d]
                p = resolve(args.data_root,key,info,gen)
                for rep in range(3):
                    rng.shuffle(cfg)
                    rows = [measure(p,info,c,rep,args.cpu) for c in cfg]
                    for r in rows:
                        print(json.dumps(r),file=f,flush=True)
                    if not all(r['success'] for r in rows):
                        break
                else:
                    successful.append(info['trial'])
                if len(successful)==5:
                    break
            selected[d]=successful
            print('timed',d,successful,flush=True)
    save(out/'selected.json',selected)
    if any(len(x)<5 for x in selected.values()):
        raise RuntimeError('insufficient common successful timing inputs')


if __name__=='__main__':
    main()
