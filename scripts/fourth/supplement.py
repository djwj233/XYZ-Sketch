"""Repeat the equal-byte cap and 12-bit sensitivity studies without timing."""
from concurrent.futures import ThreadPoolExecutor
import argparse,csv,json,sys,hashlib
from data import ROOT,BASE,sha
from pathlib import Path
sys.path.insert(0,str(ROOT/'scripts/third'))
from replay import build,trials,resolve,SC_FIELDS

def rows(p):
    with p.open() as f: return list(csv.DictReader(f))

def grid():
    configs=json.loads((ROOT/'results/third/replay/protocol.json').read_text())['grid']['100000']
    result={}
    for ell in (4,6,8,10):
        mode,k,l,m,z,a=configs[f'ell{ell}']
        bits=30*ell+(ell*2).bit_length()
        result[f'cap{ell}']=[mode,k,l,414000*8//bits,z,a]
        if ell!=6:result[f'original{ell}']=[mode,k,l,m,z,a]
    return result

def seeds(i):
    return tuple(int.from_bytes(hashlib.sha256(f'xyz-r4-wire-4223-{i}-{kind}'.encode()).digest()[:8],'big')
                 for kind in ('pair','decoder'))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--workers',type=int,default=16)
    parser.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    a=parser.parse_args()
    exes={k:build(k) for k in ('retry-check','sc-12','dataset')}
    a.out.mkdir(parents=True,exist_ok=False)
    conf=grid()
    meta={'grid':conf,'exe':{k:sha(e) for k,e in exes.items()},'script':sha(Path(__file__)),'workers':a.workers}
    (a.out/'protocol.json').write_text(json.dumps(meta,indent=2))
    pairs={v['trial']:(k,v) for k,v in json.loads((ROOT/'scripts/final/inputs.json').read_text()).items() if v['d']==100000}
    def width(block):
        r=block[0]
        if r['label']=='full':
            path=resolve(a.data_root,*pairs[int(r['trial'])],exes['dataset'])
            data=trials(exes['sc-12'],[path,r['trial'],r['decoder_seed']],[])
        else:data=trials(exes['sc-12'],[],[(x['trial'],x['input_id'],x['decoder_seed']) for x in block])
        if len(data)!=len(block):raise ValueError('incomplete trace')
        return [[b['label'],b['input_id'],b['decoder_seed'],*vals] for b,vals in zip(block,data)]
    def equal(j):
        lines=[(n,*v) for n,v in conf.items()]+[('END',)]
        lines.extend((i,*seeds(i)) for i in range(j,j+10))
        return trials(exes['retry-check'],[100000],lines)
    ref=rows(BASE/'evidence/width.csv')
    blocks=[[x] for x in ref if x['label']=='full']
    for group in ('archive','fresh'):
        sub=[x for x in ref if x['label']==group]
        blocks.extend(sub[j:j+10] for j in range(0,len(sub),10))
    with ThreadPoolExecutor(a.workers) as pool:
        for name,fields,func,jobs in [('width',SC_FIELDS,width,blocks),('equal',list(rows(BASE/'evidence/equal.csv')[0]),equal,range(0,2000,10))]:
            with (a.out/(name+'.csv')).open('x') as f:
                w=csv.writer(f)
                w.writerow(fields)
                for i,batch in enumerate(pool.map(func,jobs),1):
                    w.writerows(batch)
                    f.flush()
                    if i%20==0:print(name,i,len(jobs),flush=True)
            ref=rows(BASE/('evidence/'+name+'.csv'))
            if name=='equal':ref+=rows(BASE/'evidence/controls.csv')
            normalize=lambda data: sorted(tuple(x.values()) for x in data)
            if normalize(rows(a.out/(name+'.csv')))!=normalize(ref):
                raise ValueError('inconsistent '+name)
            print(name,'matched',len(ref),flush=True)
if __name__=='__main__':main()
