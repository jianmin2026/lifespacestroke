import os, sys, json
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parent
os.chdir(root)
sys.path.insert(0,str(root.parent/'src'))
os.environ.update(TMPDIR=str(root),MPLCONFIGDIR=str(root/'.mpl'),XDG_CACHE_HOME=str(root/'.cache'),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1')
import matplotlib as mpl
mpl.use("Agg")
import numpy as np, pandas as pd, sklearn, scipy

import matplotlib.pyplot as plt
from matplotlib.colors import to_rgba
from matplotlib.ticker import FixedLocator, NullLocator
from PIL import Image
data=json.loads(Path('simulation_and_scalability_results.json').read_text())
df=pd.DataFrame(data['replicates'])
rng=np.random.default_rng(20261218)
ink='#0F2942'
red,blue,purple='#B84A39','#0D5C75','#5C4B8A'
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,
 'axes.edgecolor':'#98ABB6','axes.labelcolor':ink,'text.color':ink,'xtick.color':ink,'ytick.color':ink,
 'axes.axisbelow':True,'axes.titlepad':11,'xtick.major.pad':6,'axes.labelpad':7})
fig=plt.figure(figsize=(14,9),dpi=300,layout='constrained')
fig.get_layout_engine().set(w_pad=.14,h_pad=.16,hspace=.09,wspace=.04)
A,B,C,D=fig.subfigures(2,2).flat
def title(sub,t):
    sub.suptitle(t,fontsize=14,fontweight='bold',x=.032,ha='left')
def box(ax,x,v,c):
    assert len(v)==100
    ax.scatter(x+rng.uniform(-.23,.23,len(v)),v,s=8,color=c,alpha=.32,linewidths=0)
    ax.boxplot(v,positions=[x],widths=.45,patch_artist=True,showfliers=False,manage_ticks=False,
        boxprops=dict(facecolor=to_rgba(c,.10),edgecolor=c,linewidth=1.4),
        medianprops=dict(color=ink,linewidth=1.65),capprops=dict(color=c),whiskerprops=dict(color=c))
    ax.grid(axis='y',color='#DEE6EB',lw=.65)
title(A,'A    Preprocessing and screening leakage')
title(B,'B    Longitudinal patient-ID leakage')
for sub,study,ns,methods,labels in [(A,'A',[250,450],['naive','strict'],['Naive','Strict']),
                                      (B,'B',[180],['row','group'],['Row-level','Grouped'])]:
    axes=sub.subplots(1,len(ns),sharey=True,squeeze=False)[0]
    for ax,n in zip(axes,ns):
        g=df[(df.study==study)&(df.n==n)]
        x=g.pivot(index='rep',columns='method',values='test_auc')
        diff=(x[methods[0]]-x[methods[1]]).mean()
        for j,m in enumerate(methods):
            for k,col in enumerate(['test_auc','external_auc']):
                box(ax,1+j+2*k,g[g.method==m][col].values,[red,blue][j])
        prefix=f'N = {n}' if study=='A' else '180 patients × 3 visits'
        ax.set_title(f'{prefix}    ·    Mean paired Δ = {diff:+.4f}',fontsize=10.5)
        ax.set_xticks(range(1,5),[m+'\n'+t for t in ['test','external'] for m in labels],fontsize=9)
        ax.set(xlim=(.5,4.5),ylim=(.49,1.01))
        ax.axvline(2.5,color='#B9C7CF',ls=':',lw=1)
    axes[0].set_ylabel('ROC AUC')
    sub.supxlabel('Test Δ = naive − strict (lifespacestroke)   ·   External N = 5,000' if study=='A' else 'Test Δ = row-level − grouped   ·   External N = 1,500 new patients',fontsize=10)
title(C,'C    Recalibration after a 12-point LSA-C shift')
for ax,col,t in zip(C.subplots(1,3),['brier','abs_citl','slope'],['Brier score','|Calibration intercept|','Calibration slope']):
    for j,m in enumerate(['transport','intercept_only','logistic_recalibration']):
        box(ax,j,df[df.method==m][col].values,[red,blue,purple][j])
    ax.set_xticks([0,1,2],['U','I','L'])
    ax.set_xlim(-.5,2.5)
    ax.set_title(t,fontsize=10.5)
    if col!='brier':ax.axhline(int(col=='slope'),ls='--',color=ink,lw=.9)
C.supxlabel('U  Uncalibrated       I  Intercept only       L  Logistic recalibration\n225 update and 225 held-out records per replicate',fontsize=10,linespacing=1.6)
title(D,'D    Computational scalability')
ax=D.subplots()
for w,c,marker,label in [('batch',blue,'o','Seven-scale batch scoring + QC'),('sqlite',purple,'s','AES-256-GCM SQLite + SHA-256 audit chain')]:
    rows=[r for r in data['benchmark'] if r['workload']==w]
    ax.loglog([r['n'] for r in rows],[r['median_seconds'] for r in rows],marker=marker,color=c,label=label,lw=2)
ax.set_xticks([100,500,2000,5000,20000,50000],['100','500','2,000','5,000','20,000','50,000'])
ax.set_yticks([.01,.03,.1,.3,1,3],['0.01','0.03','0.1','0.3','1','3'])
ax.set(xlim=(75,71000),ylim=(.006,4),ylabel='Median runtime (seconds)',xlabel='Records or visits (log scale)')
ax.xaxis.set_minor_locator(NullLocator())
ax.yaxis.set_minor_locator(NullLocator())
ax.grid(color='#DEE6EB',lw=.65)
ax.legend(loc='upper center',bbox_to_anchor=(.5,-.25),frameon=False,fontsize=10)
fig.suptitle('Simulation distributions across 100 replicates per setting     /     Runtime across five runs per size',fontsize=11,color='#4A606D')
path='Figure3_Leakage_and_Recalibration_Simulation.png'
fig.savefig(path,dpi=300)
with Image.open(path) as im:
    assert im.size==(4200,2700) and abs(im.info['dpi'][0]-300)<.1
    im.verify()
