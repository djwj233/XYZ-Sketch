"""Validate denominators, directed recovery, retries and protocol identity before reporting."""
import argparse
import csv
import hashlib
import math
import json
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from benchmark import ROOT, HERE, PLAN, PROFILES, METHODS, OLD, CHECK, schedule, seed, sha
import followup
import capacity
from reliability import HEADER, cases, methods, identity
from windows import REV, REPETITIONS, LIMIT, estimate
from routeviews import config, pairs
from sharp import wilson
from summarize import check, load, read, group, export
from ablation import choose

PREV=ROOT/'results/revision'
FINAL=ROOT/'results/final'
LABELS=dict(zip(METHODS,['XYZ','IBLT','IBLT+SC']))
FIELDS=['update_alice','update_bob','sender','transfer','receiver']


def proportion(status):
    n=len(status)
    c=Counter(status)
    check(n and not set(c)-{'success','decode_failed','wrong_output'},'unknown recovery status')
    x=c['success']
    lo,hi=wilson(x,n)
    return dict(trials=n,successes=x,failures=c['decode_failed'],wrong=c['wrong_output'],
                rate=x/n,wilson_lo=lo,wilson_hi=hi,observed_target=x/n>=PLAN['target'],
                lower_meets_target=lo>=PLAN['target'])


def recovery(base,out):
    meta=load(base/'heldout/protocol.json')
    check(meta['protocol']==sha(HERE/'protocol.json') and meta['driver']==sha(HERE/'paired.cpp')
          and meta['script']==sha(HERE/'reliability.py') and meta['seed_source']==sha(HERE/'benchmark.py')
          and meta['cases']==list(map(list,cases())),'recovery protocol')
    groups=[]
    with (base/'heldout/trials.csv').open() as f:
        lines=csv.reader(f)
        check(next(lines)==HEADER,'recovery fields')
        for label,d,na,n in cases():
            ids=set()
            results=defaultdict(list)
            for i in range(n):
                row=next(lines)
                key=identity(label,d,na,i)
                check(row[:7]==list(map(str,key)) and len(row)==len(HEADER),'unexpected recovery input')
                ids.add(key[-1] if label=='fixed_keys' else key[4])
                for name,x in zip(HEADER[7:],row[7:]):
                    check(bool(x)==(name in methods(label,d)),'recovery method coverage')
                    if x: results[name].append(x)
            check(len(ids)==n,'duplicate key set or salt')
            for name,status in results.items():
                groups.append(dict(scenario=label,d=d,alice_only=na,method=name,**proportion(status)))
        check(next(lines,None) is None,'extra recovery rows')
    folder=base/'followup'
    fmeta=load(folder/'protocol.json')
    check(fmeta['script']==sha(HERE/'followup.py') and fmeta['protocol']==meta['protocol'] and
          fmeta['executables']['paired-recovery']==meta['exe'] and fmeta['fresh_trials']==followup.COUNT and
          fmeta['inputs']==sha(HERE/'inputs.json'),'follow-up provenance')
    check(fmeta['profile']==dict(PROFILES[followup.D],iblt_sc=[followup.SC,5,51,0]),'follow-up budget')
    check(len(list(folder.glob('recovery-*.json')))==followup.COUNT,'follow-up coverage')
    extra=[]
    for i in range(followup.COUNT):
        r=load(folder/f'recovery-{i}.json')
        check([r[k] for k in HEADER[:7]]==followup.keys(i),'follow-up seeds')
        extra.append(r)
    for name in METHODS:
        groups.append(dict(scenario='followup',d=followup.D,alice_only=followup.D//2,method=name,
                           **proportion([r[name] for r in extra])))
    export(out/'recovery.csv',groups)
    chosen=[r for r in groups if r['scenario']==('followup' if r['d']==followup.D else 'balanced')
            and r['method'] in METHODS]
    check(len(chosen)==27,'incomplete recovery curve')
    export(out/'main-recovery.csv',chosen)
    selected=dict(PLAN['profiles'])
    selected[str(followup.D)]=fmeta['profile']
    (out/'selected.json').write_text(json.dumps(dict(
        fields=['resource','k','z','a'],xyz_ell=6,xyz_mode='circular',
        standard_iblt_resource='expected entries',profiles=selected,
        original=meta['protocol'],followup=fmeta['script']),indent=2)+'\n')
    return groups


def equivalence(base,out):
    meta=load(base/'equivalence/protocol.json')
    exes=load(base/'full/protocol.json')['executables']
    check(meta['xyz']==exes['xyz'] and meta['generator']==exes['dataset'],'equivalence binaries')
    check(meta['source']==sha(HERE/'full_pair.py') and meta['N']==PLAN['n'],'full-pair protocol')
    rows=read(base/'equivalence/raw.jsonl')
    check(sorted(r['trial'] for r in rows)==list(range(100)) and len({r['full_sha256'] for r in rows})==100,
          'fresh full-pair coverage')
    summary=[]
    for m in ('64','65'):
        for r in rows:
            check(r['d']==300 and r['full_set_size']==PLAN['n'],'fresh full-pair size')
            x,y=r[m]['full'],r[m]['difference']
            check(r[m]['equal'] and all(x[k]==y[k] for k in ('success','failure','alice_hash','bob_hash','residual_hash')),
                  'different full and difference recoveries')
            check(x['payload_bits']==y['payload_bits']==184*int(m),'equivalence bytes')
            if x['success']:
                check((x['alice_hash'],x['bob_hash'])==(r['alice_only_sha256'],r['bob_only_sha256']),'directed truth')
        summary.append(dict(d=300,M=m,**proportion([r[m]['full']['failure'] for r in rows])))
    export(out/'equivalence.csv',summary)


def interval(x,key,draws,y=None):
    x=np.asarray(x,dtype=float)
    check(len(x)==draws.shape[1] and np.isfinite(x).all(),'invalid bootstrap population')
    samples=x[draws].mean(axis=1)
    center=x.mean()
    if y is not None:
        y=np.asarray(y,dtype=float)
        check(len(y)==len(x) and np.all(y>0),'invalid denominator')
        center/=y.mean()
        samples/=y[draws].mean(axis=1)
    lo,hi=np.quantile(samples,[.025,.975])
    return {key:center,key+'_lo':lo,key+'_hi':hi}


def draws(n):
    return np.random.default_rng(223).integers(0,n,size=(10000,n))


def metrics(r,d):
    u=r['update_alice']+r['update_bob']
    t=r['sender']+r['transfer']+r['receiver']
    return dict(wire_bytes=r['payload_bits']/8,R=r['payload_bits']/(30*d),update_ns=u*1e9/(2*PLAN['n']),
                decode_ms=t*1000,cpu_s=u+t)


def timed(rr,d):
    sample=draws(len(rr))
    stats=proportion([r['failure'] for r in rr])
    values=[metrics(r,d) for r in rr]
    for key in values[0]:
        stats.update(interval([v[key] for v in values],key,sample))
        for success,label in [(True,'success'),(False,'failure')]:
            x=[v[key] for v,r in zip(values,rr) if r['success']==success]
            stats[label+'_'+key]=np.mean(x) if x else None
    return stats


def validate_sequence(seq,cpu,limit):
    check(1<=len(seq)<=limit,'attempt count')
    for i,r in enumerate(seq):
        check(int(r['affinity'])==cpu and all(0<=r[k]<600 for k in FIELDS),'invalid CPU timings')
        check(r['failure']==('success' if r['success'] else 'decode_failed'),'status or directed output')
        check(not r['success'] if i+1<len(seq) else r['success'] or len(seq)==limit,'bad retry policy')
        check(r['payload_bits']==8*((r['logical_bits']+7)//8)>0,'padding')
        check(all(len(r[k])==64 for k in ('alice_hash','bob_hash','residual_hash','payload_sha256')),'digest length')


def trace(seq):
    return [tuple(x[k] for k in CHECK) for x in seq]


def main_data(base,out):
    meta=load(base/'full/protocol.json')
    check(meta['protocol']==sha(HERE/'protocol.json') and meta['inputs']==sha(HERE/'inputs.json')
          and meta['script']==sha(HERE/'benchmark.py'),'timing protocol')
    inputs=load(HERE/'inputs.json')
    inputs={(v['d'],v['trial']):v['sha256'] for v in inputs.values()}
    expected={(d,t) for d in PROFILES for t in PLAN['trial_ids']}
    check(set(inputs)==expected and len(set(inputs.values()))==len(expected)==270,'timing grid')
    check({p.stem for p in (base/'full').glob('*-*.json')}=={f'{d}-{i}' for d,i in expected},'missing full input')
    groups=defaultdict(list)
    def verify_pair(pair,d,i,profile,cpus):
        rr=pair['rows']
        check((pair['d'],pair['trial'],pair['input_sha256'])==(d,i,inputs[d,i]) and
              pair['cpu'] in cpus and list(rr)==schedule(d,i),'timing identity or order')
        hashes=set()
        for name,seq in rr.items():
            mode=OLD.get(name,name)
            resource={'xyz_64':64,'sc_462':462}.get(name,profile[mode][0])
            validate_sequence(seq,pair['cpu'],2)
            for j,r in enumerate(seq):
                check(r['resource']==resource*(1<<j) and r['seed']==seed('internal',d,i),'budget or seed')
                if mode=='xyz': check(r['payload_bits']==184*r['resource'],'XYZ accounting')
                if r['success']: hashes.add((r['alice_hash'],r['bob_hash']))
        check(len(hashes)<=1,'disagreeing directed results')
        if 'repeated' in rr:
            check(trace(rr['repeated'])==trace(rr['external_iblt']),'checksum optimization changed outputs')
        return rr

    fmeta=load(base/'followup/protocol.json')
    check(all(meta['executables'][k]==fmeta['executables'][k] for k in ('xyz','iblt-compact','dataset')),
          'different follow-up executables')
    check(len(list((base/'followup').glob('full-*.json')))==len(PLAN['trial_ids']),'full retest coverage')
    for d,i in sorted(expected):
        pair=load(base/'full'/f'{d}-{i}.json')
        rr=verify_pair(pair,d,i,PROFILES[d],meta['cpus'])
        if d==followup.D:
            old=rr
            rr=verify_pair(load(base/'followup'/f'full-{i}.json'),d,i,fmeta['profile'],fmeta['cpus'])
            for name in ('xyz','external_iblt'):
                check(trace(rr[name])==trace(old[name]),'unchanged methods differ across retest')
            for name,seq in old.items(): groups[d,'initial_'+name].append(seq)
        for name,seq in rr.items(): groups[d,name].append(seq)
    main,ratios,parts=[],[],[]
    for (d,name),seqs in sorted(groups.items()):
        rr=[s[0] for s in seqs]
        stats=timed(rr,d)
        stats.update(resolved=sum(s[-1]['success'] for s in seqs),retries=sum(len(s)-1 for s in seqs))
        for key in ['wire_bytes','cpu_s','decode_ms','update_ns']:
            vals=[sum(metrics(r,d)[key] for r in seq)+((len(seq)-1) if key=='wire_bytes' else 0) for seq in seqs]
            stats.update(interval(vals,'total_'+key,draws(len(rr))))
        main.append(dict(d=d,method=name,resource=rr[0]['resource'],**stats))
        if name in ('external_iblt','iblt_sc','repeated','xyz_64','sc_462'):
            denom={'repeated':'external_iblt','sc_462':'iblt_sc'}.get(name,'xyz')
            ratio=dict(d=d,n=len(rr),numerator=name,denominator=denom)
            for k in ('update_ns','decode_ms','wire_bytes','cpu_s'):
                x=[metrics(r,d)[k] for r in rr]
                y=[metrics(s[0],d)[k] for s in groups[d,denom]]
                ratio.update(interval(x,k,draws(len(rr)),y))
            ratios.append(ratio)
        if d==100000 and name in METHODS:
            cells=rr[0]['resource']
            if name=='external_iblt': cells=((cells+cells//2+3)//4)*4
            data=(180 if name=='xyz' else 30)*cells
            checksum=0 if name=='xyz' else 32*cells
            logical=np.mean([r['logical_bits'] for r in rr])
            parts.append(dict(method=name,cells=cells,data_bits=data,checksum_bits=checksum,
                          count_bits=logical-data-checksum,padding_bits=stats['wire_bytes']*8-logical))
    export(out/'sensitivity.csv',[r for r in main if r['method'] not in METHODS])
    main=[r for r in main if r['method'] in METHODS]
    export(out/'main.csv',main)
    export(out/'ratios.csv',ratios)
    export(out/'components.csv',parts)
    return main,ratios,parts


def secondary(base,out):
    # These separate validation cohorts preserve first-attempt times even on failure.
    prev=PREV if base.resolve()==FINAL.resolve() else base/'supplement'
    binary=load(base/'full/protocol.json')['executables']['xyz']
    for folder in ['ablation','control','reliability']:
        check(load(prev/folder/'protocol.json')['binary']==binary,'supplementary binary mismatch')
    check(load(prev/'control/protocol.json')['reference']==sha(prev/'ablation/validation.jsonl'),'unmatched control')
    params,ablation=[],[]
    chosen=choose()
    check(chosen==load(prev/'ablation/protocol.json')['configs'],'invalid ablation selection')
    for (k,ell,m),rr in sorted(group(read(prev/'reliability/raw.jsonl'),'k','ell','M').items()):
        check(sorted(r['trial'] for r in rr)==list(range(100)),'parameter coverage')
        check(all(r['payload_bits']==8*((m*(30*ell+(2*ell).bit_length())+7)//8) for r in rr),'parameter size')
        params.append(dict(variant='revised',k=k,ell=ell,M=m,**timed(rr,100000)))
    for (d,mode,m),rr in sorted(group(read(prev/'ablation/validation.jsonl'),'d','mode','M').items()):
        check(sorted(r['trial'] for r in rr)==list(range(100)),'ablation coverage')
        check(all(r['payload_bits']==184*m for r in rr),'ablation size')
        ablation.append(dict(d=d,mode=mode,M=m,**timed(rr,d)))
    check(len(params)==12 and len(ablation)==6,'missing configurations')
    control=[]
    matching={(r['d'],r['trial']):r for r in read(prev/'ablation/validation.jsonl') if r['mode']=='circular'}
    for (d,m,z),rr in sorted(group(read(prev/'control/raw.jsonl'),'d','M','z').items()):
        check(sorted(r['trial'] for r in rr)==list(range(100)),'control coverage')
        check(any(g['mode']=='circular' and (g['d'],g['M'],g['z'])==(d,m,z) for g in chosen),'control budget')
        on=[matching[d,r['trial']] for r in rr]
        check(all(x['seed']==y['seed'] and x['payload_bits']==y['payload_bits']==184*m
                  for x,y in zip(on,rr)),'control pairing')
        for label,rows in [('circular',on),('a_zero',rr)]:
            control.append(dict(d=d,M=m,z=z,variant=label,**proportion([r['failure'] for r in rows])))
    check(len(control)==4,'missing control')
    export(out/'control.csv',control)
    export(out/'parameters.csv',params)
    export(out/'ablation.csv',ablation)
    return params,ablation


def routing(base,out):
    meta=load(base/'routes/protocol.json')
    # The original timing series predates the explicit decoder work limits.
    # Recognize that one immutable protocol by digest, not by mutable filenames.
    archived = sha(base/'routes/protocol.json') == 'faf426838bae55f17b2937d23811abe6acf539f64d148e9dfcd88669dcc64d32'
    if not archived:
        check(meta['driver']==sha(HERE/'windows.py') and meta['helper']==sha(REV/'routeviews.py'),
              'route driver')
    check(meta['protocol']==sha(HERE/'protocol.json') and meta['repetitions']==REPETITIONS and
          meta['limit']==LIMIT and meta['manifest']==sha(REV/'snapshots.json'),'route protocol')
    check(all(load(base/'full/protocol.json')['executables'][k]==v for k,v in meta['executables'].items()),
          'different binaries across synthetic and snapshot tasks')
    snapshots={r['file']:r for r in load(REV/'snapshots.json')['files']}
    check({p.name for p in (base/'routes').glob('*.jsonl')}=={f'{h}-{old}.jsonl' for h,old,new in pairs()},
          'window coverage')
    windows,summary=[],[]
    for h,old,new in pairs():
        records=read(base/'routes'/f'{h}-{old}.jsonl')
        grouped=group(records,'policy','method')
        check(set(grouped)=={(p,m) for p in REPETITIONS for m in METHODS},'route policies')
        hashes=set()
        counts=set()
        for (policy,m),rr in sorted(grouped.items()):
            check(sorted(r['repetition'] for r in rr)==list(range(REPETITIONS[policy])),'route repetitions')
            for r in rr:
                check((r['hours'],r['old'],r['new'],r['seed'])==(h,old,new,seed('route',old,new)),'window identity')
                check(r['d']==r['added']+r['removed'] and r['added']-r['removed']==r['n_new']-r['n_old'],
                      'directed counts')
                check((r['n_old'],r['n_new'])==(snapshots[old]['count'],snapshots[new]['count']),'snapshot sizes')
                check(r['tail_bytes']==4+5*snapshots[new]['long_count'],'long-prefix accounting')
                counts.add((r['d'],r['short_d'],r['added'],r['removed'],r['tail_sha256']))
                seq=r['attempts']
                validate_sequence(seq,r['cpu'],LIMIT)
                check(r['cpu'] in meta['cpus'] and r['bound']==estimate(policy,r['d']),'size assumption')
                check(all(x['config']==config(PROFILES,r['bound'],m,i) for i,x in enumerate(seq)),'budget')
                if m=='xyz' and not archived:
                    for x in seq:
                        w=x['work']
                        cells=x['config']['resource']
                        limit=r['d'] if policy=='known' else cells*6
                        check(w['item_limit']==limit and w['step_limit']==cells+x['config']['k']*limit
                              and 0<=w['items']<=limit and 0<=w['steps']<=w['step_limit']
                              and w['stop'] in ('none','steps','items')
                              and (not x['success'] or (w['stop']=='none' and w['items']==r['short_d'])),
                              'invalid work accounting')
                check(r['success']==seq[-1]['success'] and r['first_success']==seq[0]['success'],'retry result')
                if r['success']: hashes.add((seq[-1]['alice_hash'],seq[-1]['bob_hash']))
                check(r['wire_bytes']==r['tail_bytes']+len(seq)-1+sum(x['payload_bits']//8 for x in seq),'route bytes')
                for field,keys,extra in [('build_s',FIELDS[:2],'partition_s'),('decode_s',FIELDS[2:],'tail_decode_s')]:
                    check(abs(r[field]-r[extra]-sum(sum(x[k] for k in keys) for x in seq))<1e-10,'route CPU')
            check(len({trace_key(r) for r in rr})==1,'route repetitions differ')
            windows.append(dict(policy=policy,hours=h,old=old,new=new,method=m,d=r['d'],bound=r['bound'],
                added=r['added'],removed=r['removed'],tail_bytes=r['tail_bytes'],wire_bytes=r['wire_bytes'],
                first_success=r['first_success'],success=r['success'],attempts=len(seq),
                build_ms=1000*np.mean([v['build_s'] for v in rr]),decode_ms=1000*np.mean([v['decode_s'] for v in rr])))
        check(len(counts)==1 and len(hashes)<=1,'disagreement on prefix differences')
    for (policy,h,m),rr in sorted(group(windows,'policy','hours','method').items()):
        row=dict(policy=policy,hours=h,method=m,n=len(rr),first_success=sum(r['first_success'] for r in rr),
                 resolved=sum(r['success'] for r in rr))
        for k in ('attempts','d','tail_bytes','wire_bytes','build_ms','decode_ms'):
            v=[r[k] for r in rr]
            row.update({k:np.mean(v),k+'_min':min(v),k+'_max':max(v)})
        summary.append(row)
    export(out/'windows.csv',windows)
    export(out/'routeviews.csv',summary)
    return summary


def trace_key(r):
    return (r['wire_bytes'],tuple(trace(r['attempts'])))


def sharp101(base):
    folder=base/'sharp101'
    v=load(folder/'validation.json')
    check(v['formal_results'] and not v['validation_failures'] and v['threshold_groups']==2,'threshold regression')
    groups=load(folder/'summary.json')
    check(sorted((g['M'],g['trials']) for g in groups)==[(1631,100),(1664,1)],'threshold split')
    with (folder/'raw.csv').open() as f:
        rows=list(csv.DictReader(f))
    check(len(rows)==101,'threshold observations')
    for j,r in zip(read(ROOT/'scripts/jobs/optimized-sharp.jsonl')[:101],rows):
        check(int(r['job'])==j['id'] and int(r['M'])==int(j['args'][5]) and
              all(r[k]==str(j['expected'][k]) for k in CHECK),'threshold replay mismatch')


def paired_capacity(base,out):
    folder=base/'capacity'
    meta=load(folder/'protocol.json')
    check(meta['inputs']==sha(HERE/'inputs.json') and meta['driver']==sha(HERE/'capacity.py') and
          meta['configs']==list(map(list,capacity.configs())) and meta['jobs']==sha(capacity.JOBS),'capacity protocol')
    check(meta['executables']['revised']==load(base/'full/protocol.json')['executables']['xyz'],'capacity binary')
    inputs={i['trial']:i['sha256'] for i in load(HERE/'inputs.json').values() if i['d']==100000}
    data=defaultdict(list)
    for i,digest in sorted(inputs.items()):
        rows=read(folder/f'{i}.jsonl')
        check(len(rows)==8 and len({r['affinity'] for r in rows})==1,'missing or unpaired capacity run')
        for cfg in meta['configs']:
            rr=[r for r in rows if r['cfg']==cfg]
            check(sorted(r['variant'] for r in rr)==['original','revised'] and trace(rr[:1])==trace(rr[1:]),
                  'capacity equivalence failure')
            for r in rr:
                check(r['input_sha256']==digest and r['trial']==i and r['seed']==seed('capacity',i),'capacity input')
                check(int(r['affinity']) in meta['cpus'],'capacity affinity')
                validate_sequence([r],int(r['affinity']),1)
                data[int(cfg[0]),int(cfg[1]),r['variant']].append(r)
    summary=[]
    for (k,ell,v),rr in sorted(data.items()):
        info=timed(rr,100000)
        for key in ('update_ns','decode_ms'):
            before=[metrics(r,100000)[key] for r in data[k,ell,'original']]
            after=[metrics(r,100000)[key] for r in data[k,ell,'revised']]
            info.update(interval(before,'old_over_new_'+key,draws(len(rr)),after))
        summary.append(dict(k=k,ell=ell,variant=v,**info))
    export(out/'capacity.csv',summary)
    return summary


def summarize(base=FINAL,out=FINAL):
    out.mkdir(parents=True,exist_ok=True)
    sharp101(base)
    equivalence(base,out)
    cohorts=recovery(base,out)
    main,ratios,parts=main_data(base,out)
    params,ablation=secondary(base,out)
    routes=routing(base,out)
    capacities=paired_capacity(base,out)
    summary=dict(main_points=len(main),main_first_attempts=sum(r['trials'] for r in main),
                 main_retries=sum(r['retries'] for r in main),main_resolved=sum(r['resolved'] for r in main),
                 recovery_decodes=sum(r['trials'] for r in cohorts),wrong_outputs=sum(r['wrong'] for r in cohorts),
                 snapshot_method_policy_cases=sum(r['n'] for r in routes),snapshot_resolved=sum(r['resolved'] for r in routes))
    (out/'validation.json').write_text(json.dumps(summary,indent=2)+'\n')
    return main,ratios,parts,params,ablation,routes,cohorts,capacities


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,default=FINAL)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    summarize(args.base,args.out or args.base)
    print((args.out or args.base)/'validation.json')
