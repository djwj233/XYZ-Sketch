"""Paper figures from checked full-input and recovery records."""
import argparse
import json
from pathlib import Path
from aggregate import FINAL, METHODS, LABELS, summarize, followup
import figures as fig
import numpy as np
from matplotlib.ticker import PercentFormatter


def fixed_curves(main):
    values={}
    for method,label in LABELS.items():
        rows=sorted([r for r in main if r['method']==method],key=lambda x:x['d'])
        series={}
        for name,key in [('communication','R'),('update','update_ns'),('decode','decode_ms')]:
            series[name]=[]
            for row in rows:
                scale=1000/row['d'] if name=='decode' else 1
                bounds=[row[key+s]*scale for s in ('_lo','_hi')]
                series[name].append([row['d'],row[key]*scale,bounds])
        values[label]=series
    return values


def success(main,cohorts,out):
    plot,axes=fig.panel(2,2.72)
    plot.subplots_adjust(left=.085,right=.985,top=.83,wspace=.31,bottom=.21)
    handles=[]
    for i,(method,name) in enumerate(LABELS.items()):
        selected=[r for r in cohorts if r['method']==method
                  and r['scenario']==('followup' if r['d']==followup.D else 'balanced')]
        rr=sorted(selected,key=lambda r:r['d'])
        x=np.arange(len(rr))+.15*(i-1)
        h=fig.series(axes[0],x,[r['rate'] for r in rr],i,'XYZ-Sketch' if i==0 else name,
                     [[r['wilson_'+s] for r in rr] for s in ('lo','hi')])
        handles.append(h)
        rows=sorted([r for r in main if r['method']==method],key=lambda r:r['d'])
        y=[r['total_wire_bytes']/r['wire_bytes']-1 for r in rows]
        axes[1].bar(x+.1*(i-1),y,width=.24,color=fig.COLORS[i])
    axes[0].axhline(.9,color=fig.INK,lw=.9,ls=':')
    axes[0].set(ylim=(.875,1.007),yticks=[.88,.90,.92,.94,.96,.98,1],title='First-attempt recovery')
    axes[1].set(title='Extra bytes from retries',ylim=(0,None))
    for ax in axes:
        ax.yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        ax.set(xticks=range(9),xticklabels=['100','300','1k','3k','10k','30k','100k','300k','1M'],
               xlabel='Difference size $d$')
        ax.tick_params(axis='x',labelsize=7)
    fig.key(plot,handles,3)
    fig.finish(plot,out,'recovery')


def draw(base,out):
    main,ratios,parts,params,ablation,routes,cohorts,capacities=summarize(base,out)
    images=out/'figures'
    images.mkdir(exist_ok=True)
    fig.parameters(params,images)
    fig.placement(images)
    values=fixed_curves(main)
    (out/'fixed-curves.json').write_text(json.dumps(values,indent=2)+'\n')
    bars=[]
    for m in METHODS:
        r,=[r for r in parts if r['method']==m]
        bars.append([LABELS[m]]+[r[k+'_bits'] for k in ('data','checksum','count','padding')])
    fig.comparison([],images,values,bars)
    fig.routeviews([r for r in routes if r['policy']=='known'],images)
    success(main,cohorts,images)
    print((out/'validation.json').read_text())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,default=FINAL)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    draw(args.base,args.out or args.base)
