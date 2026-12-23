"""Blocked head-to-head trials. One fresh process for every attempt."""
import argparse, itertools, json, os, random, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from data import BASE,ROOT,PROFILES,seed,sha
sys.path.insert(0,str(ROOT/'scripts/final'))
from benchmark import build,physical,resolve
from run_measurements import parse

METHODS=('xyz','external_iblt','iblt_sc')
FRESH=BASE/'inputs-meta/fresh.json'
ORIGINAL=ROOT/'scripts/final/inputs.json'
def read(path):
    return json.loads(path.read_text())

def reference(d,i):
    return read(ROOT/'results/final'/(f'followup/full-{i}.json' if d==1000000 else f'full/{d}-{i}.json'))

def plan(kind):
    rng=random.Random(seed(kind,'order'))
    result=[]
    for d in ([100000] if kind=='serial' else PROFILES):
        ids=list(range(30) if kind=='fresh' else range(35,65))
        rng.shuffle(ids)
        orders=list(itertools.permutations(METHODS))
        for j in range(0,30,6):
            rng.shuffle(orders)
            result.extend((d,i,list(order)) for i,order in zip(ids[j:j+6],orders))
    if kind!='serial':
        rng.shuffle(result)
    return result

def utilization(cpu):
    sibs=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list').read_text().strip().split(',')
    labels={'cpu','cpu'+str(cpu)}|{'cpu'+s for s in sibs}
    info={}
    for line in Path('/proc/stat').read_text().splitlines():
        label,*nums=line.split()
        if label in labels:
            t=list(map(int,nums[:8]))
            info[label]=[sum(t),sum(t)-t[3]-t[4]]
    return info

def attempt(exe,path,method,profile,rnd,limit,cpu):
    resource,k,z,a=profile
    cmd=['taskset','-c',cpu,exe,path,method,resource,k,z,a,rnd,limit]
    before=utilization(cpu)
    start=time.time_ns()
    p=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=600)
    end=time.time_ns()
    after=utilization(cpu)
    if p.returncode:raise RuntimeError(p.stderr)
    r,=parse(p.stdout)
    diag=json.loads(p.stderr)
    if r['affinity']!=str(cpu) or r['algorithm']!=method:raise ValueError('core or method mismatch')
    if r['failure'] not in ('decode_failed','success') or diag['stop']!='none':
        raise ValueError(('bad output or exceeded limit',r,diag))
    return dict(**r,**diag,resource=resource,seed=rnd,begin_ns=start,end_ns=end,occupancy=[before,after])

def compare(r,ref):
    keys=['failure','success','logical_bits','payload_bits','payload_sha256','residual_hash']
    if r['success']:keys+=['alice_hash','bob_hash']
    diff=[k for k in keys if r[k]!=ref[k]]
    if diff:raise ValueError(('different replay',diff,r,ref))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind',choices=['serial','fresh','archive'])
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--data-root',type=Path,required=True)
    parser.add_argument('--workers',type=int,default=12)
    parser.add_argument('--cpu',type=int,default=10)
    a=parser.parse_args()
    exe,gen=build('matched'),build('dataset')
    cpus=[a.cpu] if a.kind=='serial' else physical(a.workers)
    tasks=plan(a.kind)
    src=FRESH if a.kind=='fresh' else ORIGINAL
    protocol=dict(kind=a.kind,cpus=cpus,plan=tasks,inputs=sha(src),profiles=sha(ROOT/'results/final/selected.json'),
                  exe=sha(exe),script=sha(Path(__file__)),seed_driver=sha(Path(__file__).with_name('data.py')),
                  compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
                  policy='all first attempts, all methods before retries; failure requests one doubled table; 1 feedback byte')
    out=a.out
    out.mkdir(exist_ok=True,parents=True)
    metadata=out/'protocol.json'
    text=json.dumps(protocol,indent=2)
    if metadata.exists():
        if metadata.read_text()!=text:raise ValueError('cannot mix measurement protocols')
    else:
        with metadata.open('x') as f:f.write(text)
    orig={(v['d'],v['trial']):(p,v) for p,v in read(ORIGINAL).items()}
    fresh=read(FRESH)
    def worker(cpu,jobs):
        for j,(d,i,order) in enumerate(jobs):
            dest=out/f'{d}-{i}.json'
            if dest.exists():continue
            ref=None
            if a.kind=='fresh':
                path=a.data_root/f'{d}-{i}.bin'
                info=fresh[path.name]
                if sha(path)!=info['sha256']:raise ValueError('input mismatch')
                rnd=info['decoder']
            else:
                ref=reference(d,i)
                key,info=orig[d,i]
                path=resolve(a.data_root,key,info,gen)
                rnd=ref['rows']['xyz'][0]['seed']
            runs={m:[] for m in order}
            for step in (0,1):
                for m in order:
                    if step and runs[m][0]['success']:continue
                    size,k,z,alpha=PROFILES[d][m]
                    row=attempt(exe,path,m,(size<<step,k,z,alpha),rnd,d,cpu)
                    if ref:compare(row,ref['rows'][m][step])
                    if step and not row['success']:raise ValueError('retry unresolved')
                    runs[m].append(row)
            tmp=dest.with_suffix('.part')
            tmp.write_text(json.dumps(dict(d=d,i=i,input_sha256=info['sha256'],cpu=cpu,runs=runs))+'\n')
            tmp.replace(dest)
            if j%5==0:print(cpu,j+1,len(jobs),flush=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        fs=[pool.submit(worker,cpu,tasks[j::len(cpus)]) for j,cpu in enumerate(cpus)]
        for f in fs:f.result()
    print('Complete',a.kind,len(tasks),flush=True)
if __name__=='__main__':main()
