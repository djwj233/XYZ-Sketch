"""Rebuild the third audit cohorts and replay recovery, message lengths and retries."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/final'))
from benchmark import CHECK, build, physical, resolve, run, save, sha

SECOND=ROOT/'results/second'
SC_FIELDS='label input_id decoder_seed trial bits schedule status bytes visits peeled wire_hash alice_hash bob_hash overlap logical'.split()
XYZ_FIELDS='d trial input_seed decoder_seed name retry status bytes steps items stop'.split()

def read(path):
    return json.loads(path.read_text())

def lines(path):
    with path.open() as f:
        yield from map(json.loads,f)

def keys(d,i):
    def get(tag):
        text=f'xyz-referee-3-placement-20261220-{d}-{i}-{tag}'
        return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8],'big')
    return get('keys'),get('decoder')

def old():
    with (ROOT/'results/final/heldout/trials.csv').open() as f:
        return {int(r['trial']):r for r in csv.DictReader(f) if r['scenario']=='balanced' and r['d']=='100000'}

def configs():
    grid={}
    for c in read(SECOND/'ablation/protocol.json')['configs']:
        grid[c['d'],c['mode']]=(c['mode'],2,6,c['M'],c['z'],c['a'])
    for k,l,mode,m,a,z in read(SECOND/'parameters/protocol.json')['configs']:
        grid[100000,'k'+k+'ell'+l]=(mode,int(k),int(l),int(m),int(z),float(a))
    return grid

def sweep_grid(d):
    return {name.replace('k2ell','ell'):v for (size,name),v in configs().items()
            if d==size and (not name.startswith('k') or (v[1]==2 and v[2]>=4))}

def firsts():
    for file in ['ablation/validation.jsonl','parameters/raw.jsonl']:
        for r in lines(SECOND/file):
            name=r['mode'] if 'mode' in r else f"k{r['k']}ell{r['ell']}"
            yield (r.get('d',100000),name,r['trial']),r

def inputs():
    return {(v['d'],v['trial']):(k,v) for k,v in read(ROOT/'scripts/revision/ablation-inputs.json').items()
            if v['stage']=='evaluation_epoch0'}

def trials(exe,args,rows):
    text=''.join(' '.join(map(str,row))+'\n' for row in rows)
    output=subprocess.check_output([exe,*map(str,args)],input=text,text=True,timeout=600)
    return list(csv.reader(output.splitlines()))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    p.add_argument('--workers',type=int,default=8)
    a=p.parse_args()
    cpus=physical(a.workers)
    exes={k:build(k) for k in ('sc-32','sc-16','sc-8','retry-check','xyz','dataset')}
    a.out.mkdir(parents=True,exist_ok=False)
    save(a.out/'protocol.json',dict(script=sha(Path(__file__)),workers=a.workers,
         executables={k:sha(v) for k,v in exes.items()},grid={d:sweep_grid(d) for d in (10000,100000)}))
    oldrows=old()
    pairs={v['trial']:(k,v) for k,v in read(ROOT/'scripts/final/inputs.json').items() if v['d']==100000}
    paths={i:resolve(a.data_root,*pairs[i],exes['dataset']) for i in sorted(pairs)}
    def width(job):
        bits,label,i=job
        if label=='full':
            row=read(ROOT/f'results/final/full/100000-{i}.json')['rows']['iblt_sc'][0]
            refs={i:(pairs[i][1]['sha256'],row['seed'])}
            args=[paths[i],i,row['seed']]
            stdin=[]
        else:
            refs={j:(keys(100000,j) if label=='fresh' else (oldrows[j]['input_seed'],oldrows[j]['decoder_seed']))
                  for j in range(i,i+10)}
            args=[]
            stdin=[(j,*v) for j,v in refs.items()]
        return [(label,*refs[int(r[0])],*r) for r in trials(exes[f'sc-{bits}'],args,stdin)]
    def sweep(job):
        d,i=job
        stdin=[(name,*v) for name,v in grids[d].items()]+[('END',)]
        stdin.extend((j,*keys(d,j)) for j in range(i,i+20))
        return trials(exes['retry-check'],[d],stdin)
    def retry(job):
        cpu,(d,name,i),r,path=job
        mode,k,l,m,z,alpha=grid[d,name]
        def attempt(n):
            x,=run([exes['xyz'],'--run',path,k,l,mode,n,alpha,z,r['seed'],'--work-limit',d],cpu)
            return x
        first=attempt(m)
        if any(first[t]!=r[t] for t in CHECK): raise ValueError('first attempt mismatch')
        second=attempt(m*2)
        with path.open('rb') as f: header=f.read(200)
        if not second['success'] or (second['alice_hash'],second['bob_hash'])!=(header[136:168].hex(),header[168:].hex()):
            raise ValueError('unresolved retry')
        return dict(d=d,name=name,trial=i,sha256=meta[d,i][1]['sha256'],seed=r['seed'],first=first,retry=second)
    def campaign(stem,fields,worker,jobs):
        with (a.out/(stem+'.csv')).open('x') as f:
            writer=csv.writer(f)
            writer.writerow(fields)
            for j,group in enumerate(pool.map(worker,jobs)):
                writer.writerows(group)
                if j%40==0:
                    f.flush()
                    print(stem,j,len(jobs),flush=True)
    with ThreadPoolExecutor(a.workers) as pool:
        grid=configs()
        meta=inputs()
        failures=[(key,r) for key,r in firsts() if not r['success']]
        pairs_to_retry=sorted({(d,i) for (d,_,i),_ in failures})
        verified={pair:resolve(a.data_root,*meta[pair],exes['dataset']) for pair in pairs_to_retry}
        jobs=[(cpus[j%len(cpus)],key,r,verified[key[0],key[2]]) for j,(key,r) in enumerate(failures)]
        with (a.out/'full-retries.jsonl').open('x') as f:
            for r in pool.map(retry,jobs): print(json.dumps(r),file=f)
        print('Verified full retries',len(jobs),flush=True)
        campaign('width',SC_FIELDS,width,[(bits,group,i) for bits in (32,16,8)
                 for group,ids in [('full',range(35,65)),('archive',range(0,300,10)),('fresh',range(0,500,10))]
                 for i in ids])
        grids={d:sweep_grid(d) for d in (10000,100000)}
        campaign('sweep',XYZ_FIELDS,sweep,[(d,i) for d in grids for i in range(0,3000,20)])
    print('Replays complete',flush=True)

if __name__=='__main__':
    main()
