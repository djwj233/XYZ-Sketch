"""Validate the guarded replays, timing conditions and paired order checks."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/final'))
from aggregate import (FINAL, PREV, HERE, PROFILES, PLAN, METHODS, CHECK, metrics,
                       trace, draws, interval, check, read, load, sha, export, validate_sequence)
from ablation import balanced_order, choose
from snapshots import pairs
from windows import REPETITIONS

BASE=ROOT/'results/second'
IDS=PLAN['trial_ids']


def validate_work(r, cells, k, limit, actual):
    w=r['work']
    check(w['item_limit']==limit and w['step_limit']==cells+k*limit, 'wrong decoder limits')
    check(0<=w['items']<=limit and 0<=w['steps']<=w['step_limit'],'work outside bounds')
    check(w['stop'] in ('none','steps','items'),'work stop reason')
    if r['success']:
        check(w['items']==actual and w['stop']=='none','bad successful peel count')
    if w['stop']=='steps':
        check(w['steps']==w['step_limit'],'premature queue cutoff')


def verify_replay(base,out):
    src=base/'replay'
    protocol=load(src/'protocol.json')
    check(protocol['script']==sha(Path(__file__).with_name('replay.py')) and
          protocol['helper']==sha(HERE.parent/'revision/routeviews.py') and
          protocol['inputs']==sha(HERE/'inputs.json'),'replay protocol')
    attempts=defaultdict(list)
    excess=[]
    controls=read(base/'control.jsonl')
    strict={(r['old'],r['hours']):r for r in controls}
    check(len(strict)==len(controls),'duplicate guess-limit controls')
    expected=set()
    for d in sorted(PROFILES):
        for i in IDS:
            f=src/f'{d}-{i}.jsonl'
            expected.add(f)
            r,=read(f)
            old=load(FINAL/(f'followup/full-{i}.json' if d==1000000 else f'full/{d}-{i}.json'))
            seq=r['attempts']
            check((r['kind'],r['d'],r['trial'],r['input_sha256'])==
                  ('synthetic',d,i,old['input_sha256']),'wrong synthetic pair')
            check(trace(seq)==trace(old['rows']['xyz']),'changed synthetic trace')
            validate_sequence(seq,int(seq[0]['affinity']),2)
            for row,ref in zip(seq,old['rows']['xyz']):
                validate_work(row,ref['resource'],PROFILES[d]['xyz'][1],d,d)
            attempts['synthetic'].append(seq)
    for h,old,new in pairs():
        f=src/f'{h}-{old}.jsonl'
        expected.add(f)
        ref={(a['policy'],a['repetition']):a for a in read(FINAL/'routes'/f.name) if a['method']=='xyz'}
        seen=set()
        for r in read(f):
            key=r['policy'],r['repetition']
            check(key not in seen,'duplicate snapshot')
            seen.add(key)
            before=ref[key]
            check(all(r[k]==before[k] for k in ('hours','old','new','d','short_d','bound','seed',
                  'method','wire_bytes','tail_sha256','tail_bytes','success','first_success')),'snapshot mismatch')
            seq=r['attempts']
            check(trace(seq)==trace(before['attempts']),'snapshot trace mismatch')
            validate_sequence(seq,int(seq[0]['affinity']),7)
            for x,y in zip(seq,before['attempts']):
                c=x['config']
                check(c==y['config'],'table sizing changed')
                limit=r['d'] if r['policy']=='known' else 6*c['resource']
                validate_work(x,c['resource'],c['k'],limit,r['short_d'])
            attempts[key[0]].append(seq)
            guess=r['bound'] << (len(seq)-1)
            if key==('fixed500',0) and r['short_d']>guess:
                test=strict.pop((old,h))
                check(test['executable']==protocol['executable'] and test['work']['stop']=='items'
                      and test['failure']=='decode_failed' and not test['success']
                      and all(seq[-1][k]==test[k] for k in ('payload_sha256','residual_hash','payload_bits')),
                      'guess-limit control mismatch')
                c=seq[-1]['config']
                validate_work(test,c['resource'],c['k'],guess,r['short_d'])
                excess.append(dict(stop=test['work']['stop'],start=old,hours=h,attempts=len(seq),d=r['d'],short_d=r['short_d'],
                                   doubled_guess=guess,limit=seq[-1]['work']['item_limit'],bytes=r['wire_bytes']))
        check(seen==set(ref) and len(seen)==sum(REPETITIONS.values()),'snapshot coverage')
    check(not strict and len(excess)==5,'missing or unexpected control')
    check(set(src.glob('*.jsonl'))==expected,'replay coverage')
    totals=[]
    for name,seqs in sorted(attempts.items()):
        stops=Counter(a['work']['stop'] for seq in seqs for a in seq)
        totals.append(dict(cohort=name,runs=len(seqs),attempts=sum(stops.values()),
                           resolved=sum(seq[-1]['success'] for seq in seqs),
                           item_stops=stops['items'],step_stops=stops['steps']))
    export(out/'work.csv',totals)
    export(out/'windows-over-guess.csv',excess)


def timing(base,out):
    records={}
    original={}
    meta=load(base/'timing/protocol.json')
    check(meta['trials']==IDS and meta['d']==100000 and meta['script']==sha(Path(__file__).with_name('load_check.py'))
          and meta['executables']['xyz']==load(base/'replay/protocol.json')['executable'],'timing protocol')
    for i in IDS:
        old=load(FINAL/f'full/100000-{i}.json')
        original[i]=old
        for m in METHODS:
            z=metrics(old['rows'][m][0],100000)
            records['archive',i,m]=(z['update_ns'],z['decode_ms']/100)
        for group in ('serial','parallel'):
            x=load(base/f'timing/{group}-{i}.json')
            cpus=meta['cpus'][group]
            check(x['trial']==i and x['input_sha256']==old['input_sha256'] and x['cpu']==cpus[IDS.index(i)%len(cpus)]
                  and list(x['rows'])==[m for m in old['rows'] if m in METHODS],'load cohort')
            for m,r in x['rows'].items():
                check(int(r['affinity'])==x['cpu'] and all(r[k]==old['rows'][m][0][k]
                      for k in (*CHECK,'resource','seed')),'timing trace mismatch')
                z=metrics(r,100000)
                records['bounded_'+group,i,m]=(z['update_ns'],z['decode_ms']/100)
    # The auditors retained per-input timings and trace equality flags for
    # these batches. They are separate from the new per-attempt trace logs.
    for group,path in [('audit_serial','all30.csv'),('audit_parallel','parallel.csv')]:
        with (base/path).open() as f:
            for r in csv.DictReader(f):
                i,m=int(r['trial']),r['method']
                before=original[i]
                check((group,i,m) not in records and r['match']=='True' and
                      r['success']==str(before['rows'][m][0]['success']) and int(r['old_cpu'])==before['cpu']
                      and int(r['order'])==[a for a in before['rows'] if a in METHODS].index(m)
                      and int(r['cpu'])==(10 if group=='audit_serial' else IDS.index(i)%12),
                      'audit timing identity or order')
                check(np.allclose([float(r['old_ns']),float(r['old_us'])],records['archive',i,m],
                                  rtol=1e-12,atol=0),'audit links to another experiment')
                records[group,i,m]=(float(r['ns']),float(r['us']))
    check(len(records)==450,'incomplete timing grid')
    rows=[]
    for group in ('archive','audit_serial','audit_parallel','bounded_serial','bounded_parallel'):
        for idx,metric in enumerate(('update_ns','decode_us_per_difference')):
            vals={m:np.array([records[group,i,m][idx] for i in IDS]) for m in METHODS}
            check(all(np.isfinite(a).all() and (a>0).all() for a in vals.values()),'timing range')
            rows.append(dict(batch=group,metric=metric,n=len(IDS),**{m:a.mean() for m,a in vals.items()},
                             **interval(vals['external_iblt'],'iblt_over_xyz',draws(len(IDS)),vals['xyz'])))
    export(out/'load.csv',rows)


def order_checks(base,out):
    groups=defaultdict(dict)
    paired=[]
    summary=[]
    for kind,folder,src,old in [
        ('placement','ablation','validation.jsonl',PREV/'ablation/validation.jsonl'),
        ('parameters','parameters','raw.jsonl',PREV/'reliability/raw.jsonl')]:
        protocol=load(base/folder/'protocol.json')
        check(protocol['binary']==load(base/'replay/protocol.json')['executable'] and
              protocol['inputs']==sha(HERE.parent/'revision/ablation-inputs.json'),'order protocol')
        configs=load(old.parent/'protocol.json')['configs']
        check(protocol['configs']==configs,'changed calibration')
        ref=read(old)
        def tag(r):
            return r['mode'] if kind=='placement' else (r['k'],r['ell'])
        def key(r):
            return r.get('d',100000),r['trial'],tag(r)
        prev={key(r):r for r in ref}
        seen=set()
        orders=defaultdict(list)
        for r in read(base/folder/src):
            ident=key(r)
            d,i,name=ident
            check(ident not in seen and all(r[k]==prev[ident][k] for k in (*CHECK,'seed','M')),'ordered trace mismatch')
            seen.add(ident)
            orders[d,i].append(name)
            for variant,x in [('fixed',prev[ident]),('rotated',r)]:
                groups[variant,d,name][i]=metrics(x,d)
        check(seen==set(prev) and len(seen)==(600 if kind=='placement' else 1200),'order coverage')
        for (d,i),order in orders.items():
            if kind=='placement':
                ordered=balanced_order([v['mode'] for v in configs if v['d']==d],i,223000+d)
            else:
                ordered=balanced_order([(int(v[0]),int(v[1])) for v in configs],i,223)
            check(order==ordered,'execution order mismatch')
    for (variant,d,name),rows in groups.items():
        check(sorted(rows)==list(range(100)),'trial identity')
        label=name if isinstance(name,str) else f'k{name[0]}-ell{name[1]}'
        summary.append(dict(order=variant,d=d,config=label,trials=len(rows),
                            **{k:np.mean([rows[i][k] for i in range(100)]) for k in ('update_ns','decode_ms')}))
    for d,left,right in [(10000,'circular','naive'),(100000,'circular','naive'),
                         (100000,(2,10),(2,6)),(100000,(3,6),(2,6)),(100000,(2,6),(2,4))]:
        for variant in ('fixed','rotated'):
            for key in ('update_ns','decode_ms'):
                # Reproduce the audit's manifest order (0, 1, 10, ...), joining
                # by trial identity before applying the common bootstrap draws.
                ids=sorted(range(100),key=str)
                delta=[groups[variant,d,left][i][key]-groups[variant,d,right][i][key] for i in ids]
                paired.append(dict(order=variant,d=d,left=left,right=right,metric=key,
                                   **interval(delta,'difference',draws(100))))
    export(out/'order-means.csv',sorted(summary,key=lambda r:(r['order'],r['d'],r['config'])))
    export(out/'paired.csv',paired)


def summarize(base,out):
    out.mkdir(exist_ok=True,parents=True)
    verify_replay(base,out)
    timing(base,out)
    order_checks(base,out)
    print('Verified decoder limits, five timing batches and 1,800 counterbalanced trials.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,default=BASE)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    summarize(args.base,args.out)
