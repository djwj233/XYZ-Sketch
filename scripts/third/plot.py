"""Optional companion graphic for the 30 complete input pairs, independent of the paper build."""
import argparse
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--base',type=Path,default=Path(__file__).resolve().parents[2]/'results/third')
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args()
data=[json.loads(line) for line in (args.base/'timing/runs.jsonl').read_text().splitlines()]
ids=np.arange(35,65)
colors=['#8A5A20','#2756AE','#007B65']
names=['IBLT+SC, full scans','IBLT+SC, queue','XYZ-Sketch']
times=np.zeros((3,30))
ok=np.zeros((3,30),dtype=bool)
for j,m in enumerate(['scan','queue','xyz']):
    for i,t in enumerate(ids):
        r,=[r for r in data if r['trial']==t and r['method']==m]
        times[j,i]=1000*sum(r[k] for k in ['sender','transfer','receiver'])
        ok[j,i]=r['success']
ink='#132B43'
plt.rcParams.update({'font.size':10,'text.color':ink,'axes.labelcolor':ink,'xtick.color':ink,'ytick.color':ink,
                     'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
                     'axes.edgecolor':'#C1CED6','font.family':'DejaVu Sans'})
fig=plt.figure(figsize=(11,6.8),facecolor='white')
fig.text(.073,.925,'A queue narrows the decoding time gap',fontsize=21,weight='bold')
fig.text(.073,.876,'100,000 differences   /   10 million keys per set   /   30 paired first attempts   /   one pinned CPU',fontsize=11)
ax=fig.add_axes([.087,.454,.878,.318])
ratio=fig.add_axes([.087,.162,.878,.197])
for a in (ax,ratio):
    a.set_axisbelow(True)
    a.grid(axis='y',color='#DFE7EB',lw=.8)
    a.set_xlim(34.4,64.6)
    a.tick_params(length=0,pad=6)
    a.set_xticks(ids)
    a.tick_params(axis='x',labelsize=8)
ax.set_xticklabels([])
ax.set_ylim(0,max(times[0])*1.1)
ax.set_ylabel('Decode time (ms)',labelpad=10)
ax.vlines(ids,times.min(0),times.max(0),color='#C6D0D9',lw=1)
for j,c in enumerate(colors):
    ax.scatter(ids[ok[j]]+[0,-.12,.12][j],times[j,ok[j]],color=c,label=f'{names[j]}  {times[j].mean():.2f} ms',s=28,marker=['s','o','D'][j],zorder=3)
if (~ok[2]).sum()!=1:raise ValueError('This graphic requires one explicitly identified failure')
fail=ids[~ok[2]][0]
ax.scatter([fail],times[2,~ok[2]],marker='x',s=56,lw=2,color='#B13847',zorder=4)
ax.annotate('XYZ decode failed',xy=(fail,times[2,~ok[2]][0]),xytext=(fail+1,21),color='#B13847',fontsize=9)
ax.legend(loc='lower left',bbox_to_anchor=(-.01,1.025),ncol=3,frameon=False,columnspacing=2,handletextpad=.4,borderpad=0)
delta=times[1]-times[2]
mask=ok.all(0)
ratio.axhline(0,color='#60809B',lw=1)
ratio.bar(ids[mask],delta[mask],width=.58,color=np.where(delta[mask]>=0,colors[1],colors[2]))
ratio.text(fail,0,'×',color='#B13847',ha='center',va='center',fontsize=14,weight='bold')
ratio.set_ylabel('Difference (ms)',labelpad=10)
ratio.set_xlabel('Input pair ID',labelpad=7)
ratio.set_title('Queue minus XYZ-Sketch on the 29 jointly recovered pairs',loc='left',fontsize=11,weight='bold',pad=11)
fig.text(.087,.035,'Means include failures. Times cover serialization, copying, parsing, subtraction, recovery and output normalization.',fontsize=9,color='#41586A')
fig.savefig(args.out,dpi=180)
