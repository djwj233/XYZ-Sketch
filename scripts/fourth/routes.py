"""Run every historical RouteViews pair, policy and repetition through the common driver."""
import argparse, json, tempfile, subprocess, random
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from campaign import ROOT,PROFILES,read,sha,attempt,compare,build,physical
from windows import REV,CACHE,pairs,REPETITIONS,LIMIT,seed,estimate
from routeviews import config
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,default=2)
    a=p.parse_args()
    paths={}
    for f in read(REV/'snapshots.json')['files']:
        path=(CACHE/f['file']).with_suffix('.keys')
        if sha(path)!=f['keys_sha256']:raise ValueError('invalid prefix snapshot')
        paths[f['file']]=path
    cpus=physical(a.workers)
    exe=build('matched')
    prep=ROOT/'results/build/prefix-pair-fourth'
    subprocess.run(['g++','-std=gnu++17','-O3','-DNDEBUG',REV/'prefix_pair.cpp','-lcrypto','-o',prep],check=True)
    a.out.mkdir(parents=True,exist_ok=True)
    meta=dict(cpus=cpus,exe=sha(exe),prep=sha(prep),script=sha(Path(__file__)),manifest=sha(REV/'snapshots.json'))
    protocol=a.out/'protocol.json'
    if protocol.exists() and read(protocol)!=meta:raise ValueError('changed protocol')
    protocol.write_text(json.dumps(meta,indent=2))
    tasks=list(pairs())
    random.Random(223).shuffle(tasks)
    def worker(cpu,part):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'keys.bin'
            for h,old,new in part:
                dst=a.out/f'{h}-{old}.jsonl'
                if dst.exists():continue
                prev=ROOT/'results/final/routes'/dst.name
                observed=[]
                for rep in range(max(REPETITIONS.values())):
                    keys=json.loads(subprocess.check_output(['taskset','-c',str(cpu),prep,paths[new],paths[old],path],text=True))
                    jobs=[json.loads(line) for line in prev.read_text().splitlines() if json.loads(line)['repetition']==rep]
                    for original in jobs:
                        policy,m=original['policy'],original['method']
                        bound=estimate(policy,keys['d'])
                        rnd=seed('route',old,new)
                        attempts=[]
                        for j in range(LIMIT):
                            c=config(PROFILES,bound,m,j)
                            profile=[c[k] for k in ('resource','k','z','a')]
                            limit=keys['d'] if policy=='known' else 'auto'
                            r=attempt(exe,path,m,profile,rnd,limit,cpu)
                            compare(r,original['attempts'][j])
                            attempts.append(r)
                            if r['success']:break
                        if not r['success'] or len(attempts)!=len(original['attempts']):raise ValueError('unexpected retry')
                        observed.append(dict(hours=h,old=old,new=new,method=m,policy=policy,repetition=rep,
                                             cpu=cpu,bound=bound,attempts=attempts,**keys))
                tmp=dst.with_suffix('.part')
                tmp.write_text(''.join(json.dumps(r)+'\n' for r in observed))
                tmp.replace(dst)
                print(dst.name,flush=True)
    with ThreadPoolExecutor(len(cpus)) as pool:
        fs=[pool.submit(worker,c,tasks[j::len(cpus)]) for j,c in enumerate(cpus)]
        for f in fs:f.result()
    print('Complete routes',flush=True)
if __name__=='__main__':main()
