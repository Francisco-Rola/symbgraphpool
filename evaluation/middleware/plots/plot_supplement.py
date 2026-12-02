#!/usr/bin/env python3
"""Reproduce final figures from mw-final5-all-compact.tar.gz. Medians and observed min/max across n=5 for timings; means for selected aggregate diagnostics; no inferential intervals."""
import argparse, tarfile, io, json, re
from pathlib import Path
import pandas as pd, numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import ScalarFormatter, PercentFormatter
p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--out',default=str(Path(__file__).parent));a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
with tarfile.open(a.archive) as outer:
    ar={re.search(r'-(primary|controls|complexity|scalability|granularity|divergence|compaction|recovery|adaptation|semantics|verify)-compact\.tar\.gz$',m.name).group(1):tarfile.open(fileobj=io.BytesIO(outer.extractfile(m).read()),mode='r:gz') for m in outer if m.isfile() and re.search(r'-(primary|controls|complexity|scalability|granularity|divergence|compaction|recovery|adaptation|semantics|verify)-compact\.tar\.gz$',m.name)}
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
 v=np.asarray(vals,float); mu=np.nanmedian(v,axis=-1);return mu,np.stack([mu-np.nanmin(v,axis=-1),np.nanmax(v,axis=-1)-mu])
def matrix(df,metric,mode,workers=4,datasets=ds):
 return df[(df['mode']==mode)&(df.workers==workers)].pivot(index='dataset',columns='sample',values=metric).reindex(datasets).to_numpy()
def ratio(df,mode,w=4,datasets=ds):return matrix(df,'total_ms','contract-reuse',w,datasets)/matrix(df,'total_ms',mode,w,datasets)
def err(ax,xx,v,**kw):
 mu,e=stats(v);return ax.errorbar(xx,mu,yerr=e,**kw)
def bars(ax,xx,v,width,**kw):
 mu,e=stats(v);return ax.bar(xx,mu,width,yerr=e,error_kw={'elinewidth':.65,'capsize':1.7,'capthick':.65},**kw)
def base(ax):ax.axhline(1,color=black,ls=':',lw=.8);style(ax)
t=csv('primary','timing-samples.csv');p=csv('primary','pairs-samples.csv');c=csv('controls','timing-samples.csv');z=csv('complexity','timing-samples.csv')
# A: all contention levels, all application workloads, measured schedule accuracy.
fig,axs=plt.subplots(1,3,figsize=(7.1,2.4),layout='constrained',gridspec_kw={'width_ratios':[1.08,1,1.25]})
for w,col,m in zip([1,2,4,8],[gray,orange,green,blue],['s','^','D','o']):err(axs[0],np.arange(5),ratio(t,'symbolic',w,ds[:5]),color=col,marker=m,label=f'{w} worker'+('' if w==1 else 's'))
axs[0].set(xticks=range(5),xticklabels=names[:5],xlabel='ConflictLab lanes',ylabel='Speedup over SpecPool',title='(a) Intra-contract concurrency',ylim=(0,4.3));axs[0].legend(frameon=False,loc='lower right',ncol=2,fontsize=6.4);base(axs[0])
for j,m in enumerate(['symbolic','no-feedback','adaptive-reuse']):bars(axs[1],np.arange(3)+(j-1)*.25,ratio(t,m,8,ds[5:]),.24,color=colors[m],label=labels[m])
axs[1].set(xticks=range(3),xticklabels=names[5:],title='(b) Native apps, 8 workers',ylabel='Speedup over SpecPool',ylim=(0,2.55));axs[1].legend(frameon=False,fontsize=6.3,loc='upper right');base(axs[1])
sub=ds[1:4]+ds[5:];sn=names[1:4]+names[5:]
for j,m in enumerate(['contract-reuse','symbolic']):bars(axs[2],np.arange(6)+(j-.5)*.37,matrix(p,'schedule_precision',m,8,sub)*100,.36,color=colors[m],label=labels[m])
axs[2].set(xticks=range(6),xticklabels=sn,ylim=(0,120),title='(c) Ordering precision',ylabel='Precision (%)');axs[2].tick_params(axis='x',rotation=25);axs[2].legend(frameon=False,loc='upper center',ncol=2,fontsize=6.5);style(axs[2]);save(fig,'final-matched')
# F: controls all modes, total and replay.
fig,axs=plt.subplots(2,1,figsize=(7.1,3.05),sharex=True,layout='constrained');modes=['serial-reuse','no-prediction','concrete-discovery','no-feedback','symbolic'];w=.15
for j,m in enumerate(modes):
 xx=x+(j-2)*w;bars(axs[0],xx,ratio(c,m),w,color=colors[m],label=labels[m]);bars(axs[1],xx,100*matrix(c,'replays',m)/7680,w,color=colors[m])
base(axs[0]);axs[0].set(ylabel='Speedup over SpecPool',title='(a) Total execution time',ylim=(0,4.15));axs[0].legend(ncol=5,loc='upper center',frameon=False,handlelength=1.15,columnspacing=.8);axs[1].set(ylabel='Re-execution (%)',title='(b) Canonical replay fraction',ylim=(0,110),xlabel='ConflictLab lanes / native workload');axs[1].set_xticks(x,names);style(axs[1]);save(fig,'final-acquisition')
# C: cost sensitivity. x is mean measured serial time; range for vertical metrics.
fig,axs=plt.subplots(1,2,figsize=(7.1,2.2),layout='constrained');works=[1,32768,131072,524288,786432]
for l,col,m in zip([1,24,384],[gray,orange,blue],['s','^','o']):
 dd=[f'conflictlab-lanes-{l}-work-{w}' for w in works];xx=np.median(matrix(z,'serial_ms','contract-reuse',4,dd),axis=1)*1000/7680
 for mode,ls in [('symbolic','-'),('no-feedback','--')]:err(axs[0],xx,ratio(z,mode,4,dd),color=col,marker=m,linestyle=ls,markerfacecolor=col if mode=='symbolic' else 'white',label=f'{l} lane'+('' if l==1 else 's') if mode=='symbolic' else None)
 overhead=100*(matrix(z,'planning_ms','symbolic',4,dd)+matrix(z,'feedback_ms','symbolic',4,dd))/matrix(z,'serial_ms','symbolic',4,dd);err(axs[1],xx,overhead,color=col,marker=m,label=f'{l} lane'+('' if l==1 else 's'))
base(axs[0]);axs[0].set(ylabel='Speedup over SpecPool',title='(a) Cost amortization',ylim=(0,4.0));axs[0].legend(frameon=False,loc='center right');axs[0].text(.03,.97,'Solid: BEACON\nDashed: no feedback',transform=axs[0].transAxes,va='top',fontsize=7);axs[1].set(ylabel='Planning + feedback / serial (%)',title='(b) Relative overhead',ylim=(0,75));axs[1].legend(frameon=False);style(axs[1])
for ax in axs:ax.set_xscale('log');ax.set_xticks([200,400,800,1600]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.set_xlabel('Median serial cost per tx (µs)')
save(fig,'final-complexity')
# G: plain and full planning and process memory.
s=csv('scalability','planning-samples.csv');assert (s.status=='ok').all();fig,axs=plt.subplots(1,3,figsize=(7.1,2.42),layout='constrained');ws=['cl-serial','cl-24','cl-independent','mw-uniform','mw-hot','native-mix'];labs=['CL-1','CL-24','CL-independent','MW-uniform','MW-hot','NativeMix']
for w,l,col,m in zip(ws,labs,[gray,green,blue,orange,purple,gold],['s','^','o','D','v','x']):
 for ax,probe,metric,div in [(axs[0],'graph-plain','plan_wall_nanos',1e6),(axs[1],'graph-plain','max_rss_kib',1024),(axs[2],'full-plan','plan_wall_nanos',1e6)]:
  q=s[(s.workload==w)&(s.probe==probe)].pivot(index='n',columns='sample',values=metric);err(ax,q.index,q.to_numpy()/div,color=col,marker=m,label=l)
for i,ax in enumerate(axs):ax.set_xscale('log',base=2);ax.set_yscale('log');ax.set_xticks([32,128,512,2048,6144] if i<2 else [32,128,512,1024]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.tick_params(axis='x',rotation=30);ax.set_xlabel('Candidate transactions');style(ax)
axs[0].set(title='(a) Graph-only planning',ylabel='Planning time (ms)');axs[1].set(title='(b) Peak process memory',ylabel='Peak RSS (MiB)');axs[2].set(title='(c) Full-plan probe',ylabel='Planning time (ms)');axs[0].legend(frameon=False,fontsize=6.2,loc='upper left');save(fig,'final-scalability')
# E: per-repetition normalized modeled tail, includes feedback sensitivity; range band.
r=pd.read_json(ar['primary'].extractfile('records-compact.jsonl'),lines=True);r=r[r.source.str.startswith('timing/')];grid=np.linspace(0,1.5,151)
fig,axs=plt.subplots(2,2,figsize=(7.1,3.25),sharex=True,sharey=True,layout='constrained')
for ax,d,title in zip(axs.flat,[ds[2]]+ds[5:],['(a) ConflictLab, 24 lanes','(b) MiniWarehouse, uniform','(c) MiniWarehouse, hot','(d) NativeMix']):
 for mode in ['contract-reuse','symbolic']:
  ys=[];fs=[]
  for i,q in r[(r.dataset==d)&(r.middleware_planner==mode)&(r.workers==4)].groupby('sample'):
   assert len(q)==20;S=q.matched_serial_nanos.to_numpy();P=q.pre_consensus_nanos.to_numpy();R=q.post_consensus_nanos.to_numpy(); F=q.symb_feedback_build_nanos.fillna(0).to_numpy()+q.symb_rust_feedback_nanos.fillna(0).to_numpy(); ys.append(100*(R+np.maximum(0,P-grid[:,None]*S)).sum(1)/S.sum());fs.append(100*F.sum()/S.sum())
  y=np.array(ys);col=colors[mode];ax.plot(grid,np.median(y,axis=0),color=col,ls='--' if mode=='contract-reuse' else '-',label=labels[mode]);ax.fill_between(grid,y.min(0),y.max(0),color=col,alpha=.12,lw=0)
  if mode=='symbolic':ax.plot(grid,np.median(y+np.asarray(fs)[:,None],axis=0),color=col,ls=':',label='BEACON + feedback')
 ax.axvline(.5,color=black,alpha=.35,lw=.6);ax.axhline(100,color=black,alpha=.35,lw=.6);ax.set_yscale('log');ax.set_ylim(.1,250);ax.set_title(title);style(ax)
axs[0,0].legend(frameon=False,loc='upper right',fontsize=6.7);axs[0,0].set_ylabel('Tail / serial (%)');axs[1,0].set_ylabel('Tail / serial (%)');[a.set_xlabel('Ordering window / serial block time') for a in axs[1]];save(fig,'final-window')
# I: reuse composition at 250 ms, per-seed mean across both contention levels; speedup across cutoffs.
d=flat('divergence');divs=['identical','reorder-5pct','reorder-20pct','tail-5pct','tail-20pct','tail-reorder-10pct'];dl=['Identical','Reorder 5%','Reorder 20%','Replace 5%','Replace 20%','Both 10%'];cols=[gray,green,blue,gold,orange,purple];marks=['o','s','^','v','D','x'];seed='metadata.seed' if 'metadata.seed' in d else 'param.seed';assert seed in d
fig,axs=plt.subplots(1,3,figsize=(7.1,2.65),layout='constrained',gridspec_kw={'width_ratios':[1.1,1,1]});qq=d[d['param.consensus_cutoff_ms']==250].groupby('param.consensus_divergence')[['execution.reused_results','execution.replayed_transactions','execution.missing_predictions']].mean().loc[divs]/512*100;bottom=np.zeros(6)
for col,color,lab in zip(qq.columns,[green,orange,gray],['Reused','Replayed','Missing']):axs[0].bar(range(6),qq[col],bottom=bottom,color=color,label=lab);bottom+=qq[col].values
axs[0].set(xticks=range(6),xticklabels=['ID','R5','R20','T5','T20','TR10'],title='(a) Reuse at 250 ms',ylabel='Canonical transactions (%)',ylim=(0,120));axs[0].tick_params(axis='x',rotation=25);axs[0].legend(frameon=False,ncol=3,fontsize=6.2,handlelength=.8,columnspacing=.6);style(axs[0])
for ax,cont,letter in zip(axs[1:],['25pct','75pct'],['b','c']):
 for k,l,col,m in zip(divs,dl,cols,marks):
  q=d[(d['param.contention']==cont)&(d['param.consensus_divergence']==k)].pivot(index='param.consensus_cutoff_ms',columns=seed,values='derived.validation_latency_speedup');err(ax,q.index,q.to_numpy(),color=col,marker=m,label=l)
 ax.set_xscale('log');ax.set_yscale('log');ax.set_xticks([25,100,500]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.set(title=f'({letter}) {cont[:-3]}% contention',xlabel='Cutoff (ms)',ylabel='Validation-latency speedup');base(ax)
axs[2].legend(frameon=False,fontsize=6,loc='upper left');save(fig,'final-divergence')
# Compact main-paper variants; full two-/three-panel versions remain in the supplement.
fig,ax=plt.subplots(figsize=(3.34,2.0),layout='constrained')
for l,col,m in zip([1,24,384],[gray,orange,blue],['s','^','o']):
 dd=[f'conflictlab-lanes-{l}-work-{w}' for w in works];xx=np.median(matrix(z,'serial_ms','contract-reuse',4,dd),axis=1)*1000/7680
 for mode,ls in [('symbolic','-'),('no-feedback','--')]:err(ax,xx,ratio(z,mode,4,dd),color=col,marker=m,linestyle=ls,markerfacecolor=col if mode=='symbolic' else 'white',label=f'{l} lane'+('' if l==1 else 's') if mode=='symbolic' else None)
base(ax);ax.set(ylabel='Speedup over SpecPool',ylim=(0,4.0),xlabel='Median serial cost per tx (µs)');ax.set_xscale('log');ax.set_xticks([200,400,800,1600]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.legend(frameon=False,loc='center right',fontsize=6.7);ax.text(.03,.97,'Solid: BEACON\nDashed: no feedback',transform=ax.transAxes,va='top',fontsize=6.8);save(fig,'final-complexity-compact')
fig,ax=plt.subplots(figsize=(3.34,1.92),layout='constrained');bottom=np.zeros(6)
for col,color,lab in zip(qq.columns,[green,orange,gray],['Reused','Replayed','Missing']):ax.bar(range(6),qq[col],bottom=bottom,color=color,label=lab);bottom+=qq[col].values
ax.set(xticks=range(6),xticklabels=['ID','R5','R20','T5','T20','TR10'],ylabel='Canonical transactions (%)',ylim=(0,116));ax.legend(frameon=False,ncol=3,fontsize=7,handlelength=1,columnspacing=.8);style(ax);save(fig,'final-divergence-compact')
# Supporting figures, separated from the recommended main-paper layout.
g=flat('granularity');g=g[g['metadata.mode']=='probability-only'];v=g.groupby('param.symbolic_granularity')[['derived.prediction_precision','derived.prediction_recall']].mean().loc[['profile','resource','fine']]*100
h=csv('controls','pairs-samples.csv');h=h[h['mode']=='no-feedback'];hv=h.groupby('dataset')[['history_precision_warm','schedule_precision','history_hit_fraction_warm']].mean().loc[ds]*100
raw=pd.read_json(ar['controls'].extractfile('records-compact.jsonl'),lines=True);warm=raw[(raw.source.str.startswith('pairs/'))&(raw.middleware_planner=='no-feedback')&(raw.block_number>1)];sums=warm.groupby('dataset')[['schedule_tp','schedule_fp']].sum();hv['schedule_precision']=100*sums.schedule_tp/(sums.schedule_tp+sums.schedule_fp).replace(0,np.nan)
fig,axs=plt.subplots(1,2,figsize=(7.1,2.4),layout='constrained');xx=np.arange(3)
axs[0].bar(xx-.18,v.iloc[:,0],.36,color=blue,label='Precision');axs[0].bar(xx+.18,v.iloc[:,1],.36,color=green,label='Recall');axs[0].set(xticks=xx,xticklabels=['Profile','Resource','Fine'],title='(a) Symbolic granularity (Rust)',ylabel='Mean metric (%)',ylim=(0,120));axs[0].legend(frameon=False,ncol=2)
for j,(metric,col,lab) in enumerate(zip(hv.columns,[gray,blue,orange],['History precision','Symbolic precision','History hit rate'])):
 vals=hv[metric].values;pos=x+(j-1)*.25;axs[1].bar(pos,np.nan_to_num(vals),.25,color=col,label=lab)
 for i,vv in enumerate(vals):
  if np.isnan(vv):axs[1].text(pos[i],2,'N/A',rotation=90,ha='center',va='bottom',fontsize=6)
axs[1].set(xticks=x,xticklabels=names,title='(b) Warm previous-block history',ylabel='Pair precision / hit rate (%)',ylim=(0,120));axs[1].legend(frameon=False,fontsize=6.5);[style(ax) for ax in axs];save(fig,'supp-history-granularity')
k=flat('compaction');z2=k.groupby(['param.transactions','param.acg.compact_equivalence_groups'])[['scheduling.materialized_candidate_edges','planning.total_nanos']].mean();fig,axs=plt.subplots(1,2,figsize=(5.9,2.25),layout='constrained')
for val,col,m,l in [(False,gray,'s','Uncompacted'),(True,blue,'o','Compacted')]:
 q=z2.xs(val,level=1);axs[0].plot(q.index,q.iloc[:,0],marker=m,color=col,label=l);axs[1].plot(q.index,q.iloc[:,1]/1e6,marker=m,color=col)
for ax in axs:ax.set_xscale('log',base=2);ax.set_yscale('log');ax.set_xticks([32,64,128,256,512]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.set_xlabel('Transactions');style(ax)
axs[0].set(title='(a) Physical candidate edges',ylabel='Mean materialized edges');axs[1].set(title='(b) Planning time',ylabel='Mean planning (ms)');axs[0].legend(frameon=False);save(fig,'supp-compaction')
r=flat('recovery');r=r[(r['param.prediction_fault_mode']=='hidden-key')&(r['metadata.mode']=='cost-aware')];fig,axs=plt.subplots(1,2,figsize=(6.1,2.35),layout='constrained')
for bps,col,m in [(100,green,'o'),(500,blue,'s'),(1000,orange,'^')]:
 q=r[r['param.prediction_fault_rate_bps']==bps].groupby('param.postchange_warmup_blocks')[['derived.prediction_recall','execution.replayed_transactions']].mean();axs[0].plot(q.index,100*q.iloc[:,0],marker=m,color=col,label=f'{bps/100:g}% fault');axs[1].plot(q.index,q.iloc[:,1],marker=m,color=col)
axs[0].set(title='(a) Candidate recall',ylabel='Mean recall (%)',ylim=(75,103));axs[1].set(title='(b) Canonical replay',ylabel='Mean re-executions');axs[0].legend(frameon=False);[ax.set(xlabel='Post-change warmup blocks',xticks=[0,1,4,8]) for ax in axs];[style(ax) for ax in axs];save(fig,'supp-recovery')
a=flat('adaptation');a['regime']=np.select([a['param.complexity']=='high',a['param.complexity']=='low',a['param.contention']=='10pct'],['Cheap to costly','Costly to cheap','High to low contention'],'Low to high contention');q=a.groupby(['regime','param.acg.serial_bypass_enabled'])[['derived.total_work_speedup','derived.validation_latency_speedup']].mean();reg=['Cheap to costly','Costly to cheap','High to low contention','Low to high contention'];fig,axs=plt.subplots(1,2,figsize=(6.4,2.5),layout='constrained')
for i,(v,col,l) in enumerate([(False,gray,'Bypass off'),(True,blue,'Bypass on')]):
 f=q.xs(v,level=1).loc[reg]
 for ax,k in zip(axs,f.columns):ax.bar(np.arange(4)+(i-.5)*.36,f[k],.35,color=col,label=l)
for ax in axs:ax.set_xticks(range(4),['Cheap→costly','Costly→cheap','High→low','Low→high'],rotation=30,ha='right');base(ax)
axs[0].set(title='(a) Total-work speedup',ylabel='Mean speedup over serial');axs[1].set(title='(b) Validation-latency speedup',ylabel='Mean speedup over serial');axs[0].legend(frameon=False);save(fig,'supp-adaptation')
