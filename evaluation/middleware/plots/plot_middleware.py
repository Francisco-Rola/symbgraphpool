#!/usr/bin/env python3
"""Reproduce final figures from mw-final5-all-compact.tar.gz. Medians and observed min/max across n=5; no inferential intervals."""
import argparse, tarfile, io, json, re
from pathlib import Path
import pandas as pd, numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import ScalarFormatter, PercentFormatter
p=argparse.ArgumentParser(description='Regenerate main-paper figures and table values from measured Middleware archives.')
p.add_argument('archive');p.add_argument('--out',required=True,type=Path);p.add_argument('--samples',type=int,default=5);p.add_argument('--headline-pdf',type=Path,default=None,help='Optional original two-panel trace figure; crop only. By default do not modify the existing headline.')
a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=True)
with tarfile.open(a.archive) as outer:
    ar={}
    for m in outer:
        match=re.search(r'-(primary|controls|complexity|scalability|granularity|divergence|compaction|recovery|adaptation|semantics|verify)-compact\.tar\.gz$',m.name)
        if m.isfile() and match:
            k=match.group(1)
            if k in ar: raise ValueError(f'Duplicate stage {k}')
            ar[k]=tarfile.open(fileobj=io.BytesIO(outer.extractfile(m).read()),mode='r:gz')
for k in ('primary','controls','complexity','scalability','divergence'):
    if k not in ar: raise ValueError(f'Missing stage: {k}')
def csv(k,n):return pd.read_csv(ar[k].extractfile(n))
def flat(k):return csv(k,'aggregate/records-flat.csv')
plt.rcParams.update({'font.family':'DejaVu Serif','font.size':8.3,'axes.labelsize':8.5,'axes.titlesize':8.5,'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.65,'xtick.labelsize':7.5,'ytick.labelsize':7.5,'legend.fontsize':7,'pdf.fonttype':42,'ps.fonttype':42,'savefig.dpi':240,'lines.linewidth':1.4,'lines.markersize':3.8,'axes.axisbelow':True,'errorbar.capsize':2})
blue='#0072B2';orange='#D55E00';green='#009E73';gray='#777777';purple='#CC79A7';gold='#E69F00'; black='#333333'
lanes=[1,6,24,96,384];ds=[f'conflictlab-lanes-{l}' for l in lanes]+['miniwarehouse-hot-0','miniwarehouse-hot-9000','native-mix']; names=['1','6','24','96','384','MW-U','MW-H','NM'];x=np.arange(8)
colors={'symbolic':blue,'contract-reuse':gray,'no-feedback':green,'adaptive-reuse':purple,'no-prediction':orange,'serial-reuse':gray,'concrete-discovery':gold}; labels={'symbolic':'BEACON','contract-reuse':'SpecPool','no-feedback':'No feedback','adaptive-reuse':'Adaptive reuse','no-prediction':'No prediction','serial-reuse':'Serial reuse','concrete-discovery':'Concrete discovery'}
def style(ax):ax.grid(axis='y',alpha=.24,linewidth=.45)
def save(fig,n):
 for ext in ['pdf','png']:fig.savefig(out/(n+'.'+ext),bbox_inches='tight',pad_inches=.035)
 plt.close(fig)
def stats(vals):
 v=np.asarray(vals,float)
 if v.shape[-1]!=a.samples or not np.isfinite(v).all(): raise ValueError(f'Incomplete or non-finite observations: {v.shape}; expected {a.samples} samples')
 mu=np.median(v,axis=-1);return mu,np.stack([mu-np.min(v,axis=-1),np.max(v,axis=-1)-mu])
def matrix(df,metric,mode,workers=4,datasets=ds):
 return df[(df['mode']==mode)&(df.workers==workers)].pivot(index='dataset',columns='sample',values=metric).reindex(datasets).to_numpy()
def ratio(df,mode,w=4,datasets=ds):return matrix(df,'total_ms','contract-reuse',w,datasets)/matrix(df,'total_ms',mode,w,datasets)
def err(ax,xx,v,**kw):
 mu,e=stats(v);return ax.errorbar(xx,mu,yerr=e,**kw)
def bars(ax,xx,v,width,**kw):
 mu,e=stats(v);return ax.bar(xx,mu,width,yerr=e,error_kw={'elinewidth':.65,'capsize':1.7,'capthick':.65},**kw)
def base(ax):ax.axhline(1,color=black,ls=':',lw=.8);style(ax)
t=csv('primary','timing-samples.csv');p=csv('primary','pairs-samples.csv');c=csv('controls','timing-samples.csv');z=csv('complexity','timing-samples.csv')
rows=[]
for stage,df in [('primary',t),('controls',c),('complexity',z)]:
 for (dataset,workers),g in df.groupby(['dataset','workers']):
  base_rows=g[g['mode']=='contract-reuse'].set_index('sample')
  for mode,h in g.groupby('mode'):
   h=h.set_index('sample'); assert len(h)==len(base_rows)==a.samples and set(h.index)==set(base_rows.index)
   v=(base_rows.total_ms/h.total_ms).to_numpy();assert np.isfinite(v).all()
   rows.append(dict(stage=stage,dataset=dataset,workers=workers,mode=mode,n=len(v),median_speedup=np.median(v),mean_speedup=np.mean(v),min_speedup=np.min(v),max_speedup=np.max(v),std_speedup=np.std(v,ddof=1) if len(v)>1 else 0,median_ms_per_block=np.median(h.total_ms/h.blocks),replay_fraction=h.replays.sum()/h.transactions.sum()))
pd.DataFrame(rows).to_csv(out/'timing-statistics.csv',index=False)
# Single-column graphics at final printed size, not downscaled wide panels.
plt.rcParams.update({'font.size':8.5,'axes.labelsize':8.5,'xtick.labelsize':8,'ytick.labelsize':8,'legend.fontsize':7.5,'lines.markersize':3.5})
fig,ax=plt.subplots(figsize=(3.32,1.70),layout='constrained')
for w,col,m,ls in zip([1,2,4,8],[gray,orange,green,blue],['s','^','D','o'],[':','-.','--','-']):err(ax,np.arange(5),ratio(t,'symbolic',w,ds[:5]),color=col,marker=m,linestyle=ls,label=f'{w}w')
upper=max(4.2,1.05*max(np.max(ratio(t,'symbolic',w,ds[:5])) for w in [1,2,4,8]));ax.set(xticks=range(5),xticklabels=names[:5],xlabel='ConflictLab lanes',ylabel='Speedup (×)',ylim=(0,upper));
if upper==4.2: ax.set_yticks([0,1,2,3,4])
ax.legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1.0),ncol=4,fontsize=7.5,handlelength=1.6,columnspacing=1.0,borderaxespad=.1);base(ax);save(fig,'compact-lanes')
# Main-paper complexity curve: retain all contention levels and report the static ablation separately.
works=[1,32768,131072,524288,786432]
fig,ax=plt.subplots(figsize=(3.32,1.58),layout='constrained')
for l,col,m,ls in zip([1,24,384],[gray,orange,blue],['s','^','o'],[':','--','-']):
 dd=[f'conflictlab-lanes-{l}-work-{w}' for w in works];xx=np.median(matrix(z,'serial_ms','contract-reuse',4,dd),axis=1)*1000/7680
 err(ax,xx,ratio(z,'symbolic',4,dd),color=col,marker=m,linestyle=ls,label=f'{l} lane'+('' if l==1 else 's'))
upper=max(3.8,1.05*max(np.max(ratio(z,'symbolic',4,[f'conflictlab-lanes-{l}-work-{w}' for w in works])) for l in [1,24,384]));base(ax);ax.set(ylabel='Speedup (×)',ylim=(0,upper),xlabel='Serial cost per transaction (µs)');ax.set_xscale('log');ax.set_xticks([200,400,800,1600]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.legend(frameon=False,loc='center right',fontsize=7.2);save(fig,'compact-complexity')
# Main-paper scalability: retain ConflictLab and MiniWarehouse; the full figure is supplementary.
s=csv('scalability','planning-samples.csv');assert (s.status=='ok').all();fig,ax=plt.subplots(figsize=(3.32,1.95),layout='constrained');ws=['cl-serial','cl-24','cl-independent','mw-uniform','mw-hot'];labs=['CL-1','CL-24','CL-384','MW-U','MW-H']
# "cl-independent" uses one lane per candidate, not fixed 384 lanes.
labs[2]='CL-indep.'
for w,l,col,m,ls in zip(ws,labs,[gray,green,blue,orange,purple,gold],['s','^','o','D','v','x'],[':','--','-','-','-.','None']):
 q=s[(s.workload==w)&(s.probe=='graph-plain')&(s.n<=1024)].pivot(index='n',columns='sample',values='plan_wall_nanos');err(ax,q.index,q.to_numpy()/1e6,color=col,marker=m,linestyle=ls,label=l)
ax.set_xscale('log',base=2);ax.set_yscale('log');ax.set_xticks([32,128,384,1024]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.set_xlabel('Candidate transactions');ax.set_ylabel('Planning time (ms)');style(ax);ax.legend(frameon=False,loc='upper left',ncol=2,fontsize=7.2,handlelength=1.5,columnspacing=.8);save(fig,'compact-scaling')
# Window sensitivity retained in table: every workload, including unfavorable cases, all three alpha values, feedback charged.
r=pd.read_json(ar['primary'].extractfile('records-compact.jsonl'),lines=True);r=r[r.source.str.startswith('timing/')];grid=np.array([.25,.5,1.])
for d in [ds[2]]+ds[5:]:
 vals=[]
 for mode in ['contract-reuse','symbolic']:
  ys=[];fs=[]
  for i,q in r[(r.dataset==d)&(r.middleware_planner==mode)&(r.workers==4)].groupby('sample'):
   assert len(q)==20;S=q.matched_serial_nanos.to_numpy();P=q.pre_consensus_nanos.to_numpy();R=q.post_consensus_nanos.to_numpy();F=q.symb_feedback_build_nanos.fillna(0).to_numpy()+q.symb_rust_feedback_nanos.fillna(0).to_numpy();ys.append(100*(R+np.maximum(0,P-grid[:,None]*S)).sum(1)/S.sum());fs.append(100*F.sum()/S.sum())
  y=np.array(ys);vals.append(np.median(y,axis=0));
  if mode=='symbolic': vals.append(np.median(y+np.asarray(fs)[:,None],axis=0))
 print('WINDOW',d, np.round(vals,2).tolist())
for i,d in enumerate(ds):
 print('CONTROL',names[i], ' '.join(f'{np.median(ratio(c,m)[i]):.2f}' for m in ['serial-reuse','no-prediction','concrete-discovery','no-feedback','symbolic']),f'{100*matrix(c,"replays","no-prediction")[i].mean()/7680:.1f}',f'{100*matrix(c,"replays","symbolic")[i].mean()/7680:.1f}')
def pooled_accuracy(df, dataset, mode, workers=8):
 q=df[(df.dataset==dataset)&(df['mode']==mode)&(df.workers==workers)]
 if len(q)!=a.samples or q['sample'].nunique()!=a.samples: raise ValueError(f'Incomplete accuracy observations for {dataset}/{mode}')
 tp,fp,fn=q[['schedule_tp','schedule_fp','schedule_fn']].sum()
 return (100*tp/(tp+fp) if tp+fp else float('nan'),100*tp/(tp+fn) if tp+fn else float('nan'))
for i,d in enumerate(ds[5:]):
 gp,_=pooled_accuracy(p,d,'contract-reuse');bp,br=pooled_accuracy(p,d,'symbolic')
 print('APP',names[i+5], ' '.join(f'{np.median(ratio(t,m,w)[i+5]):.2f}' for m,w in [('symbolic',4),('symbolic',8),('no-feedback',8),('adaptive-reuse',8)]),f'{gp:.2f} {bp:.2f} {br:.2f}')
# Separate contention levels: median reuse and full five-seed ranges.
d=flat('divergence');divs=['identical','reorder-5pct','reorder-20pct','tail-5pct','tail-20pct','tail-reorder-10pct'];q=d[d['param.consensus_cutoff_ms']==250];fig,ax=plt.subplots(figsize=(3.32,1.58),layout='constrained')
for j,(cont,col,m) in enumerate([('25pct',blue,'o'),('75pct',orange,'s')]):
 v=q[q['param.contention']==cont].pivot(index='param.consensus_divergence',columns='metadata.seed',values='execution.reused_results').reindex(divs).to_numpy()/512*100
 err(ax,np.arange(6)+(j-.5)*.24,v,color=col,marker=m,linestyle='None',label=cont[:-3]+'% contention')
ax.set(xticks=range(6),xticklabels=['ID','R5','R20','T5','T20','TR10'],ylabel='Reused (%)',ylim=(0 if q['execution.reused_results'].min()/512*100<35 else 35,105),yticks=[0,20,40,60,80,100] if q['execution.reused_results'].min()/512*100<35 else [40,60,80,100]);ax.legend(frameon=False,ncol=2,fontsize=7.1,loc='lower center',bbox_to_anchor=(.5,1.0));style(ax);save(fig,'compact-divergence')

# Export complete planning results, including the omitted larger batches.
s.to_csv(out/'planning-all-sizes.csv',index=False)
# Preserve an already regenerated trace figure unless an explicit archival source is supplied.
if a.headline_pdf is not None:
 import fitz
 source=a.headline_pdf
 if source.resolve()==(out/'compact-headline.pdf').resolve(): raise ValueError('Headline source and destination must differ')
 with fitz.open(source) as src:
  page=src[0]; clip=fitz.Rect(0,0,page.rect.width,176)
  with fitz.open() as dst:
   p=dst.new_page(width=clip.width,height=clip.height);p.show_pdf_page(p.rect,src,0,clip=clip)
   dst.save(out/'compact-headline.pdf')
else:
 print('HEADLINE unchanged: supply --headline-pdf for archival crop, or run plot_trace_headline.py with recovered trace measurements.')
