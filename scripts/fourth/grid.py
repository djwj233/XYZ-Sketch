"""Rebuild the two placement grids from input and decoder seeds, including both truths."""
from collections import defaultdict
import argparse, csv, subprocess, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from campaign import BASE, ROOT, build, sha

def rows(f):
    with (BASE/'evidence'/f).open() as fp:return list(csv.DictReader(fp))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,default=12)
    p.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    p.add_argument('--limit',type=int,default=100)
    args=p.parse_args()
    ref=defaultdict(list)
    for r in rows('grid_ref.csv'):ref[r['d'],r['id']].append(r)
    allrows=[r for r in rows('grid_inputs.csv') if int(r['id'])<args.limit]
    if not 1<=args.limit<=100 or len(allrows)!=2*args.limit:raise ValueError('grid dimensions')
    gen=build('dataset')
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'grid'
        subprocess.run(['g++','-O3','-DNDEBUG','-std=gnu++17','-mpclmul','-DXYZ_TABLE_SQUARES','-DXYZ_DYNAMIC_RECON',
                        '-I',ROOT,Path(__file__).with_suffix('.cpp'),'-lcrypto','-o',exe],check=True)
        def job(row):
            d,i=row['d'],row['id']
            path=args.data_root/row['file']
            if d=='100000' or not path.is_file():
                path=Path(tmp)/(d+'_'+i+'.bin')
                subprocess.run([gen,path,'full',d,row['n'],row['identity'],row['alice_order'],row['bob_order']],
                               check=True,capture_output=True)
            if sha(path)!=row['sha256']:raise ValueError('input mismatch')
            rr=ref[d,i]
            stdin=''.join(' '.join(r[k] for k in ('mode','M','z','a','seed'))+'\n' for r in rr)
            result=list(csv.reader(subprocess.check_output([exe,path],text=True,input=stdin,timeout=600).splitlines()))
            if len(result)!=117 or len(rr)!=117:raise ValueError('incomplete grid')
            answer=[]
            for r,a in zip(rr,result):
                keys=['failure','payload_bits','residual_hash','alice_hash','bob_hash','payload_sha256']
                count=6 if d=='100000' else 5
                if (a[:count]!=[r[k] for k in keys[:count]] or a[-1]!='none' or
                    int(a[7])>int(r['M'])+2*int(a[6]) or int(a[6])>int(d)):raise ValueError((r,a))
                answer.append([d,i,r['mode'],r['M'],a[0],a[6],a[7],a[8],count])
            if path.parent==Path(tmp):path.unlink()
            return answer
        with ThreadPoolExecutor(args.workers) as pool,args.out.open('x') as f:
            w=csv.writer(f)
            w.writerow('d id mode M status items steps stop matched_fields'.split())
            for j,part in enumerate(pool.map(job,sorted(allrows,key=lambda r:-int(r['d'])))):
                w.writerows(part)
                f.flush()
                if j%10==9:print('complete pairs',j+1,flush=True)
    print('Verified',117*len(allrows),'traces',flush=True)
if __name__=='__main__':main()
