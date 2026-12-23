"""Paired replay of all balanced validation points through the common implementation."""
import argparse, csv, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from campaign import ROOT,PROFILES,METHODS,read,seed

def source():
    saved=ROOT/'results/final'
    with (saved/'heldout/trials.csv').open() as f:
        rows=[r for r in csv.DictReader(f) if r['scenario']=='balanced' and int(r['d'])!=1000000]
    rows.extend(read(saved/f'followup/recovery-{i}.json') for i in range(100))
    if len(rows)!=20050 or any(int(r['salt']) or int(r['alice_only'])*2!=int(r['d']) for r in rows):
        raise ValueError('unexpected validation cohort')
    return rows

def expected(row):
    return [str(row['d']),str(row['trial']),*(row[m] for m in METHODS)]

def independent():
    for r in source():
        d,i=int(r['d']),int(r['trial'])
        yield dict(d=d,trial=i,input_seed=seed('validation',d,i,'input'),
                   decoder_seed=seed('validation',d,i,'decoder'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=14)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--independent',action='store_true',help='Use separate seeds at all 27 frozen points')
    args=p.parse_args()
    rows=list(independent()) if args.independent else source()
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'recovery'
        subprocess.run(['g++','-O3','-DNDEBUG','-std=gnu++17','-mpclmul','-DXYZ_TABLE_SQUARES',
                        '-DXYZ_DYNAMIC_RECON',Path(__file__).with_suffix('.cpp'),'-lcrypto','-o',exe],check=True)
        def run(block):
            inputs=[]
            for r in block:
                d=int(r['d'])
                inputs.append(' '.join(map(str,[d,r['trial'],r['input_seed'],r['decoder_seed'],
                                               *(v for m in METHODS for v in PROFILES[d][m])])))
            got=list(csv.reader(subprocess.check_output([exe],text=True,input='\n'.join(inputs)+'\n').splitlines()))
            if len(got)!=len(block):raise ValueError('missing rows')
            if args.independent:
                for a,b in zip(got,block):
                    if len(a)!=5 or a[:2]!=[str(b['d']),str(b['trial'])] or set(a[2:])-{'decode_failed','success'}:
                        raise ValueError((a,b))
            elif got!=list(map(expected,block)):
                raise ValueError([(a,expected(b)) for a,b in zip(got,block) if a!=expected(b)][:5])
            return got
        blocks=[]
        for d in PROFILES:
            part=[r for r in rows if int(r['d'])==d]
            n=max(1,min(100,1500000//d))
            blocks.extend(part[i:i+n] for i in range(0,len(part),n))
        with ThreadPoolExecutor(args.workers) as pool,args.out.open('x') as f:
            w=csv.writer(f)
            w.writerow(['d','trial',*METHODS])
            count=0
            for i,res in enumerate(pool.map(run,blocks)):
                w.writerows(res)
                count+=len(res)
                if i%50==0:print('checked',count,flush=True)
        print('checked',count,'pairs',flush=True)
if __name__=='__main__':main()
