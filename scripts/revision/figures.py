"""Draw the revised experimental figures from validated job records."""
import argparse
import json
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
from matplotlib.ticker import ScalarFormatter
import numpy as np
from summarize import ROOT, summarize, load, check

INK='#19314a'
TEAL='#008375'
ORANGE='#c95622'
BLUE='#3366ab'
COLORS=[TEAL,ORANGE,BLUE,'#8755a3','#677384','#a68019']
SHAPES=['o','s','^','D','P','v']
plt.rcParams.update({'font.size':9,'axes.labelcolor':INK,'text.color':INK,'xtick.color':INK,
        'ytick.color':INK,'axes.edgecolor':'#9eacb7','axes.spines.top':False,'axes.spines.right':False,
        'axes.axisbelow':True,'axes.titleweight':'bold','axes.titlesize':10,
        'grid.color':'#dfe6ea','grid.linewidth':.55,'legend.frameon':False,
        'xtick.major.size':2.5,'ytick.major.size':2.5,'lines.linewidth':1.65,
        'lines.markersize':4.5,'pdf.fonttype':42,'savefig.pad_inches':.04})


def finish(fig,out,name):
    for suffix in ['pdf','png']:
        fig.savefig(out/(name+'.'+suffix),dpi=210,bbox_inches='tight')
    plt.close(fig)


def panel(n,height=2.65):
    fig,axes=plt.subplots(1,n,figsize=(7.45,height),squeeze=False)
    fig.subplots_adjust(left=.07,right=.99,top=.82,bottom=.19,wspace=.32 if n==3 else .26)
    for ax in axes.flat:
        ax.grid(axis='y')
    return fig,axes[0]


def key(fig,handles,n):
    fig.legend(handles=handles,loc='upper center',ncol=n,bbox_to_anchor=(.5,1.05),
               columnspacing=1.45,handlelength=1.65,fontsize=8.5,handletextpad=.45)


def series(ax,x,y,i,name,limits=None):
    style=dict(color=COLORS[i],marker=SHAPES[i],label=name)
    line,=ax.plot(x,y,**style)
    if limits is not None:
        err=np.maximum(0,np.array([np.array(y)-np.array(limits[0]),np.array(limits[1])-np.array(y)]))
        ax.errorbar(x,y,yerr=err,color=COLORS[i],fmt='none',capsize=2,linewidth=.85)
    return line


def parameters(p,out):
    fig,axes=panel(3)
    handles=[]
    for ax,(metric,label) in zip(axes,[('R','Communication ratio'),('update_ns','Update (ns/element)'),
                                        ('decode_ms','Full decode (ms)')]):
        for i,k in enumerate((2,3)):
            rows=sorted([r for r in p if r['variant']=='revised' and r['k']==k],key=lambda r:r['ell'])
            x=[r['ell'] for r in rows]
            ci=None if metric=='R' else [[r[metric+s] for r in rows] for s in ('_lo','_hi')]
            h=series(ax,x,[r[metric] for r in rows],i,f'$k={k}$',ci)
            if metric=='R':
                handles.append(h)
            for r in rows:
                if r['successes']<90:
                    ax.plot(r['ell'],r[metric],marker=SHAPES[i],mfc='white',mec=COLORS[i],
                            markersize=4.6,mew=1.2,zorder=4)
        ax.set(xticks=x,xlabel=r'Cell capacity $\ell$',title=label)
        ax.margins(x=.08,y=.14)
    handles.append(Line2D([],[],ls='',marker='s',mfc='white',mec=INK,label='Below 90/100 recoveries'))
    key(fig,handles,3)
    finish(fig,out,'parameters')


def placement(out):
    fig,axes=panel(2,2.85)
    fig.subplots_adjust(top=.85,wspace=.35,left=.065,right=.97)
    ax=axes[0]
    handles=[]
    sharp=load(ROOT/'results/sharp/summary.json')
    for i,(mode,label) in enumerate([('circular','Circular SC'),('iid','Independent'),('naive','Standard SC')]):
        rows=sorted([r for r in sharp if r['mode']==mode],key=lambda r:r['R_w30'])
        x=[r['R_w30'] for r in rows]
        line,=ax.plot(x,[r['success_rate'] for r in rows],color=COLORS[i],label=label,ls=['-','--','-.'][i])
        ax.fill_between(x,[r['ci_low'] for r in rows],[r['ci_high'] for r in rows],color=COLORS[i],alpha=.1)
        handles.append(line)
    ax.axhline(.9,color=INK,ls=':',lw=.85)
    ax.set(xlim=(1.09,1.32),ylim=(-.035,1.045),xlabel='Communication ratio',ylabel='Recovery probability')
    ax=axes[1]
    rr=[r for r in csv.DictReader((ROOT/'results/reference/heatmaps.csv').open()) if r['d']=='10000' and r['M']=='1948']
    a=sorted({float(r['a']) for r in rr})
    z=sorted({int(r['z']) for r in rr})
    mat=np.full((len(z),len(a)),np.nan)
    for r in rr:
        i,j=z.index(int(r['z'])),a.index(float(r['a']))
        mat[i,j]=float(r['success_rate'])
        if r['is_frozen_prediction']=='True':
            ax.add_patch(Rectangle((j-.45,i-.45),.9,.9,fill=False,edgecolor='#f14c2b',linewidth=1.7))
    check(np.isfinite(mat).all(),'incomplete heatmap')
    ax.grid(False)
    im=ax.imshow(mat,cmap='viridis',origin='lower',vmin=0,vmax=1,aspect='auto')
    ax.set(xticks=range(len(a)),xticklabels=[f'{x:.2f}' for x in a],yticks=range(len(z)),
           yticklabels=z,xlabel='Circular parameter $a$',ylabel='Coupling length $z$')
    ax.tick_params(axis='x',labelsize=7.8)
    fig.colorbar(im,ax=ax,pad=.03,fraction=.05)
    key(fig,handles,3)
    finish(fig,out,'placement')


def comparison(main,out,series_override=None,parts_override=None):
    values=load(ROOT/'results/optimized/plotted-series.json')
    values['XYZ']={'communication':[],'update':[],'decode':[]}
    for r in main:
        d=r['d']
        values['XYZ']['communication'].append([d,r['R'],None])
        for m,f,s in [('update','update_ns',1),('decode','decode_ms',1000/d)]:
            values['XYZ'][m].append([d,r[f]*s,[r[f+'_lo']*s,r[f+'_hi']*s]])
    if series_override:
        values.update(series_override)
    names=['XYZ','IBLT','IBLT+SC','MiniSketch','CPISync','Rateless IBLT']
    for stem,metrics in [('communication',['communication']),('time',['update','decode'])]:
        fig,axes=panel(2,3.14)
        fig.subplots_adjust(top=.78,bottom=.175,wspace=.34,left=.08)
        handles=[]
        for ax,m in zip(axes,metrics):
            for i,name in enumerate(names):
                rr=sorted(values[name][m])
                x,y,ci=zip(*rr)
                label='XYZ-Sketch' if i==0 else name
                if series_override and i>=3:
                    label+=' (archive)'
                line=series(ax,x,y,i,label,list(zip(*ci)) if all(ci) else None)
                if series_override and i>=3:
                    line.set_linestyle('--')
                if m==metrics[0]:
                    handles.append(line)
            ax.set(xscale='log',xlabel='Difference size $d$',ylabel={
                'update':'Update (ns/element)','decode':'Decode (μs/difference)',
                'communication':'Communication ratio'}[m])
            if m!='communication':
                ax.set_yscale('log')
            ax.set_xticks([1e2,1e3,1e4,1e5,1e6])
        if stem=='communication':
            ax=axes[1]
            parts=parts_override or load(ROOT/'results/figures/communication-breakdown.json')['components_bits'][:3]
            x=np.arange(3)
            bottom=np.zeros(3)
            for i,label in enumerate(['Data','Checksum','Counter','Padding']):
                y=np.array([v[i+1] for v in parts])/3e6
                ax.bar(x,y,bottom=bottom,color=[TEAL,BLUE,'#e6a447','#788393'][i],label=label,width=.62)
                bottom+=y
            for i,v in enumerate(bottom):
                ax.text(i,v+.055,f'{v:.2f}',ha='center',fontsize=8)
            ax.set(xticks=x,xticklabels=['XYZ','IBLT','IBLT+SC'],ylim=(0,4.3),ylabel='Ratio at $d=10^5$')
            ax.legend(loc='upper center',ncol=2,fontsize=7.5,columnspacing=1,handlelength=1.2)
        key(fig,handles,3)
        finish(fig,out,stem)


def routeviews(rows,out):
    fig,axes=panel(3,2.75)
    handles=[]
    for ax,(field,title,factor) in zip(axes,[('wire_bytes','Message (kB)',.001),
            ('build_ms','Both builds (ms)',1),('decode_ms','Full decode (ms)',1)]):
        for i,(m,name) in enumerate([('xyz','XYZ-Sketch'),('external_iblt','IBLT'),('iblt_sc','IBLT+SC')]):
            rr=sorted([r for r in rows if r['method']==m],key=lambda r:r['hours'])
            x=np.arange(len(rr))+.062*(i-1)
            line=series(ax,x,[r[field]*factor for r in rr],i,name,
                        [[r[field+s]*factor for r in rr] for s in ('_min','_max')])
            if field=='wire_bytes':
                handles.append(line)
        ax.set(xticks=range(5),xticklabels=['2','6','12','24','168'],xlabel='Interval (h)',title=title)
        ax.margins(x=.08,y=.1)
        if field!='build_ms':
            ax.set_yscale('log')
            ax.set_yticks([.2,.5,1,2,5,10] if field=='decode_ms' else [2,5,10,20,50,100])
            ax.yaxis.set_major_formatter(ScalarFormatter())
        else:
            ax.set_ylim(bottom=0)
    key(fig,handles,3)
    finish(fig,out,'routeviews')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT/'results/revision')
    root=parser.parse_args().root
    p,a,s,r=summarize(root)
    out=root/'figures'
    out.mkdir(exist_ok=True)
    parameters(p,out)
    placement(out)
    comparison(s,out)
    routeviews(r,out)
