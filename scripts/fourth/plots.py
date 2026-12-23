"""Figures for the locked new input pairs. Only the communication plot includes prior methods."""
import argparse,os
os.environ['SOURCE_DATE_EPOCH']='1797897600'
from summary import rows,FINAL,METHODS,Path,ROOT,read
import charts
import figures as fig
import numpy as np
from matplotlib.ticker import ScalarFormatter

def numeric(r):
    def val(x):
        try:return float(x)
        except ValueError:return x
    return {k:val(v) for k,v in r.items()}

def draw(src,base):
    out=src/'figures'
    out.mkdir(exist_ok=True)
    def table(name):return list(map(numeric,rows(src/(name+'.csv'))))
    data=[r for r in table('timing') if r['batch']=='fresh']
    for r in data:
        for s in ('','_lo','_hi'):r['R'+s]=8*r['wire'+s]/(30*r['d'])
        r['wire_bytes'],r['total_wire_bytes']=r['wire'],r['total_bytes']
    bars=[]
    for m,label in zip(METHODS,['XYZ','IBLT','IBLT+SC']):
        rr=[a[m][0] for a in (read(base/f'fresh/100000-{i}.json')['runs'] for i in range(30))]
        cells=rr[0]['cells']
        payload=np.mean([x['payload_bits'] for x in rr])
        logical=np.mean([x['logical_bits'] for x in rr])
        keys,checksum=(180*cells,0) if m=='xyz' else (30*cells,32*cells)
        bars.append([label,keys,checksum,logical-keys-checksum,payload-logical])
    fig.comparison([],out,charts.fixed_curves(data),bars)
    fig.routeviews([r for r in table('routeviews') if r['policy']=='known'],out)
    validation=table('validation')
    for r in validation:r['scenario']='balanced' if r['d']!=1000000 else 'followup'
    charts.success(data,validation,out)
    plot,axes=fig.panel(3,2.79)
    plot.subplots_adjust(wspace=.37)
    handles=[]
    for ax,(metric,title,fac) in zip(axes,[('update_ns','Update (ns/key)',1),
                                                ('decode_ms','Decode (ms)',1),('total_ms','CPU with retries (s)',.001)]):
        for i,(m,label) in enumerate(zip(METHODS,['XYZ-Sketch','IBLT','IBLT+SC'])):
            rr=sorted([r for r in data if r['method']==m],key=lambda r:r['d'])
            h=fig.series(ax,[r['d'] for r in rr],[fac*r[metric] for r in rr],i,label,
                         [[fac*r[metric+s] for r in rr] for s in ('_lo','_hi')])
            if metric=='update_ns':handles.append(h)
        ax.set(xscale='log',yscale='log',xlabel='Difference size $d$',title=title)
        ax.set_xticks([1e2,1e3,1e4,1e5,1e6])
        if metric!='decode_ms':
            ax.set_yticks([25,40,60,100,150] if metric=='update_ns' else [.5,1,2,4])
            ax.yaxis.set_major_formatter(ScalarFormatter())
            ax.yaxis.set_minor_formatter(fig.plt.NullFormatter())
    fig.key(plot,handles,3)
    fig.finish(plot,out,'time')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('summary',type=Path)
    p.add_argument('--base',type=Path,default=ROOT/'results/fourth')
    args=p.parse_args()
    draw(args.summary,args.base)
