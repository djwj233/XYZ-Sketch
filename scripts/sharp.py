"""Configuration identity and independent validation for optimized-sharp."""
from collections import Counter, defaultdict
from math import sqrt
from common import ROOT,load
import json

FIELDS=('d','k','ell','mode','M','a','z')


def wilson(x,n):
    if n<=0 or not 0<=x<=n: raise ValueError('invalid number of trials')
    p=x/n
    z=1.959963984540054
    margin=z*sqrt((p*(1-p)+z*z/(4*n))/n)
    lo,hi=((p+z*z/(2*n)+s*margin)/(1+z*z/n) for s in (-1,1))
    return 0. if x==0 else lo,1. if x==n else hi


def fields(r):
    return tuple(r[k] for k in FIELDS)


def config(j):
    a=j['args']
    if len(a)!=9 or a[:2]!=['--run','{dataset}']:
        raise ValueError('unrecognized threshold command')
    return dict(d=j['d'],k=int(a[2]),ell=int(a[3]),mode=a[4],M=int(a[5]),a=float(a[6]),z=int(a[7]))


def identity(c):
    return '|'.join(map(str,fields(c)))


def summarize(rows):
    c={k:rows[0][k] for k in FIELDS}
    bits=8*((c['M']*(30*c['ell']+(2*c['ell']).bit_length())+7)//8)
    counts=Counter(r.get('failure',r.get('status')) for r in rows)
    n=len(rows)
    successes=counts['success']
    lo,hi=wilson(successes,n)
    return dict(**c,trials=n,successes=successes,total_payload_bits=bits,
                R_w30=bits/(30*c['d']),success_rate=successes/n,ci_low=lo,ci_high=hi,
                failure_counts={k:counts[k] for k in ('success','decode_failed','wrong_output')},
                execution_failures=n-sum(counts[k] for k in ('success','decode_failed','wrong_output')))


def validate(jobs,raw,groups,complete=False):
    expected=defaultdict(dict)
    actual=defaultdict(list)
    for j in jobs:
        key=fields(config(j))
        if j['trial'] in expected[key]: raise ValueError('duplicate trial in threshold plan')
        expected[key][j['trial']]=j['id']
    if complete and (len(expected)!=117 or any(set(v)!=set(range(100)) for v in expected.values())):
        raise ValueError('incomplete full threshold plan')
    for r in raw:
        key=fields(r)
        if r['config_id']!=identity(r) or expected.get(key,{}).get(r['trial'])!=r['job']:
            raise ValueError('unexpected trial or configuration')
        actual[key].append(r)
    if set(actual)!=set(expected) or Counter(fields(g) for g in groups)!=Counter(expected.keys()):
        raise ValueError('missing, duplicated or merged threshold groups')
    for g in groups:
        key=fields(g)
        rows=actual[key]
        if sorted(r['trial'] for r in rows)!=sorted(expected[key]):
            raise ValueError('missing or repeated observations')
        summary=summarize(rows)
        if (summary['execution_failures'] or g['config_id']!=identity(g)
            or g['observations']!=len(rows) or any(g[k]!=v for k,v in summary.items())):
            raise ValueError('threshold summary mismatch or incomplete execution')
        for r in rows:
            if (r.get('payload_bits')!=summary['total_payload_bits'] or
                r.get('success')!=(r.get('failure')=='success') or r.get('algorithm')!='xyz-gf230'):
                raise ValueError('invalid threshold result')


def verify_archive():
    raw=load(ROOT/'results/sharp/raw.json')
    plan=list(map(json.loads,(ROOT/'scripts/jobs/optimized-sharp.jsonl').read_text().splitlines()))
    ref=load(ROOT/'results/sharp/summary.json')
    if len(raw)!=len(plan): raise ValueError('archive length mismatch')
    rows=[]
    for r,j in zip(raw,plan):
        if fields(r['config'])!=fields(config(j)) or r['trial']!=j['trial'] or r['result']!=j['expected']:
            raise ValueError('threshold record disagrees with job file')
        rows.append(dict(**config(j),config_id=identity(config(j)),trial=r['trial'],job=j['id'],**r['result']))
    bykey=defaultdict(list)
    for row in rows: bykey[fields(row)].append(row)
    groups=[]
    for g in ref:
        s=summarize(bykey[fields(g)])
        for k,v in s.items():
            if k=='execution_failures': continue
            if isinstance(v,float) and abs(g[k]-v)<1e-10: continue
            if g[k]!=v: raise ValueError('bad archived threshold field '+k)
        groups.append(dict(**s,observations=s['trials'],config_id=identity(g)))
    validate(plan,rows,groups,complete=True)
    return len(groups)


def plot(run_dir,out):
    from pathlib import Path
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    base=Path(run_dir)
    v=load(base/'validation.json')
    if v['smoke'] or v['validation_failures'] or not v.get('threshold_groups'):
        raise ValueError('expected a validated optimized-sharp run')
    data=load(base/'summary.json')
    if len(data)!=v['threshold_groups'] or len(set(map(fields,data)))!=len(data):
        raise ValueError('invalid group count')
    fig,ax=plt.subplots(figsize=(6,3.4),layout='constrained')
    for mode in sorted({r['mode'] for r in data}):
        rr=sorted((r for r in data if r['mode']==mode),key=lambda x:x['M'])
        x=[r['R_w30'] for r in rr]
        line,=ax.plot(x,[r['success_rate'] for r in rr],'.-',label=mode)
        ax.fill_between(x,[r['ci_low'] for r in rr],[r['ci_high'] for r in rr],color=line.get_color(),alpha=.15)
    ax.axhline(.9,ls=':',c='black',lw=.8)
    ax.set(xlabel='Communication ratio',ylabel='Recovery probability',ylim=(-.03,1.03))
    ax.legend()
    for ext in ('pdf','png'): fig.savefig(out/('threshold.'+ext),dpi=200)
    plt.close(fig)
