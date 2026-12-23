"""Only change the output collection. Serialize and decode each table twice, in balanced order."""
from pathlib import Path
import argparse,subprocess,json,random
from campaign import ROOT,ORIGINAL,sha,read,reference,parse,compare,build,resolve,seed

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=10)
    a=p.parse_args()
    files={v['trial']:(p,v) for p,v in read(ORIGINAL).items() if v['d']==100000}
    ids=sorted(files)
    random.Random(seed('array')).shuffle(ids)
    exe=build('iblt-output-control')
    gen=build('dataset')
    a.out.mkdir(exist_ok=False,parents=True)
    (a.out/'protocol.json').write_text(json.dumps(dict(cpu=a.cpu,exe=sha(exe),ids=ids,script=sha(Path(__file__))),indent=2))
    with (a.out/'times.jsonl').open('x') as f:
        for j,i in enumerate(ids):
            path=resolve(a.data_root,*files[i],gen)
            ref=reference(100000,i)
            r=ref['rows']['iblt_sc'][0]
            cmd=['taskset','-c',a.cpu,exe,path,'iblt_sc',112000,5,24,r['seed'],2,j%2,'queue']
            run=subprocess.run(list(map(str,cmd)),text=True,capture_output=True,check=True,timeout=120)
            rr=parse(run.stdout)
            if len(rr)!=2 or len(set(run.stderr.splitlines()))!=1:raise ValueError('queue work changed')
            for rank,row in enumerate(rr):
                compare(row,r)
                if str(a.cpu)!=row['affinity'] or row['algorithm']!=('array' if (rank+j)%2 else 'tree'):
                    raise ValueError('unbalanced schedule')
                print(json.dumps(dict(i=i,rank=rank,trace=run.stderr.splitlines()[rank],**row)),file=f,flush=True)
            print(i,flush=True)
if __name__=='__main__':main()
