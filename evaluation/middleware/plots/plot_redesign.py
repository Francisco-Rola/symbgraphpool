#!/usr/bin/env python3
"""Plot the review-driven campaign. No archived trace data are mixed with native runs."""
import argparse
import io
import re
import tarfile
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import ScalarFormatter, NullFormatter

MODES = ['serial-reference','blockstm','ariafb','vegeta','contract-reuse','symbolic']
LABELS = dict(zip(MODES,['Serial','BlockSTM','AriaFB','Vegeta','SpecPool','BEACON']))
COLORS = dict(zip(MODES,['#555555','#999999','#CC79A7','#D55E00','#009E73','#0072B2']))
MARKERS = dict(zip(MODES,['x','s','v','^','D','o']))
LINESTYLES = dict(zip(MODES,[':',':','-.','--','--','-']))
CL = [f'conflictlab-lanes-{n}' for n in [384,96,24,6,1]]
MW = [f'miniwarehouse-hot-{n}' for n in [0,2500,5000,7500,9000,9900]]
DIVS = ['identical','reorder-5pct','reorder-20pct','tail-5pct','tail-20pct','tail-reorder-10pct']
DIV_LABELS = ['Identical','Reverse 5%','Reverse 20%','Replace 5%','Replace 20%','Both 10%']


def load_archive(path):
    stages={}
    with tarfile.open(path) as outer:
        for member in outer:
            match=re.search(r'-(contention|ceiling|controls|complexity|scalability|native-profile|native-resource|native-fine|granularity|divergence|recovery|compaction|verify)-compact\.tar\.gz$',member.name)
            if member.isfile() and match:
                key=match.group(1)
                if key in stages: raise ValueError(f'Duplicate stage {key}')
                stages[key]=tarfile.open(fileobj=io.BytesIO(outer.extractfile(member).read()),mode='r:gz')
    return stages


def configure():
    plt.rcParams.update({'font.family':'DejaVu Serif','font.size':8.5,'axes.labelsize':8.5,'axes.titlesize':8.5,
        'legend.fontsize':7.4,'xtick.labelsize':8,'ytick.labelsize':8,'pdf.fonttype':42,'ps.fonttype':42,
        'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.65,'lines.linewidth':1.4,
        'lines.markersize':3.5,'errorbar.capsize':2,'axes.axisbelow':True})


class Plots:
    def __init__(self, stages, out, samples):
        self.stages=stages;self.out=out;self.samples=samples
        self.out.mkdir(parents=True,exist_ok=True)
    def csv(self, stage, name):
        return pd.read_csv(self.stages[stage].extractfile(name))
    def raw(self, stage):
        return pd.read_json(self.stages[stage].extractfile('records-compact.jsonl'),lines=True)
    def flat(self, stage):
        return self.csv(stage,'aggregate/records-flat.csv')
    def stats(self, v):
        v=np.asarray(v,float)
        if v.ndim!=2 or v.shape[1]!=self.samples or not np.isfinite(v).all():
            raise ValueError(f'Incomplete or non-finite observations {v.shape}; expected {self.samples} samples')
        med=np.median(v,axis=1);return med,np.stack([med-v.min(1),v.max(1)-med])
    def matrix(self, df, metric, mode, datasets, workers=4):
        q=df[(df['mode']==mode)&(df.workers==workers)].pivot(index='dataset',columns='sample',values=metric).reindex(datasets)
        self.stats(q.values);return q
    def err(self,ax,x,v,**kwargs):
        med,rng=self.stats(v);return ax.errorbar(x,med,yerr=rng,**kwargs)
    def save(self,fig,name):
        for ext in ('pdf','png'):fig.savefig(self.out/f'{name}.{ext}',bbox_inches='tight',pad_inches=.035,dpi=240)
        plt.close(fig)
    @staticmethod
    def line_style(mode):
        return dict(color=COLORS[mode],marker=MARKERS[mode],linestyle=LINESTYLES[mode],label=LABELS[mode])
    @staticmethod
    def mode_rows(raw):
        raw=raw[raw.source.str.startswith('timing/')].copy()
        if not raw.serial_equivalent.eq(True).all(): raise ValueError('Non-serial-equivalent record')
        raw['mode']=raw.source.str.split('/').str[2]
        if raw.duplicated(['dataset','mode','workers','sample','block_number']).any(): raise ValueError('Duplicate blocks')
        return raw
    def native_samples(self,stage):
        raw=self.mode_rows(self.raw(stage))
        rows=[]
        for (dataset,mode,w,sample),q in raw.groupby(['dataset','mode','workers','sample']):
            if len(q)!=20 or set(q.block_number)!=set(range(1,21)) or not q.transactions.eq(384).all(): raise ValueError('Unexpected block design')
            def v(name): return q[name].fillna(0).to_numpy(float) if name in q else np.zeros(len(q))
            P=v('pre_consensus_nanos');R=v('post_consensus_nanos');S=v('historical_serial_nanos');F=v('symb_feedback_build_nanos')+v('symb_rust_feedback_nanos')
            T=v('strategy_total_nanos')
            if min(S)<=0 or min(T)<=0 or min(R)<=0:raise ValueError('Invalid timing')
            row=dict(dataset=dataset,mode=mode,workers=w,sample=sample,serial_ms=S.sum()/1e6,total_ms=T.sum()/1e6,
                pre_ms=P.sum()/1e6,post_ms=R.sum()/1e6,feedback_ms=F.sum()/1e6,post_speedup=S.sum()/R.sum(),
                total_speedup=S.sum()/T.sum(),replays=v('reexecutions').sum(),transactions=q.transactions.sum())
            for C in [0,25,50,100,150,250,300,500,750,1000]:
                tail=R+np.maximum(0,P-C*1e6)
                row[f'tail_x_{C}']=S.sum()/tail.sum();row[f'tail_feedback_x_{C}']=S.sum()/(tail+F).sum()
                row[f'covered_{C}']=100*np.mean(P<=C*1e6)
            for a in [.25,.5,1.]:
                row[f'normalized_tail_pct_{a:g}']=100*(R+F+np.maximum(0,P-a*S)).sum()/S.sum()
            rows.append(row)
        df=pd.DataFrame(rows);df.to_csv(self.out/f'{stage}-per-sample.csv',index=False)
        return df,raw
    def contention(self, warehouse_window):
        d,r=self.native_samples('contention')
        # Shared canonical reference, for all six systems. Charge BEACON feedback conservatively.
        fig,axs=plt.subplots(1,2,figsize=(7.1,2.25),layout='constrained')
        for ax,ds,labels,window,title in [(axs[0],MW,['0','25','50','75','90','99'],warehouse_window,'(a) MiniWarehouse'),(axs[1],CL,['384','96','24','6','1'],300,'(b) ConflictLab')]:
            for m in MODES:self.err(ax,np.arange(len(ds)),self.matrix(d,f'tail_feedback_x_{window}',m,ds).values,**self.line_style(m))
            ax.set(xticks=range(len(ds)),xticklabels=labels,title=f'{title}, C = {window} ms',xlabel='Hot warehouse accesses (%)' if ax is axs[0] else 'Independent lanes',ylabel='Tail speedup (×)' if ax is axs[0] else None,yscale='log')
            ax.axhline(1,color='#333333',ls=':',lw=.7);ax.grid(axis='y',alpha=.2);ax.yaxis.set_minor_formatter(NullFormatter())
        axs[1].legend(frameon=False,loc='lower center',bbox_to_anchor=(-.05,1.16),ncol=6,handlelength=1.4,columnspacing=.8)
        self.save(fig,'original-contention')
        # Separate elapsed view: unlike Tail it still distinguishes two reuse systems after overlap saturates.
        fig,axs=plt.subplots(1,2,figsize=(7.1,2.1),layout='constrained')
        for ax,ds,labels,title in [(axs[0],MW,['0','25','50','75','90','99'],'(a) MiniWarehouse'),(axs[1],CL,['384','96','24','6','1'],'(b) ConflictLab')]:
            for m in MODES:self.err(ax,range(len(ds)),self.matrix(d,'total_speedup',m,ds).values,**self.line_style(m))
            ax.set(xticks=range(len(ds)),xticklabels=labels,title=title,xlabel='Hot warehouse accesses (%)' if ax is axs[0] else 'Independent lanes',ylabel='Elapsed speedup (×)' if ax is axs[0] else None);ax.grid(axis='y',alpha=.2);ax.axhline(1,ls=':',color='#333333',lw=.7)
        axs[1].legend(frameon=False,loc='lower center',bbox_to_anchor=(-.05,1.16),ncol=6,handlelength=1.4,columnspacing=.8);self.save(fig,'contention-total')
        # Phase costs add exactly: validation and replay are subsets of reconciliation.
        q=r[(r.workers==4)&r['mode'].isin(['contract-reuse','symbolic'])].copy()
        def field(name):return q[name].fillna(0) if name in q else 0
        q['Planning']=field('symb_plan_nanos');q['Execution']=field('symb_preexecution_nanos');q['Validation']=field('symb_validation_nanos');q['Replay']=field('symb_replay_execution_nanos');q['Reconcile other']=field('symb_reconciliation_nanos')-q.Validation-q.Replay;q['Feedback']=field('symb_feedback_build_nanos')+field('symb_rust_feedback_nanos')
        phases=['Planning','Execution','Validation','Replay','Reconcile other','Feedback'];q['Other']=q.strategy_total_nanos-q[phases].sum(axis=1);phases+=['Other']
        if (q[phases]<0).any().any():raise ValueError('Overlapping phase accounting')
        means=q.groupby(['dataset','mode'])[phases].mean()/1e6;means.to_csv(self.out/'phase-means.csv')
        ds=[CL[-1],CL[2],CL[0],MW[0],MW[-2]];labels=['CL-1','CL-24','CL-384','MW-U','MW-H'];fig,ax=plt.subplots(figsize=(3.32,2.2),layout='constrained')
        for j,m in enumerate(['contract-reuse','symbolic']):
            a=means.loc[[(x,m) for x in ds]];bottom=np.zeros(len(ds));xx=np.arange(len(ds))+(j-.5)*.37
            for phase,col in zip(phases,['#D55E00','#0072B2','#56B4E9','#E69F00','#009E73','#777777','#BBBBBB']):
                ax.bar(xx,a[phase],.34,bottom=bottom,color=col,label=phase if j==0 else None,edgecolor='white',linewidth=.25);bottom+=a[phase].values
            for x in xx:ax.text(x,-.025,'S' if j==0 else 'B',transform=ax.get_xaxis_transform(),ha='center',va='top',fontsize=7)
        ax.set(xticks=range(len(ds)),xticklabels=labels,ylabel='Elapsed time (ms/block)');ax.tick_params(axis='x',pad=10,length=0);ax.legend(loc='lower center',bbox_to_anchor=(.5,1),ncol=3,frameon=False,fontsize=6.8,handlelength=1,columnspacing=.7);ax.grid(axis='y',alpha=.2);self.save(fig,'phases')
        # Absolute and normalized windows available without another execution run.
        windows=[0,25,50,100,150,250,300,500,750,1000]
        fig,axs=plt.subplots(1,2,figsize=(7.1,2.0),layout='constrained')
        for ax,ds in zip(axs,[CL[2],MW[0]]):
            for m in ['contract-reuse','symbolic']:
                a=d[(d.dataset==ds)&(d['mode']==m)&(d.workers==4)].sort_values('sample')
                v=np.stack([a[f'tail_feedback_x_{w}'].values for w in windows]);self.err(ax,windows,v,**self.line_style(m))
            ax.set(xlabel='Ordering window (ms)',ylabel='Tail speedup (×)',title='CL-24' if ds==CL[2] else 'MW-U',yscale='log');ax.axvspan(250,300,color='#CCCCCC',alpha=.3);ax.grid(axis='y',alpha=.2);ax.yaxis.set_minor_formatter(NullFormatter())
        axs[1].legend(frameon=False);self.save(fig,'window-native')
        d[d.dataset.isin([CL[2],MW[0],MW[-2]])].to_csv(self.out/'window-per-sample.csv',index=False)
        diag=self.csv('contention','pairs-samples.csv');diag.to_csv(self.out/'ordering-prediction-samples.csv',index=False)
    def ceiling(self):
        d,_=self.native_samples('ceiling');fig,ax=plt.subplots(figsize=(3.32,1.95),layout='constrained')
        for m in MODES:
            q=d[d['mode']==m].pivot(index='workers',columns='sample',values='post_ms');v=q.loc[1].values/q.values;self.err(ax,q.index,v,**self.line_style(m))
        # BEACON pre-execution ceiling, separately from post-order latency.
        q=d[d['mode']=='symbolic'].pivot(index='workers',columns='sample',values='pre_ms');self.err(ax,q.index,q.loc[1].values/q.values,color='#0072B2',marker='P',ls=':',label='BEACON pre')
        ax.set(xlabel='Workers',ylabel='Speedup over 1 worker (×)',xticks=q.index);ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1),ncol=3,fontsize=6.9);self.save(fig,'ceiling')
    def complexity(self):
        z=self.csv('complexity','timing-samples.csv');fig,ax=plt.subplots(figsize=(3.32,1.7),layout='constrained')
        for lane,col,marker in [(1,'#777777','s'),(24,'#D55E00','^'),(384,'#0072B2','o')]:
            ds=[f'conflictlab-lanes-{lane}-work-{w}' for w in [1,32768,131072,524288,786432]];base=self.matrix(z,'total_ms','contract-reuse',ds);b=self.matrix(z,'total_ms','symbolic',ds);cost=np.median(self.matrix(z,'serial_ms','contract-reuse',ds),axis=1)*1000/7680
            self.err(ax,cost,base.values/b.values,color=col,marker=marker,label=f'{lane} lane'+('' if lane==1 else 's'))
        ax.set(xlabel='Serial cost per transaction (µs)',ylabel='Speedup over SpecPool (×)',ylim=(0,None));ax.axhline(1,ls=':',color='#555555',lw=.7);ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1),ncol=3);self.save(fig,'compact-complexity')
    def scalability(self):
        d=self.csv('scalability','planning-samples.csv');d.to_csv(self.out/'planning-all-sizes.csv',index=False)
        if not d.status.eq('ok').all(): raise ValueError('Planning probe failure: retain archive, inspect before plotting')
        q=d[d.probe=='graph-diagnostic']; required=['indexed_relationships','indexed_large_relationships','scalar_small_or_invalid','scalar_history_or_disabled']
        if any(c not in q or q[c].isna().any() for c in required):raise ValueError('Missing indexed-path counters; rebuild the FFI')
        large=q[(q.workload=='mw-uniform')&(q.n>=2048)]
        if large.empty or not (large.indexed_large_relationships>0).any():raise ValueError('Large warehouse relationships did not exercise tiled indexing')
        for probe,name in [('graph-plain','scaling-current'),('full-plan','scaling-full-plan')]:
            fig,ax=plt.subplots(figsize=(3.32,1.95),layout='constrained')
            for w,label,col,marker in [('cl-serial','CL-1','#777777','s'),('cl-24','CL-24','#009E73','^'),('cl-independent','CL-indep.','#0072B2','o'),('mw-uniform','MW-U','#D55E00','D'),('mw-hot','MW-H','#CC79A7','v')]:
                a=d[(d.workload==w)&(d.probe==probe)].pivot(index='n',columns='sample',values='plan_wall_nanos');self.err(ax,a.index,a.values/1e6,color=col,marker=marker,label=label)
            ax.set(xscale='log',yscale='log',xlabel='Candidate transactions',ylabel='Planning time (ms)');ax.set_xticks([32,128,384,1024,2048,6144] if probe=='graph-plain' or d[d.probe==probe].n.max()>1024 else [32,128,384,1024]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.xaxis.set_minor_formatter(NullFormatter());ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,ncol=2,fontsize=7.2);self.save(fig,name)
    def granularity(self):
        rows=[]
        for level in ['profile','resource','fine']:
            q=self.csv('native-'+level,'pairs-samples.csv');q=q[q['mode']=='no-feedback'];
            for dataset,group in q.groupby('dataset'):
                if len(group)!=self.samples or group[['candidate_tp','candidate_fp','candidate_fn']].isna().any().any():raise ValueError('Missing candidate accuracy diagnostics')
                tp,fp,fn=group[['candidate_tp','candidate_fp','candidate_fn']].sum();rows.append(dict(dataset=dataset,level=level,tp=tp,fp=fp,fn=fn,precision=100*tp/(tp+fp) if tp+fp else np.nan,recall=100*tp/(tp+fn) if tp+fn else np.nan))
        d=pd.DataFrame(rows);d.to_csv(self.out/'native-granularity.csv',index=False)
        # Macro-average on the same defined workload set at every level; empty conflict sets remain N/A in CSV.
        levels=['profile','resource','fine'];fig,ax=plt.subplots(figsize=(3.32,1.6),layout='constrained');x=np.arange(3)
        for j,(metric,col,label) in enumerate([('precision','#0072B2','Precision'),('recall','#009E73','Recall')]):
            a=d.pivot(index='dataset',columns='level',values=metric).reindex(columns=levels).dropna();
            if a.empty:raise ValueError('No common defined workloads')
            print(metric,'macro average workloads:',','.join(a.index));b=ax.bar(x+(j-.5)*.33,a.mean().values,.31,color=col,label=label);ax.bar_label(b,fmt='%.1f',padding=2,fontsize=7)
        ax.set(xticks=x,xticklabels=['Entrypoint','Storage object','Key'],ylabel='Accuracy (%)',ylim=(0,119),yticks=[0,50,100]);ax.legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1),ncol=2);ax.grid(axis='y',alpha=.2);self.save(fig,'granularity')
    def divergence(self):
        f=self.flat('divergence');assert f['correctness.serial_equivalent'].astype(str).str.lower().isin(['true','1']).all()
        if 'param.divergence_measured_only' not in f or not f['param.divergence_measured_only'].astype(str).str.lower().eq('true').all():raise ValueError('Not a common-history experiment')
        if not f['param.consensus_cutoff_ms'].isin([25,50,100,250,300,500]).all():raise ValueError('Unexpected cutoff')
        f['reuse_pct']=100*f['execution.reused_results']/f['execution.decided_transactions'];f['ready_pct']=100*f['consensus.receipts_ready_by_cutoff']/f['consensus.candidate_transactions'];f['tail_ms']=f['consensus.post_consensus_nanos']/1e6
        f.to_csv(self.out/'divergence-per-sample.csv',index=False)
        fig,axs=plt.subplots(1,3,figsize=(7.1,2.0),gridspec_kw={'width_ratios':[1.4,1,1]},layout='constrained');ax=axs[0];y=np.arange(6)
        for j,(contention,col) in enumerate([('25pct','#0072B2'),('75pct','#D55E00')]):
            a=f[(f['param.consensus_cutoff_ms']==250)&(f['param.contention']==contention)].pivot(index='param.consensus_divergence',columns='metadata.seed',values='reuse_pct').reindex(DIVS);med,e=self.stats(a.values);ax.barh(y+(j-.5)*.34,med,.30,color=col,label=contention[:-3]+'%',hatch='' if j==0 else '///',edgecolor='#333333',linewidth=.25);ax.errorbar(med,y+(j-.5)*.34,xerr=e,fmt='none',ecolor='#333333',elinewidth=.65,capsize=1.7)
        ax.set(yticks=y,yticklabels=DIV_LABELS,xlabel='Reuse (%)',xlim=(0,104),xticks=[0,50,100],title='(a) Reuse at 250 ms');ax.invert_yaxis();ax.legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1.03),ncol=2);ax.grid(axis='x',alpha=.2)
        for ax,cont,letter in zip(axs[1:],['25pct','75pct'],['b','c']):
            for mode,col,marker,label in [('identical','#0072B2','o','Identical'),('reorder-20pct','#D55E00','^','Reverse 20%'),('tail-20pct','#009E73','s','Replace 20%')]:
                a=f[(f['param.contention']==cont)&(f['param.consensus_divergence']==mode)].pivot(index='param.consensus_cutoff_ms',columns='metadata.seed',values='derived.throughput_speedup');self.err(ax,a.index,a.values,color=col,marker=marker,label=label)
            ax.axhline(1,color='#777777',ls=':',lw=.7);ax.set(xlabel='Cutoff (ms)',title=f'({letter}) {cont[:-3]}% contention',xticks=[25,100,250,500]);ax.tick_params(axis='x',labelsize=7);ax.grid(axis='y',alpha=.2)
        axs[1].set_ylabel('Modeled throughput (×)');axs[2].legend(frameon=False,loc='lower center',bbox_to_anchor=(-.05,1.03),ncol=3,handlelength=1.1,columnspacing=.7,fontsize=7);self.save(fig,'divergence-reuse-performance')
    def supporting(self):
        c=self.csv('controls','timing-samples.csv');rows=[]
        for ds in CL+ [MW[0],MW[-2]]:
            base=self.matrix(c,'total_ms','contract-reuse',[ds]).values
            for m in ['serial-reuse','no-prediction','concrete-discovery','no-feedback','symbolic']:
                q=c[(c.dataset==ds)&(c['mode']==m)&(c.workers==4)];v=base/self.matrix(c,'total_ms',m,[ds]).values
                rows.append(dict(dataset=ds,mode=m,median_speedup=np.median(v),mean_speedup=np.mean(v),min_speedup=np.min(v),max_speedup=np.max(v),replay_pct=100*q.replays.sum()/q.transactions.sum()))
        pd.DataFrame(rows).to_csv(self.out/'acquisition-table.csv',index=False)
        for stage in ['recovery','granularity','compaction']:
            self.flat(stage).to_csv(self.out/f'{stage}-all.csv',index=False)
        # Persistent fault experiment: measured-block replay fraction, not a time series from a single run.
        r=self.flat('recovery');fig,ax=plt.subplots(figsize=(3.32,1.7),layout='constrained')
        for cont,col in [('25pct','#0072B2'),('75pct','#D55E00')]:
            for m,ls,marker in [('static','--','s'),('cost-aware','-','o')]:
                q=r[(r['param.contention']==cont)&(r['metadata.mode']==m)].copy();q['replay_pct']=100*q['execution.replayed_transactions']/q['execution.decided_transactions'];a=q.pivot(index='param.postchange_warmup_blocks',columns='metadata.seed',values='replay_pct');self.err(ax,a.index,a.values,color=col,ls=ls,marker=marker,label=cont[:-3]+'% '+('frozen' if m=='static' else 'adaptive'))
        ax.set(xlabel='Prior faulted blocks',ylabel='Replayed (%)');ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,ncol=2,loc='lower center',bbox_to_anchor=(.5,1));self.save(fig,'persistent-recovery')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--samples',type=int,default=5);p.add_argument('--warehouse-window-ms',type=int,choices=[250,300,500],default=300);a=p.parse_args();configure()
    stages=load_archive(a.archive);needed={'contention','ceiling','controls','complexity','scalability','native-profile','native-resource','native-fine','granularity','divergence','recovery','compaction','verify'}
    if needed-stages.keys():raise ValueError(f'Missing stages: {sorted(needed-stages.keys())}')
    p=Plots(stages,a.out,a.samples);p.contention(a.warehouse_window_ms);p.ceiling();p.complexity();p.scalability();p.granularity();p.divergence();p.supporting();print(f'Plots and data in {a.out}; trace figures intentionally untouched')
if __name__=='__main__':main()
