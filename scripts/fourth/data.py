"""Create the locked, non-overlapping Round4 evaluation cohort in a separate directory."""
import argparse,hashlib,json,subprocess,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'results/fourth'
PROFILES={int(k):v for k,v in json.loads((ROOT/'results/final/selected.json').read_text())['profiles'].items()}
def seed(*parts):
    return int.from_bytes(hashlib.sha256('|'.join(map(str,('xyz-223-r4-heldout-v1',*parts))).encode()).digest()[:8],'big')
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,default=12)
    p.add_argument('--manifest',type=Path,default=BASE/'inputs-meta/fresh.json')
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    def create(t):
        d,i=t
        name=f'{d}-{i}.bin'
        seeds=[seed(d,i,s) for s in ('identity','alice','bob')]
        f=a.out/name
        if not f.exists():
            with tempfile.TemporaryDirectory(dir=a.out) as tmp:
                path=Path(tmp)/name
                subprocess.run([ROOT/'results/build/dataset-portable-v1',path,'full',str(d),'10000000',*map(str,seeds)],
                               check=True,stdout=subprocess.DEVNULL)
                path.replace(f)
        with f.open('rb') as file:header=file.read(200)
        if header[:4]!=b'F2DS' or int.from_bytes(header[12:16],'big')!=d or f.stat().st_size!=200+4*(20000000+d):
            raise ValueError('invalid data '+name)
        return name,dict(d=d,i=i,seeds=seeds,decoder=seed(d,i,'decoder'),sha256=sha(f),
                        alice=header[136:168].hex(),bob=header[168:200].hex())
    with ThreadPoolExecutor(a.workers) as pool:
        result={}
        for name,r in pool.map(create,[(d,i) for d in PROFILES for i in range(30)]):
            result[name]=r
            if len(result)%30==0:print(len(result),flush=True)
    if a.manifest.exists():
        if json.loads(a.manifest.read_text())!=result:raise ValueError('recreated inputs differ')
    else:
        with a.manifest.open('x') as f:json.dump(result,f,indent=2)
if __name__=='__main__':main()
