"""Validate campaign coverage and independently aggregate raw observations."""
import csv
import json
import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
from ablation import wilson, ROOT, MODES, SCALES, HERE, sha, choose
from routeviews import METHODS, pairs, profiles, config
from measure import CHECK


def load(p):
    return json.loads(p.read_text())


def read(p):
    return [json.loads(line) for line in p.read_text().splitlines()]


def check(ok,msg):
    if not ok:
        raise ValueError(msg)


def group(rows,*fields):
    g=defaultdict(list)
    for r in rows:
        g[tuple(r[k] for k in fields)].append(r)
    return g


def export(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def estimates(values,label):
    # Resample the five input pairs. Repeated timings of a pair share one draw.
    x=np.array(values,dtype=float)
    check(len(x)==5 and np.isfinite(x).all(),'expected five finite input means')
    samples=np.random.default_rng(223).choice(x,size=(10000,len(x))).mean(axis=1)
    lo,hi=np.quantile(samples,[.025,.975])
    return {label:x.mean(),label+'_lo':lo,label+'_hi':hi}


def timed(rows):
    groups=group(rows,'trial')
    check(len(groups)==5,'timing cohort')
    u,d=[],[]
    for key,rr in sorted(groups.items()):
        check(sorted(r['repetition'] for r in rr)==[0,1,2] and all(r['success'] for r in rr),'timing trials')
        check(len({r['payload_sha256'] for r in rr})==1,'wire changed across repeats')
        u.append(np.mean([(r['update_alice']+r['update_bob'])*50 for r in rr]))
        d.append(np.mean([(r['sender']+r['transfer']+r['receiver'])*1e3 for r in rr]))
    size,={r['payload_bits']//8 for r in rows}
    return dict(wire_bytes=size,R=size*8/(30*rows[0]['d']),
                **estimates(u,'update_ns'),**estimates(d,'decode_ms'))


def evaluation(rr):
    check(sorted(r['trial'] for r in rr)==list(range(100)), 'evaluation coverage')
    check(all(r['failure'] in ('success','decode_failed') for r in rr),'unexpected error')
    n=sum(r['success'] for r in rr)
    lo,hi=wilson(n,100)
    return dict(successes=n,trials=100,wilson_lo=lo,wilson_hi=hi)


def replay(folder):
    meta=load(folder/'protocol.json')
    check(load(folder/'checks.json')['passed'],'failed replay')
    check(sha(ROOT/'scripts/jobs'/meta['jobs'])==meta['jobs_sha256'],'changed replay plan')
    jobs={j['id']:j for j in read(ROOT/'scripts/jobs'/meta['jobs']) if j['engine'].startswith('xyz')
          and (meta['jobs']=='main-comparison.jsonl' or j['d']==100000)}
    rows=read(folder/'raw.jsonl')
    for r in rows:
        j=jobs[r['id']]
        check(all(r[k]==j['expected'][k] for k in CHECK) and not r['mismatches'],'archive mismatch')
        check((r['d'],r['trial'],r['repetition'])==(j['d'],j['trial'],j['repetition']),'job identity')
        check([r['k'],r['ell'],r['M']]==[int(j['args'][i]) for i in (2,3,5)],'config')
    for variant in meta['executables']:
        ids=sorted(j['id'] for j in jobs.values() if variant=='revised' or int(j['args'][3])>=8)
        check(ids==sorted(r['id'] for r in rows if r['variant']==variant),'incomplete replay')
    return rows


def summarize(out):
    protocol=load(out/'ablation/protocol.json')
    check(choose()==protocol['configs'],'inconsistent capacity selection')
    for folder in ['ablation','reliability']:
        check(load(out/folder/'protocol.json')['inputs']==sha(HERE/'ablation-inputs.json'),'input manifest mismatch')
    route_protocol=load(out/'routeviews/protocol.json')
    check(route_protocol['manifest']==sha(HERE/'snapshots.json'),'snapshot manifest mismatch')
    counts={r['file']:r for r in load(HERE/'snapshots.json')['files']}
    table=profiles()
    check({int(k):v for k,v in route_protocol['profiles'].items()}==
          {d:{k:list(a) for k,a in v.items()} for d,v in table.items()},'sizing rule')
    params=replay(out/'parameters')
    main=replay(out/'main')
    rel=group(read(out/'reliability/raw.jsonl'),'k','ell','M')
    val=group(read(out/'ablation/validation.jsonl'),'d','mode','M')
    timing=group(read(out/'ablation/timing.jsonl'),'d','mode','M')
    selected=load(out/'ablation/selected.json')
    routes=read(out/'routeviews/raw.jsonl')
    for folder in ['reliability','ablation','main','routeviews','control']:
        meta=load(out/folder/'protocol.json')
        binary=meta['binary'] if 'binary' in meta else meta['executables'].get('xyz',meta['executables'].get('revised'))
        check(binary==load(out/'parameters/protocol.json')['executables']['revised'],'different XYZ binary')
    P,A,S,R,W=[],[],[],[],[]
    for (v,k,l,m),rr in sorted(group(params,'variant','k','ell','M').items()):
        metrics=evaluation(rel[k,l,m])
        if v=='original':
            # Reliability was measured for the revised engine only.
            metrics={field:None for field in metrics}
        P.append(dict(variant=v,k=k,ell=l,M=m,**timed([r for r in rr if r['success']]),**metrics))
    check(len(rel)==12 and len([p for p in P if p['variant']=='revised'])==12,'parameter grid')
    for (d,),rr in sorted(group(main,'d').items()):
        S.append(dict(d=d,**timed(rr)))
    for (d,mode,m),rr in sorted(val.items()):
        ids=selected[str(d)]
        t=[r for r in timing[d,mode,m] if r['trial'] in ids]
        check(all(r['payload_bits']==184*m for r in rr+t),'XYZ wire accounting')
        A.append(dict(d=d,mode=mode,M=m,**timed(t),**evaluation(rr)))
    check({(r['d'],r['mode']) for r in A}=={(d,m) for d in SCALES for m in MODES},'ablation grid')
    paired=group([r for rr in timing.values() for r in rr],'d','trial')
    for d in SCALES:
        ok=[]
        for (scale,t),rows in sorted(paired.items()):
            if scale!=d:
                continue
            for (rep,),rep_rows in group(rows,'repetition').items():
                check(sorted(x['mode'] for x in rep_rows)==sorted(MODES),'unmatched timing trial')
            if all(x['success'] for x in rows):
                ok.append(t)
        check(ok[:5]==selected[str(d)],'success selection differs from the protocol')
    check(load(out/'control/protocol.json')['reference']==sha(out/'ablation/validation.jsonl'),
          'control uses a different reference')
    controls=group(read(out/'control/raw.jsonl'),'d','M','z')
    control_table=[]
    for c in protocol['configs']:
        if c['mode']!='circular':
            continue
        d,m,z=c['d'],c['M'],c['z']
        on=val[d,'circular',m]
        off=controls[d,m,z]
        index={r['trial']:r for r in on}
        check(all((r['seed'],r['payload_bits'])==(index[r['trial']]['seed'],184*m) for r in off),
              'unmatched fixed-window control')
        for a,rows in [(c['a'],on),(0.,off)]:
            control_table.append(dict(d=d,M=m,z=z,a=a,**evaluation(rows)))
    check(len(controls)==2 and len(control_table)==4,'missing control')
    export(out/'control.csv',control_table)
    pairs_seen=set()
    for (h,old,new,method),rr in sorted(group(routes,'hours','old','new','method').items()):
        pairs_seen.add((h,old,new,method))
        check(sorted(r['repetition'] for r in rr)==[0,1,2],'route repetitions')
        fst=rr[0]
        for r in rr:
            check(r['success'] and r['d']==r['added']+r['removed'],'route outcome')
            check((r['n_old'],r['n_new'])==(counts[old]['count'],counts[new]['count']),'snapshot counts')
            check(r['tail_bytes']==4+5*counts[new]['long_count'],'long-prefix message')
            check(all(x['config']==config(table,r['d'],method,i) for i,x in enumerate(r['attempts'])),
                  'route budget mismatch')
            check(r['first_success']==r['attempts'][0]['success'] and r['attempts'][-1]['success'],
                  'attempt mismatch')
            for key,fields,overhead in [('build_s',['update_alice','update_bob'],'partition_s'),
                                        ('decode_s',['sender','transfer','receiver'],'tail_decode_s')]:
                elapsed=r[overhead]+sum(sum(x[f] for f in fields) for x in r['attempts'])
                check(abs(elapsed-r[key])<1e-12,'route CPU accounting')
            check(r['n_new']-r['n_old']==r['added']-r['removed'],'directed counts')
            check(r['wire_bytes']==r['tail_bytes']+len(r['attempts'])-1+
                  sum(x['payload_bits']//8 for x in r['attempts']),'route bytes')
            check(r['wire_bytes']==fst['wire_bytes'] and r['tail_sha256']==fst['tail_sha256'],'unstable message')
        W.append(dict(hours=h,old=old,new=new,method=method,d=fst['d'],added=fst['added'],
                      removed=fst['removed'],tail_bytes=fst['tail_bytes'],wire_bytes=fst['wire_bytes'],
                      first_success=fst['first_success'],build_ms=np.mean([r['build_s'] for r in rr])*1000,
                      decode_ms=np.mean([r['decode_s'] for r in rr])*1000))
    check(pairs_seen=={(h,a,b,m) for h,a,b in pairs() for m in METHODS},'missing window')
    for _,rr in group(routes,'hours','old','new').items():
        check(len({(r['attempts'][-1]['alice_hash'],r['attempts'][-1]['bob_hash'],
                    r['tail_sha256']) for r in rr})==1,'route disagreement')
    for (h,method),rr in sorted(group(W,'hours','method').items()):
        item=dict(hours=h,method=method,n=len(rr),first_success=sum(r['first_success'] for r in rr))
        for key in ('d','tail_bytes','wire_bytes','build_ms','decode_ms'):
            values=[r[key] for r in rr]
            item.update({key:np.mean(values),key+'_min':min(values),key+'_max':max(values)})
        R.append(item)
    for name,rows in [('parameters',P),('ablation',A),('main',S),('routeviews',R),('windows',W)]:
        export(out/(name+'.csv'),rows)
    return P,A,S,R


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT/'results/revision')
    for table in summarize(parser.parse_args().root):
        for r in table:
            print(' '.join(f'{k}={v:.4g}' if isinstance(v,float) else f'{k}={v}' for k,v in r.items()
                           if not k.endswith(('_lo','_hi','_min','_max'))))
