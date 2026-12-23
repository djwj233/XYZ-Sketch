"""Verify paired observations against frozen inputs and earlier runs. Produce Round3 tables."""
import argparse
from collections import Counter,defaultdict
import csv
from pathlib import Path
import numpy as np
from replay import (ROOT, CHECK, read, lines, sha, keys, old, configs, sweep_grid, firsts, inputs)
from timing import plan
from boundary import validate
from ablation import wilson

BASE=ROOT/'results/third'
AUDIT=BASE/'audit'
IDS=range(35,65)

def check(condition,label):
    if not condition: raise ValueError(label)

def rows(path):
    with path.open() as f: return list(csv.DictReader(f))

def write(out,stem,records):
    with (out/(stem+'.csv')).open('x') as f:
        w=csv.DictWriter(f,records[0])
        w.writeheader()
        w.writerows(records)

def index(seq,fn):
    result={}
    for row in seq:
        key=fn(row)
        check(key not in result,f'duplicate {key}')
        result[key]=row
    return result

def pair(x,y,discrete=False):
    """Ratio of means. Resample paired costs with the same multiplicities."""
    x,y=np.asarray(x),np.asarray(y)
    n=len(x)
    check(n==len(y) and n and min(y)>0,'invalid pairs')
    rng=np.random.default_rng(223)
    if discrete:
        vals,counts=np.unique(np.column_stack([x,y]),return_counts=True,axis=0)
        sums=rng.multinomial(n,counts/n,size=10000)@vals
        boot=sums[:,0]/sums[:,1]
    else:
        samples=rng.integers(n,size=(10000,n))
        boot=x[samples].mean(1)/y[samples].mean(1)
    return x.mean()/y.mean(),*np.quantile(boot,[.025,.975])

def ref(i):
    return read(ROOT/f'results/final/full/100000-{i}.json')

def timing(base,out):
    p=read(base/'timing/protocol.json')
    check(p['script']==sha(Path(__file__).with_name('timing.py')) and
          p['plan']==[[i,list(o)] for i,o in plan()],'timing protocol')
    data=list(lines(base/'timing/runs.jsonl'))
    check([(r['trial'],r['method']) for r in data]==[(i,m) for i,order in plan() for m in order],'incomplete timing block')
    runs=index(data,lambda r:(r['trial'],r['method']))
    costs={}
    for (i,m),r in runs.items():
        expected=ref(i)
        a=expected['rows']['xyz' if m=='xyz' else 'iblt_sc'][0]
        check(r['input_sha256']==expected['input_sha256'] and str(p['cpu'])==r['affinity'] and
              all(r[k]==a[k] for k in (*CHECK,'seed')),f'wrong trace {i} {m}')
        if m=='xyz':
            check(r['work']['stop']=='none' and r['work']['item_limit']==100000,'XYZ limit')
        else:
            check(r['peeled']==100000 and r['queue_bytes']==(560000 if m=='queue' else 0),'SC work')
            check(112000<=r['visits']<=612000 if m=='queue' else r['visits']%112000==0,'visits')
        costs[i,m]=1000*sum(r[k] for k in ('sender','transfer','receiver'))
        check(costs[i,m]>0 and r['peak_rss_kib']>0,'missing timing')
    summary=[]
    for group in ('all','joint_success'):
        ids=[i for i in IDS if group=='all' or all(runs[i,m]['success'] for m in ('xyz','scan','queue'))]
        for m in ('xyz','scan','queue'):
            rr=[runs[i,m] for i in ids]
            x=[costs[i,m] for i in ids]
            ratio,lo,hi=pair(x,[costs[i,'xyz'] for i in ids])
            summary.append(dict(group=group,method=m,n=len(ids),success=sum(r['success'] for r in rr),
                update_ns=np.mean([50*(r['update_alice']+r['update_bob']) for r in rr]),
                decode_ms=np.mean(x),over_xyz=ratio,lo=lo,hi=hi,
                faster_than_xyz=sum(costs[i,m]<costs[i,'xyz'] for i in ids),
                median_visits=np.median([r['visits'] for r in rr]) if m!='xyz' else '',
                queue_bytes=rr[0].get('queue_bytes',''),median_peak_rss_kib=np.median([r['peak_rss_kib'] for r in rr])))
    write(out,'timing',summary)
    comparisons=[]
    def compare(batch,xname,yname,x,y):
        ratio,lo,hi=pair(x,y)
        comparisons.append(dict(batch=batch,left=xname,right=yname,n=len(x),left_ms=np.mean(x),right_ms=np.mean(y),
                              ratio=ratio,lo=lo,hi=hi,left_faster=sum(a<b for a,b in zip(x,y))))
    compare('ring','queue','scan',*[ [costs[i,m] for i in IDS] for m in ('queue','scan') ])
    for name,methods,metric in [('queue',('queue','scan'),'total_ms'),('head_to_head',('iblt_sc','xyz'),'total_decode_ms')]:
        raw=index(rows(AUDIT/(name+'.csv')),lambda r:(int(r['trial']),r['method']))
        check(set(raw)=={(i,m) for i in IDS for m in methods} and
              all(r['matched']=='True' for r in raw.values()),'audit paired timing')
        check(all(sum(int(raw[i,m]['first']) for i in IDS)==15 for m in methods) and
              all(sum(int(raw[i,m]['first']) for m in methods)==1 for i in IDS),'audit order')
        compare('audit_'+name,'queue',methods[1],*[[float(raw[i,m][metric]) for i in IDS] for m in methods])
    write(out,'schedule',comparisons)

def width(base,out):
    get=lambda r:(r['label'],int(r['trial']),int(r['bits']))
    prior=index(rows(AUDIT/'sc.csv'),get)
    data=index(rows(base/'replay/width.csv'),lambda r:(*get(r),r['schedule']))
    cohorts={'full':IDS,'fresh':range(500),'archive':range(300)}
    expected={(c,i,b) for c,ids in cohorts.items() for i in ids for b in (32,16,8)}
    check(set(prior)==expected and set(data)=={(*key,s) for key in expected for s in (['scan','queue'] if key[2]==32 else ['scan'])},'width grid')
    oldrows=old()
    overlaps=index(rows(AUDIT/'diagnose8.csv'),lambda r:(r['cohort'],int(r['trial'])))
    bad=set()
    for (c,i,b,s),r in data.items():
        audit=prior[c,i,b]
        status=r['status']
        scan=data[c,i,32,'scan']
        if c=='full':
            a=ref(i)
            x=a['rows']['iblt_sc'][0]
            ids=(a['input_sha256'],x['seed'])
            check(scan['wire_hash']==x['payload_sha256'] and int(scan['bytes'])*8==x['payload_bits'],'full wire')
        elif c=='archive':
            x=oldrows[i]
            ids=(x['input_seed'],x['decoder_seed'])
            check(scan['status']==x['iblt_sc'],'archived SC status')
        else:
            ids=keys(100000,i)
        check((r['input_id'],r['decoder_seed'])==tuple(map(str,ids)),'width seeds')
        check(status in ('success','decode_failed','invalid','wrong') and int(r['peeled'])<=1000000,'work stop')
        check(int(r['logical'])==int(scan['logical'])-112000*(32-b) and
              int(r['bytes'])==(int(r['logical'])+7)//8,'checksum accounting')
        check(all(r[k]==audit[k] for k in ('bytes','wire_hash','alice_hash','bob_hash','input_id','decoder_seed'))
              and ('wrong_output' if status in ('invalid','wrong') else status)==audit['status'],'SC trace')
        if s=='scan':
            check(all(r[k]==audit[k] for k in ('visits','peeled')),'scan scheduling')
        if status=='invalid':
            check(b==8 and (c,i) in overlaps and int(r['overlap'])>0 and
                  r['overlap']==overlaps[c,i]['overlap'],'invalid output diagnosis')
            bad.add((c,i))
        if b==16 or s=='queue':
            check(all(r[k]==scan[k] for k in ('status','alice_hash','bob_hash')),'changed recovery')
    check(bad==set(overlaps),'missing invalid output')
    result=[]
    for b,s in [(32,'scan'),(32,'queue'),(16,'scan'),(8,'scan')]:
        size=np.mean([int(data['full',i,b,s]['bytes']) for i in IDS])
        for c,ids in cohorts.items():
            counts=Counter(data[c,i,b,s]['status'] for i in ids)
            lo,hi=wilson(counts['success'],len(ids))
            result.append(dict(bits=b,schedule=s,cohort=c,n=len(ids),success=counts['success'],lo=lo,hi=hi,
                          failed=counts['decode_failed'],invalid=counts['invalid'],wrong=counts['wrong'],
                          full_bytes=size,saving=1-414000/size))
    write(out,'width',result)

def cost(m,ell):
    return (m*(30*ell+(2*ell).bit_length())+7)//8

def retries(base,out):
    p=read(base/'replay/protocol.json')
    check(p['script']==sha(Path(__file__).with_name('replay.py')),'replay protocol')
    resume=base/'replay/resume.json'
    if resume.exists():
        rec=read(resume)
        historical=(base.resolve()==BASE.resolve() and
                    sha(resume)=='69424e4c8f87cf860aa988940b606bb6cc9fce1b7567197fc6baf22e78aea710')
        check((historical or rec['script']==sha(Path(__file__).with_name('resume_sweep.py'))) and
              rec['d'] in (10000,100000) and rec['trial'] in range(0,3000,20),'resume record')
    grid=configs()
    cohorts=defaultdict(dict)
    full=index(lines(base/'replay/full-retries.jsonl'),lambda r:(r['d'],r['name'],r['trial']))
    audit=index(lines(AUDIT/'full-retries.jsonl'),lambda r:(r['d'],r['name'],r['trial']))
    first=index(firsts(),lambda item:item[0])
    check(set(first)=={(*k,i) for k in grid for i in range(100)},'full input grid')
    check(set(full)==set(audit)=={key for key,(_,r) in first.items() if not r['success']},'full retry set')
    meta=inputs()
    for key,(_,r) in first.items():
        d,name,i=key
        mode,k,ell,m,z,alpha=grid[d,name]
        wire=cost(m,ell)
        check(r['M']==m and r['payload_bits']==wire*8 and r['failure'] in ('success','decode_failed'),'first full wire')
        total=wire
        if not r['success']:
            a=full[key]
            check(a['seed']==r['seed'] and a['sha256']==meta[d,i][1]['sha256'],'wrong full pair')
            check(all(a['first'][t]==r[t] for t in CHECK) and a['retry']['success'],'full failure replay')
            for stage in ('first','retry'):
                check(all(a[stage][t]==audit[key][stage][t] for t in (*CHECK,'work')),'full trace')
            check(a['retry']['payload_bits']==8*cost(2*m,ell),'retry wire')
            total+=1+cost(2*m,ell)
        cohorts['full',d,name][i]=(int(r['success']),wire,total)
    sweep=rows(base/'replay/sweep.csv')
    check(sweep==rows(AUDIT/'sweep.csv'),'difference replays diverged')
    groups=defaultdict(list)
    expected={}
    old_seeds={int(r['input_seed']) for r in rows(ROOT/'results/final/heldout/trials.csv')}
    seeds=set()
    for d in (10000,100000):
        cfg=sweep_grid(d)
        check(p['grid'][str(d)]=={k:list(v) for k,v in cfg.items()} and
              read(AUDIT/'sweep_plan.json')[str(d)]==[[k,*v] for k,v in cfg.items()],'sweep profiles')
        for i in range(3000):
            seed,decoder=keys(d,i)
            seeds.add(seed)
            for name,v in cfg.items():
                expected[d,i,name]=(seed,decoder,v)
    check(len(seeds)==6000 and not seeds.intersection(old_seeds),'seed reuse')
    for r in sweep:
        groups[int(r['d']),int(r['trial']),r['name']].append(r)
    check(set(groups)==set(expected),'incomplete retry grid')
    for key,attempts in groups.items():
        d,i,name=key
        seed,decoder,(_,k,ell,m,z,alpha)=expected[key]
        count=1+int(attempts[0]['status']=='decode_failed')
        check(len(attempts)==count and attempts[-1]['status']=='success','retry policy')
        for j,r in enumerate(attempts):
            check((int(r['input_seed']),int(r['decoder_seed']),int(r['retry']))==(seed,decoder,j),'unpaired input')
            check(r['stop']=='none' and int(r['bytes'])==cost(m<<j,ell) and
                  0<=int(r['items'])<=d and 0<=int(r['steps'])<=(m<<j)+k*int(r['items']),'work or wire')
            if r['status']=='success': check(int(r['items'])==d,'incomplete peel')
        method='k2'+name if name.startswith('ell') else name
        cohorts['fresh',d,method][i]=(int(count==1),cost(m,ell),sum(int(r['bytes']) for r in attempts)+count-1)
    table=[]
    contrasts=[]
    for (c,d,name),obs in sorted(cohorts.items()):
        n=100 if c=='full' else 3000
        check(sorted(obs)==list(range(n)),'incomplete cohort')
        x=np.array([obs[i] for i in range(n)])
        hits=int(x[:,0].sum())
        lo,hi=wilson(hits,n)
        table.append(dict(cohort=c,d=d,method=name,ell=grid[d,name][2],M=grid[d,name][3],n=n,success=hits,
                          rate=hits/n,lo=lo,hi=hi,wire=x[:,1].mean(),total=x[:,2].mean()))
        if name not in ('circular','k2ell6'): continue
        for other in (['naive','iid'] if name=='circular' else ['k2ell4','k2ell8','k2ell10']):
            y=np.array([cohorts[c,d,other][i] for i in range(n)])
            ratio,low,high=pair(x[:,2],y[:,2],True)
            contrasts.append(dict(cohort=c,d=d,left=name,ref=other,wire_saving=1-x[:,1].mean()/y[:,1].mean(),
                             retry_saving=1-ratio,lo=1-high,hi=1-low))
    write(out,'budget',table)
    write(out,'contrast',contrasts)
    print('Verified',len(full),'full-set retries and',len(sweep)-len(groups),'difference retries from',len(groups),'first attempts.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',type=Path,default=BASE)
    parser.add_argument('--out',type=Path,required=True)
    a=parser.parse_args()
    a.out.mkdir(exist_ok=False,parents=True)
    validate(rows(a.base/'boundary.csv'))
    timing(a.base,a.out)
    width(a.base,a.out)
    retries(a.base,a.out)
    print('Verified domain tests, paired scheduling, SC widths and retry comparisons.')

if __name__=='__main__':main()
