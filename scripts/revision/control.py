"""Change anchor support and wrapping, keeping the circular operating point's M and z."""
import argparse
import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ablation import HERE, ROOT, build, fresh, resolve, run, save, sha


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',default=ROOT/'results/inputs',type=Path)
    parser.add_argument('--ablation',default=ROOT/'results/revision/ablation',type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--workers',type=int,default=8)
    args=parser.parse_args()
    cpus=sorted(os.sched_getaffinity(0))[:args.workers]
    if args.workers<1 or len(cpus)!=args.workers:
        parser.error('invalid worker count')
    exe,gen=build('xyz'),build('dataset')
    out=fresh('control',args.out)
    protocol=json.loads((args.ablation/'protocol.json').read_text())
    inputs=json.loads((HERE/'ablation-inputs.json').read_text())
    cases={(v['d'],v['trial']):(k,v) for k,v in inputs.items() if v['stage']=='evaluation_epoch0'}
    if sha(exe)!=protocol['binary'] or sha(HERE/'ablation-inputs.json')!=protocol['inputs']:
        raise ValueError('rerun the main ablation with the same binary and inputs first')
    configs={r['d']:r for r in protocol['configs'] if r['mode']=='circular'}
    rows=[r for r in map(json.loads,(args.ablation/'validation.jsonl').read_text().splitlines())
          if r['mode']=='circular']
    save(out/'protocol.json',dict(reference=sha(args.ablation/'validation.jsonl'),
         binary=sha(exe),change='set a=0 at fixed k, ell, z, M, input and decoder seed'))
    def worker(item):
        i,r=item
        d,t=r['d'],r['trial']
        cfg=configs[d]
        p=resolve(args.data_root,*cases[d,t],gen)
        result=run([exe,'--run',p,2,6,'naive',cfg['M'],0,cfg['z'],r['seed']],cpus[i%len(cpus)])[0]
        if result['payload_bits']!=r['payload_bits'] or result['failure']=='wrong_output':
            raise RuntimeError('control mismatch')
        return dict(d=d,trial=t,z=cfg['z'],M=cfg['M'],seed=r['seed'],**result)
    with (out/'raw.jsonl').open('x') as f,ThreadPoolExecutor(args.workers) as pool:
        for r in pool.map(worker,enumerate(rows)):
            print(json.dumps(r),file=f,flush=True)


if __name__=='__main__':
    main()
