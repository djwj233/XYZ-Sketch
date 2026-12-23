"""Audit the complete matched experiment and generate the paper tables."""
import argparse, csv, json
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from campaign import BASE,ROOT,PROFILES,METHODS,FRESH,ORIGINAL,sha,read,seed,reference,compare,plan
from windows import pairs,REPETITIONS
from ablation import wilson
import recovery

HERE=Path(__file__).parent
E=BASE/'evidence'
FINAL=ROOT/'results/final'

def check(x,msg):
    if not x:raise ValueError(msg)

def rows(path):
    with path.open() as f:return list(csv.DictReader(f))

def lines(path):
    return list(map(json.loads,path.read_text().splitlines()))

def write(out,name,data):
    with (out/(name+'.csv')).open('x') as f:
        w=csv.DictWriter(f,list(data[0]))
        w.writeheader()
        w.writerows(data)

def ci(r,key,x,draws):
    r[key]=float(np.mean(x))
    r[key+'_lo'],r[key+'_hi']=np.quantile(draws,[.025,.975])

def decoder(x):
    return 1000*(x['sender']+x['transfer']+x['receiver'])

def update(x):
    return 1000*(x['update_alice']+x['update_bob'])

def verify(seq,cpu,m,rnd,size,k,limit,d):
    check(seq and seq[-1]['success'] and not any(a['success'] for a in seq[:-1]),'wrong retries')
    for j,x in enumerate(seq):
        res=size<<j
        cells=((res+res//2+3)//4)*4 if m=='external_iblt' else res
        b=limit if limit is not None else cells*(6 if m=='xyz' else 1)
        check(x['cells']==cells and x['resource']==res and x['seed']==rnd and x['algorithm']==m,'table')
        check(x['stop']=='none' and x['limit']==b and 0<=x['items']<=b and cells<=x['steps']<=cells+k*b,'work')
        check(x['failure']==('success' if x['success'] else 'decode_failed') and
              (not x['success'] or x['items']==d),'status')
        check(x['affinity']==str(cpu) and x['end_ns']>x['begin_ns'],'affinity')
        check(x['state_bits']==x['payload_bits'] and x['control_bits']==0 and x['payload_bits']==8*((x['logical_bits']+7)//8) and
              (m!='xyz' or x['logical_bits']==184*cells),'wire')
        stages=['parse','subtract','peel','normalize']
        check(all(x[t]>=0 for t in stages+['sender','transfer','update_alice','update_bob','setup']) and
              abs(sum(x[t] for t in stages)-x['receiver'])<1e-10,'stage sum')

def metrics(seq):
    x=seq[0]
    cpu=sum(decoder(r)+update(r) for r in seq)
    data=dict(update_ns=update(x)/20,decode_ms=decoder(x),first_ms=update(x)+decoder(x),
              total_ms=cpu,with_setup_ms=cpu+1000*sum(r['setup'] for r in seq),
              wire=x['payload_bits']//8,total_bytes=sum(r['payload_bits']//8 for r in seq)+len(seq)-1)
    for k in ('setup','sender','transfer','parse','subtract','peel','normalize'):
        data[k+'_ms']=1000*x[k]
    a,b=x['occupancy']
    def busy(k):
        delta=b[k][0]-a[k][0]
        return (b[k][1]-a[k][1])/delta if delta else 0
    data['host_busy']=busy('cpu')
    data['sibling_busy']=sum(busy(k) for k in a if k not in ('cpu','cpu'+x['affinity']))
    return data

def batches(out):
    fresh=read(FRESH)
    old={(v['d'],v['trial']):v for v in read(ORIGINAL).values()}
    trials,contrasts=[],[]
    for kind in ('fresh','archive','serial'):
        src=BASE/kind
        meta=read(src/'protocol.json')
        cpus=meta['cpus']
        tasks=plan(kind)
        check(cpus and len(cpus)==len(set(cpus)) and (kind!='serial' or len(cpus)==1),'workers')
        check(meta['kind']==kind and meta['plan']==list(map(list,tasks)) and meta['script']==sha(HERE/'campaign.py')
              and meta['exe']==read(BASE/'fresh/protocol.json')['exe'] and meta['seed_driver']==sha(HERE/'data.py')
              and meta['inputs']==sha(FRESH if kind=='fresh' else ORIGINAL) and
              meta['profiles']==sha(FINAL/'selected.json'),'protocol')
        check({f.name for f in src.glob('*-*.json')}=={f'{d}-{i}.json' for d,i,_ in tasks},'trial set')
        grouped=defaultdict(dict)
        for j,(d,i,order) in enumerate(tasks):
            r=read(src/f'{d}-{i}.json')
            cpu=r['cpu']
            runs=r['runs']
            check((r['d'],r['i'])==(d,i) and cpu==cpus[j%len(cpus)] and list(runs)==order,'schedule')
            if kind=='fresh':
                info=fresh[f'{d}-{i}.bin']
                rnd=seed(d,i,'decoder')
                check(info['seeds']==[seed(d,i,t) for t in ('identity','alice','bob')] and rnd==info['decoder'],'seed')
            else:
                info=old[d,i]
                ref=reference(d,i)
                rnd=ref['rows']['xyz'][0]['seed']
            check(r['input_sha256']==info['sha256'],'dataset')
            seq=[runs[m][a] for a in (0,1) for m in order if a<len(runs[m])]
            check(all(a['end_ns']<=b['begin_ns'] for a,b in zip(seq,seq[1:])),'timing order')
            for m,rr in runs.items():
                check(len(rr)<=2,'retry count')
                verify(rr,cpu,m,rnd,*PROFILES[d][m][:2],d,d)
                if kind=='fresh':
                    check(all(rr[-1][p+'_hash']==info[p] for p in ('alice','bob')),'truth')
                else:
                    check(len(rr)==len(ref['rows'][m]),'retry mismatch')
                    for x,y in zip(rr,ref['rows'][m]):compare(x,y)
            grouped[d][i]=runs
        for d,group in sorted(grouped.items()):
            check(len(group)==30,'pair count')
            samples=[group[i] for i in sorted(group)]
            ix=np.random.default_rng(4223).integers(30,size=(10000,30))
            joint=np.array([all(a[m][0]['success'] for m in METHODS) for a in samples])
            by={}
            for m in METHODS:
                vals=[metrics(a[m]) for a in samples]
                ok=np.array([a[m][0]['success'] for a in samples])
                p=dict(batch=kind,d=d,method=m,n=len(samples),success=sum(ok),joint_n=sum(joint))
                for key in vals[0]:
                    x=np.array([v[key] for v in vals])
                    by[m,key]=x
                    if key.endswith('_ns') or key in ('decode_ms','wire','total_ms','total_bytes','with_setup_ms'):
                        ci(p,key,x,x[ix].mean(1))
                    else:p[key]=x.mean()
                    if key in ('update_ns','decode_ms','first_ms'):
                        for label,mask in [('success',ok),('failure',~ok),('joint',joint)]:
                            p[label+'_'+key]=x[mask].mean() if mask.any() else ''
                trials.append(p)
            for m in METHODS[1:]:
                for key in ('update_ns','decode_ms','wire','total_bytes','total_ms','with_setup_ms'):
                    for label,mask in [('all',np.ones(30,dtype=bool)),('joint',joint)]:
                        x,y=by['xyz',key][mask],by[m,key][mask]
                        sub=ix if label=='all' else np.random.default_rng(4223).integers(len(x),size=(10000,len(x)))
                        draws=x[sub].mean(1)/y[sub].mean(1)
                        p=dict(batch=kind,d=d,ref=m,metric=key,group=label,n=len(x))
                        ci(p,'xyz_over_ref',x.mean()/y.mean(),draws)
                        ci(p,'saving',1-x.mean()/y.mean(),1-draws)
                        contrasts.append(p)
    write(out,'timing',trials)
    write(out,'contrast',contrasts)

def controls(out):
    result=[]
    for name,path in [('review1',E/'collect.jsonl'),('review2',E/'repeat.jsonl'),('same_table',BASE/'control/times.jsonl')]:
        data=lines(path)
        by={}
        control=name=='same_table'
        if control:
            meta=read(path.parent/'protocol.json')
            check(meta['script']==sha(HERE/'control.py') and sorted(meta['ids'])==list(range(35,65)),'control protocol')
        for r in data:
            i=r.get('i',r.get('id'))
            ref=reference(100000,i)
            m=r['algorithm'] if control else dict(vec='array',xyz='xyz',tree='tree')[r['method']]
            j=r.get('attempt',0)
            compare(r,ref['rows']['xyz' if m=='xyz' else 'iblt_sc'][j])
            if not control:check(r['matched'] and r['input_sha256']==ref['input_sha256'],'review identity')
            else:check(m==('array' if (meta['ids'].index(i)+r['rank'])%2 else 'tree'),'order')
            if not j:by[i,m]=r
        check(len(data)==(60 if control else 91) and len(by)==(60 if control else 90),'control counts')
        if control:check(all(by[i,'array']['trace']==by[i,'tree']['trace'] for i in range(35,65)),'queue work')
        for m in (['array'] if control else ['array','xyz']):
            x,y=[np.array([decoder(by[i,k]) for i in range(35,65)]) for k in (m,'tree')]
            ix=np.random.default_rng(4223).integers(30,size=(10000,30))
            p=dict(batch=name,method=m,n=len(x),tree_ms=y.mean(),decode_ms=x.mean())
            ci(p,'saving',1-x.mean()/y.mean(),1-x[ix].mean(1)/y[ix].mean(1))
            result.append(p)
    write(out,'control',result)

def routes(out):
    src=BASE/'routes'
    meta=read(src/'protocol.json')
    check(meta['script']==sha(HERE/'routes.py') and meta['exe']==read(BASE/'fresh/protocol.json')['exe'],'route driver')
    windows=defaultdict(list)
    for h,old,new in pairs():
        path=f'{h}-{old}.jsonl'
        a,b=lines(src/path),lines(FINAL/'routes'/path)
        check(len(a)==len(b)==24,'window runs')
        for r,s in zip(a,b):
            check(all(r[k]==s[k] for k in ('hours','old','new','policy','method','bound','repetition','d','short_d',
                  'added','removed','tail_bytes','tail_sha256','n_new','n_old')),'window')
            seq=r['attempts']
            check(len(seq)==len(s['attempts']) and r['cpu'] in meta['cpus'],'route sequence')
            m,policy=r['method'],r['policy']
            for x,y in zip(seq,s['attempts']):compare(x,y)
            c=s['attempts'][0]['config']
            verify(seq,r['cpu'],m,s['seed'],c['resource'],c['k'],r['d'] if policy=='known' else None,r['short_d'])
            wire=sum(x['payload_bits']//8 for x in seq)+len(seq)-1+r['tail_bytes']
            check(wire==s['wire_bytes'],'prefix bytes')
            build=sum(map(update,seq))+1000*r['partition_s']
            decode=sum(map(decoder,seq))+1000*r['tail_decode_s']
            windows[h,policy,m,old].append([r['d'],len(seq),wire,build,decode,build+decode,
                                          build+decode+1000*sum(x['setup'] for x in seq)])
    check(len(windows)==300,'windows')
    result=[]
    for h,p,m in sorted({k[:3] for k in windows}):
        sub=[v for k,v in windows.items() if k[:3]==(h,p,m)]
        check(len(sub)==5 and all(len(v)==REPETITIONS[p] for v in sub),'window denominator')
        data=np.array([np.mean(v,axis=0) for v in sub])
        row=dict(hours=h,policy=p,method=m,n=5)
        for name,x in zip(('d','attempts','wire_bytes','build_ms','decode_ms','total_ms','with_setup_ms'),data.T):
            row.update({name:x.mean(),name+'_min':x.min(),name+'_max':x.max()})
        result.append(row)
    write(out,'routeviews',result)

def sensitivity(out):
    sup=BASE/'supplement'
    meta=read(sup/'protocol.json')
    check(meta['script']==sha(HERE/'supplement.py'),'supplement script')
    data=rows(sup/'width.csv')
    check(data==rows(E/'width.csv') and len(data)==830,'width trace')
    old={(r['label'],r['trial']):r for r in rows(ROOT/'results/third/replay/width.csv')
         if r['bits']=='32' and r['schedule']=='scan'}
    for r in data:
        s=old[r['label'],r['trial']]
        check(r['bits']=='12' and all(r[k]==s[k] for k in ('input_id','decoder_seed','status','alice_hash','bob_hash'))
              and int(s['logical'])-int(r['logical'])==112000*20 and
              int(r['bytes'])==(int(r['logical'])+7)//8,'12-bit sensitivity')
    size=np.mean([int(r['bytes']) for r in data if r['label']=='full'])
    result=rows(ROOT/'results/third/summary/width.csv')
    for label,n in [('full',30),('archive',300),('fresh',500)]:
        counts=Counter(r['status'] for r in data if r['label']==label)
        check(sum(counts.values())==n,'width cohort')
        lo,hi=wilson(counts['success'],n)
        result.append(dict(bits=12,schedule='scan',cohort=label,n=n,success=counts['success'],lo=lo,hi=hi,
                           failed=counts['decode_failed'],invalid=counts['invalid'],wrong=counts['wrong'],
                           full_bytes=size,saving=1-414000/size))
    write(out,'width',result)
    eq=rows(sup/'equal.csv')
    normalize=lambda data:sorted(tuple(r.values()) for r in data)
    check(normalize(eq)==normalize(rows(E/'equal.csv')+rows(E/'controls.csv')) and len(eq)==16152,'equal budget replay')
    groups=defaultdict(list)
    for r in eq:groups[r['name'],int(r['id'])].append(r)
    check(len(groups)==14000 and len({(r['id'],r['input_seed'],r['decoder_seed']) for r in eq})==2000,'paired samples')
    results=[]
    vals={}
    for name,(_,k,ell,m,z,a) in sorted(meta['grid'].items()):
        bits=ell*30+(2*ell).bit_length()
        if name.startswith('cap'):check(m==414000*8//bits,'cap')
        costs=[]
        for i in range(2000):
            rr=groups[name,i]
            check(len(rr)==1+int(rr[0]['state']=='decode_failed') and rr[-1]['state']=='success' and
                  rr[-1]['items']=='100000','retry')
            for j,r in enumerate(rr):
                check(int(r['retry'])==j and int(r['bytes'])==((m<<j)*bits+7)//8 and r['stop']=='none','bytes')
            costs.append([len(rr)==1,sum(int(r['bytes']) for r in rr)+len(rr)-1])
        x=vals[name]=np.array(costs)
        ok=x[:,0].sum()
        lo,hi=wilson(ok,2000)
        results.append(dict(config=name,ell=ell,cells=m,z=z,alpha=a,n=2000,success=ok,rate=ok/2000,
                            lo=lo,hi=hi,first=(m*bits+7)//8,total=x[:,1].mean()))
    write(out,'equal',results)
    result=[]
    for left,ref in [('cap8','cap6'),('cap10','cap6'),('cap4','original4'),('cap8','original8'),('cap10','original10')]:
        x,y=vals[left],vals[ref]
        values,freq=np.unique(np.c_[x,y],axis=0,return_counts=True)
        draws=np.random.default_rng(4223).multinomial(2000,freq/2000,10000)@values
        r=dict(left=left,ref=ref)
        ci(r,'delta_rate',x[:,0]-y[:,0],(draws[:,0]-draws[:,2])/2000)
        ci(r,'saving',1-x[:,1].mean()/y[:,1].mean(),1-draws[:,1]/draws[:,3])
        result.append(r)
    write(out,'equal-paired',result)

def validation(out):
    with (BASE/'recovery.csv').open() as f:
        r=csv.reader(f)
        check(next(r)==['d','trial',*METHODS] and list(r)==list(map(recovery.expected,recovery.source())),
              'held-out replay')
    follow=rows(BASE/'independent.csv')
    independent=list(recovery.independent())
    check(len(follow)==len(independent)==20050 and len({x['input_seed'] for x in independent})==len(follow)
          and not ({x['input_seed'] for x in independent}&{int(x['input_seed']) for x in recovery.source()}),
          'validation seeds')
    check(all((int(r['d']),int(r['trial']))==(s['d'],s['trial']) and
              {r[m] for m in METHODS}<={'success','decode_failed'} for r,s in zip(follow,independent)),
          'independent outcomes')
    results=[]
    for d in sorted(PROFILES):
        for m in METHODS:
            data=[r for r in follow if int(r['d'])==d]
            n=len(data)
            ok=sum(r[m]=='success' for r in data)
            lo,hi=wilson(ok,n)
            results.append(dict(d=d,method=m,trials=n,successes=ok,failures=n-ok,rate=ok/n,wilson_lo=lo,wilson_hi=hi))
    write(out,'validation',results)
    old=read(ORIGINAL).values()
    new=read(FRESH).values()
    cal=rows(E/'grid_inputs.csv')
    placement=[r for r in read(ROOT/'scripts/revision/ablation-inputs.json').values() if r['stage']=='evaluation_epoch0']
    digest=lambda data:{r['sha256'] for r in data}
    check(len(digest(new))==270 and not digest(new)&(digest(cal)|digest(placement)|digest(old)),'new cohort')
    check(len(digest(cal))==200 and not digest(cal)&(digest(placement)|digest(old)),'calibration split')
    overlap=[]
    for d in sorted(PROFILES):
        sets=[digest(r for r in group if int(r['d'])==d) for group in (old,placement,cal,new)]
        a,b,c,n=sets
        check(len(a)==len(n)==30 and (not b or (len(b)==len(c)==100 and a<=b)),'overlap')
        overlap.append(dict(d=d,original=len(a),placement=len(b),calibration=len(c),fresh=len(n),
                            original_in_placement=len(a&b),fresh_overlaps=len(n&(a|b|c))))
    write(out,'overlap',overlap)
    check(rows(BASE/'grid.csv')==rows(E/'grid_out.csv'),'grid replay')
    index=lambda r:(int(r['d']),r['mode'],int(r['M']),int(r['id']))
    ref={index(r):r for r in rows(E/'grid_ref.csv')}
    expected=read(ROOT/'results/sharp/summary.json')+read(ROOT/'scripts/revision/calibration-d100000.json')
    check(len(ref)==23400 and len(expected)==234,'grid counts')
    outrows=[]
    for r in expected:
        d,m,mode=r['d'],r['M'],r['mode']
        rr=[ref[d,mode,m,i] for i in range(100)]
        check(all(int(x['payload_bits'])==r['total_payload_bits']==184*m and int(x['z'])==r['z']
                  and abs(float(x['a'])-r['a'])<1e-12 for x in rr),'grid profile')
        count=sum(x['failure']=='success' for x in rr)
        check(count==r['successes'],'grid successes')
        outrows.append(dict(d=d,mode=mode,M=m,z=r['z'],a=r['a'],trials=len(rr),success=count))
    observations=rows(BASE/'grid.csv')
    check(len(observations)==len({index(x) for x in observations})==23400,'grid completeness')
    for x in observations:
        check(ref[index(x)]['failure']==x['status'] and x['stop']=='none' and
              int(x['steps'])<=int(x['M'])+2*int(x['items']) and int(x['items'])<=int(x['d']) and
              int(x['matched_fields'])==(5 if x['d']=='10000' else 6),'grid trace')
    write(out,'calibration',outrows)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    global BASE
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--base',type=Path,default=BASE,help='Measurement directory, compared with the frozen protocols')
    args=p.parse_args()
    BASE=args.base
    out=args.out
    out.mkdir(parents=True,exist_ok=False)
    for fn in (batches,controls,sensitivity,routes,validation):
        fn(out)
        print('Verified',fn.__name__,flush=True)
if __name__=='__main__':main()
