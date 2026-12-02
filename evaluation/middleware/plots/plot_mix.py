#!/usr/bin/env python3
"""Plot native application comparison from two separate matched campaigns.
Usage: python generate-mix-final.py mw-final5-all-compact.tar.gz mw-remaining-mix-final-mix-compact.tar.gz --out figures/condensed
All timing ratios are matched by dataset, worker count and repetition within each campaign.
"""
import argparse, io, tarfile
from pathlib import Path
import pandas as pd, numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
p=argparse.ArgumentParser();p.add_argument('primary');p.add_argument('mix');p.add_argument('--out',default='figures/condensed');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
with tarfile.open(a.primary) as f:
 m=next(m for m in f if m.name.endswith('-primary-compact.tar.gz'))
 with tarfile.open(fileobj=io.BytesIO(f.extractfile(m).read()),mode='r:gz') as g:
  old=pd.read_csv(g.extractfile('timing-samples.csv')); oldpairs=pd.read_csv(g.extractfile('pairs-samples.csv'))
with tarfile.open(a.mix) as f:
 new=pd.read_csv(f.extractfile('timing-samples.csv')); newpairs=pd.read_csv(f.extractfile('pairs-samples.csv'))
warehouse=['miniwarehouse-hot-0','miniwarehouse-hot-9000']; mixes=['native-mix','native-mix-token-heavy','native-mix-low-nft','native-mix-defi-heavy','native-mix-nft-heavy']; ds=warehouse+mixes
names=['MW-U','MW-H','NM-orig.','NM-token','NM-lowNFT','NM-DeFi','NM-NFT']
t=pd.concat([old[old.dataset.isin(warehouse)],new],ignore_index=True);d=pd.concat([oldpairs[oldpairs.dataset.isin(warehouse)],newpairs],ignore_index=True)
base=t[t['mode']=='contract-reuse'][['dataset','workers','sample','total_ms']].rename(columns={'total_ms':'baseline'})
t=t.merge(base,on=['dataset','workers','sample'],validate='many_to_one'); t['speedup']=t.baseline/t.total_ms
plt.rcParams.update({'font.family':'DejaVu Serif','font.size':8.2,'axes.labelsize':8.5,'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.65,'xtick.labelsize':8,'ytick.labelsize':7.7,'legend.fontsize':7.3,'pdf.fonttype':42,'ps.fonttype':42,'savefig.dpi':240,'axes.axisbelow':True})
blue='#0072B2';orange='#D55E00';green='#009E73';gray='#777777';purple='#CC79A7'
# Main paper: fixed four-worker comparison, matching the headline configuration.
fig,ax=plt.subplots(figsize=(3.32,1.96));y=np.arange(len(ds));fig.subplots_adjust(left=.30,right=.97,bottom=.24,top=.96)
v=t[(t['mode']=='symbolic')&(t.workers==4)].pivot(index='dataset',columns='sample',values='speedup').reindex(ds).to_numpy();assert v.shape==(7,5) and np.isfinite(v).all()
med=np.median(v,axis=1);err=np.stack([med-v.min(1),v.max(1)-med])
ax.barh(y,med,height=.64,color=blue,zorder=2)
ax.errorbar(med,y,xerr=err,fmt='none',ecolor='#222222',elinewidth=.8,capsize=2,zorder=3)
for i,m in enumerate(med):
 ax.text(.055,y[i],f'{m:.2f}×',va='center',ha='left',fontsize=8.5,color='white',zorder=5)
ax.set(yticks=y,yticklabels=names,xlabel='Speedup over SpecPool (×)',xlim=(0,1.85),xticks=[0,.5,1,1.5],ylim=(6.55,-.55));ax.tick_params(axis='y',length=0,pad=4,labelsize=9);ax.tick_params(axis='x',labelsize=9);ax.xaxis.label.set_size(9)
ax.axvline(1,color='#333333',ls='--',lw=.85,zorder=4);ax.axhline(1.5,color='#aaaaaa',lw=.6);ax.grid(axis='x',alpha=.16,linewidth=.45)
for ext in ['pdf','png']:fig.savefig(out/f'compact-applications.{ext}',dpi=300)
plt.close(fig)
# Supplement: original four-mode comparison.
fig,ax=plt.subplots(figsize=(3.32,2.18),layout='constrained'); y=np.arange(len(ds));
for j,(mode,w,label,color,m) in enumerate([('symbolic',4,'B, 4w',orange,'^'),('symbolic',8,'B, 8w',blue,'o'),('no-feedback',8,'NF, 8w',green,'D'),('adaptive-reuse',8,'AR, 8w',purple,'s')]):
 v=t[(t['mode']==mode)&(t.workers==w)].pivot(index='dataset',columns='sample',values='speedup').reindex(ds).to_numpy();assert v.shape==(7,5) and np.isfinite(v).all()
 med=np.median(v,axis=1);e=np.stack([med-v.min(1),v.max(1)-med]);ax.errorbar(med,y+(j-1.5)*.15,xerr=e,color=color,marker=m,linestyle='none',markersize=3.0,elinewidth=.75,capsize=1.5,label=label)
ax.set(yticks=y,yticklabels=names,xlabel='Speedup over SpecPool (×)',xlim=(.35,2.3),xticks=[.5,1,1.5,2],ylim=(6.55,-.55));ax.axvline(1,color=gray,ls=':',lw=.9);ax.axhline(1.5,color='#bbbbbb',lw=.55);ax.grid(axis='x',alpha=.2,linewidth=.45);ax.legend(frameon=False,loc='lower center',bbox_to_anchor=(.50,1.0),ncol=2,handlelength=1.3,columnspacing=1.15,borderaxespad=.15)
for ext in ['pdf','png']:fig.savefig(out/f'supp-app-all-modes.{ext}',bbox_inches='tight',pad_inches=.035)
plt.close(fig)
# Supplement: all accuracy values (pooled conflict counts) and replay fractions.
a=d.groupby(['dataset','mode'])[['schedule_tp','schedule_fp','schedule_fn']].sum(); a['precision']=100*a.schedule_tp/(a.schedule_tp+a.schedule_fp);a['recall']=100*a.schedule_tp/(a.schedule_tp+a.schedule_fn)
fig,axs=plt.subplots(1,2,figsize=(6.8,2.45),layout='constrained',sharey=True)
for ax,metric,title in zip(axs,['precision','recall'],['Ordering-pair precision (%)','Ordering-pair recall (%)']):
 for j,(mode,label,color,m) in enumerate([('contract-reuse','SpecPool',gray,'s'),('symbolic','BEACON',blue,'o'),('no-feedback','No feedback',green,'D')]):
  vals=a.xs(mode,level='mode').reindex(ds)[metric].to_numpy();ax.scatter(vals,y+(j-1)*.19,marker=m,color=color,s=15,label=label)
 ax.set(xlabel=title,yticks=y,yticklabels=names,xlim=(-2,105),xticks=[0,25,50,75,100],ylim=(6.55,-.55));ax.grid(axis='x',alpha=.2);ax.axhline(1.5,color='#bbbbbb',lw=.55)
axs[0].legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1),ncol=3,fontsize=7.1)
for ext in ['pdf','png']:fig.savefig(out/f'supp-app-accuracy.{ext}',bbox_inches='tight',pad_inches=.035)
plt.close(fig)
