#!/usr/bin/env python3
"""Plot the review-driven campaign. No archived trace data are mixed with native runs."""
import argparse
import io
import json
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
WINDOWS = list(range(0,301,25)) + [500,750,1000]
# All times are elapsed nanoseconds. Legacy next-window accounting is projected;
# between_blocks uses the measured duration of feedback after canonical commit.
def tail_models(P,R,F,C,pre_build=None,after_commit=None):
    P,R,F=np.asarray(P,float),np.asarray(R,float),np.asarray(F,float)
    C=np.asarray(C,float)
    if np.any(F<0): raise ValueError('Negative feedback')
    if pre_build is None:
        # Legacy archive has no split; placing all feedback after reconciliation is a conservative bound.
        pre_build=np.zeros_like(F)
    pre_build=np.asarray(pre_build,float)
    if np.any(pre_build<0) or np.any(pre_build>F): raise ValueError('Invalid feedback split')
    prior=np.r_[0.,F[:-1]]  # one feedback update per preceding block; reset for every independent sample
    base=R+np.maximum(0,P-C)
    models={'sync':R+F-pre_build+np.maximum(0,P-(C-pre_build)),
            'conservative':base+F,
            'offpath':base,
            'next_budget':R+np.maximum(0,P-(C-prior))}
    if after_commit is not None:
        after_commit=np.asarray(after_commit,float)
        if after_commit.shape!=F.shape or np.any(~np.isfinite(after_commit)) or np.any(after_commit<F):
            raise ValueError('Invalid between-block feedback duration')
        # No measured independent candidate-selection time in this evaluator.
        # Charge the entire previous update against the next window, not P.
        models['between_blocks']=R+np.maximum(0,P-(C-np.r_[0.,after_commit[:-1]]))
    return models

TAIL_LABELS={'sync':'Synchronous','conservative':'All feedback after ordering','offpath':'Feedback off path (projected)','next_budget':'Next-window budget (projected)','between_blocks':'Between-block feedback (modeled tail)'}


def load_archive(path):
    stages={}
    with tarfile.open(path) as outer:
        for member in outer:
            match=re.search(r'-(contention|ceiling|controls|complexity|scalability|native-profile|native-resource|native-fine|granularity|verify-divergence|divergence|recovery|compaction|verify)-compact\.tar\.gz$',member.name)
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
            q=q.sort_values('block_number')
            if len(q)!=20 or set(q.block_number)!=set(range(1,21)) or not q.transactions.eq(384).all(): raise ValueError('Unexpected block design')
            def v(name): return q[name].fillna(0).to_numpy(float) if name in q else np.zeros(len(q))
            P=v('pre_consensus_nanos');R=v('post_consensus_nanos');S=v('historical_serial_nanos');F=v('symb_feedback_build_nanos')+v('symb_rust_feedback_nanos')
            T=v('strategy_total_nanos')
            if min(S)<=0 or min(T)<=0 or min(R)<=0:raise ValueError('Invalid timing')
            row=dict(dataset=dataset,mode=mode,workers=w,sample=sample,serial_ms=S.sum()/1e6,total_ms=T.sum()/1e6,
                pre_ms=P.sum()/1e6,post_ms=R.sum()/1e6,feedback_ms=F.sum()/1e6,post_speedup=S.sum()/R.sum(),
                total_speedup=S.sum()/T.sum(),replays=v('reexecutions').sum(),transactions=q.transactions.sum())
            split_available=all(name in q and q[name].notna().all() for name in ['symb_feedback_pre_build_nanos','symb_feedback_post_build_nanos'])
            # Non-feedback baselines have no split fields and zero F. Old BEACON archives lack the split.
            if split_available:
                Fpre=v('symb_feedback_pre_build_nanos'); Fpost=v('symb_feedback_post_build_nanos')+v('symb_rust_feedback_nanos')
                if not np.allclose(Fpre+Fpost,F,rtol=0,atol=0): raise ValueError('Feedback timers do not reconcile')
            else: Fpre=None
            deferred=q['symb_feedback_after_commit'].fillna(False).astype(bool).to_numpy() if 'symb_feedback_after_commit' in q else np.zeros(len(q),dtype=bool)
            if deferred.any() and not deferred.all(): raise ValueError('Mixed feedback lifecycle within a sample')
            if deferred.any():
                for name in ['symb_feedback_after_commit_nanos','symb_precommit_wall_nanos','symb_commit_nanos']:
                    if name not in q or q[name].isna().any(): raise ValueError('Missing post-commit timing: '+name)
                after=v('symb_feedback_after_commit_nanos')
                if np.any(after<=0) or np.any(v('symb_precommit_wall_nanos')+after!=T): raise ValueError('Post-commit elapsed accounting mismatch')
                if Fpre is None: raise ValueError('Missing feedback phase split')
            else:
                # Non-feedback controls use a zero delay; synchronous BEACON is
                # never silently treated as a measured between-block executor.
                after=np.zeros_like(F) if not np.any(F) else None
            row['feedback_after_commit']=bool(deferred.all())
            row['after_commit_feedback_ms']=after.sum()/1e6 if after is not None else np.nan
            row['feedback_split_measured']=bool(split_available or not np.any(F))
            row['pre_feedback_ms']=float(np.sum(Fpre)/1e6) if Fpre is not None else (0. if not np.any(F) else np.nan)
            row['post_feedback_ms']=float(np.sum(F-Fpre)/1e6) if Fpre is not None else (0. if not np.any(F) else np.nan)
            for C in WINDOWS:
                models=tail_models(P,R,F,C*1e6,Fpre,after)
                for name,tail in models.items():
                    row[f'tail_{name}_x_{C}']=S.sum()/tail.sum()
                    row[f'tail_{name}_pct_{C}']=100*tail.sum()/S.sum()
                row[f'tail_x_{C}']=row.get(f'tail_between_blocks_x_{C}',row[f'tail_offpath_x_{C}'])
                row[f'tail_feedback_x_{C}']=row[f'tail_conservative_x_{C}']
                row[f'covered_{C}']=100*np.mean(P<=C*1e6)
                if after is not None: row[f'covered_between_blocks_{C}']=100*np.mean(P+np.r_[0.,after[:-1]]<=C*1e6)
            for a in np.arange(0,1.51,.125):
                for name,tail in tail_models(P,R,F,a*S,Fpre,after).items():
                    row[f'normalized_{name}_pct_{a:g}']=100*tail.sum()/S.sum()
                row[f'normalized_tail_pct_{a:g}']=row.get(f'normalized_between_blocks_pct_{a:g}',row[f'normalized_conservative_pct_{a:g}'])
            rows.append(row)
        df=pd.DataFrame(rows);df.to_csv(self.out/f'{stage}-per-sample.csv',index=False)
        return df,raw
    def contention(self, warehouse_window):
        d,r=self.native_samples('contention')
        # Fig. 6: only Tail. The primary panel never substitutes a hypothetical implementation.
        split_ok=bool(d.feedback_split_measured.all())
        symbolic=d[d['mode']=='symbolic']
        if symbolic.feedback_after_commit.any() and not symbolic.feedback_after_commit.all(): raise ValueError('Mixed synchronous and between-block BEACON samples')
        measured_between=bool(symbolic.feedback_after_commit.all())
        primary='between_blocks' if measured_between else ('sync' if split_ok else 'conservative')
        self.primary_model=primary
        def contention_figure(model,name):
            fig,axs=plt.subplots(1,2,figsize=(7.1,2.55))
            fig.subplots_adjust(left=.085,right=.98,bottom=.21,top=.69,wspace=.28)
            for ax,ds,labels,window,title in [(axs[0],MW,['0','25','50','75','90','99'],warehouse_window,'(a) MiniWarehouse'),(axs[1],CL,['384','96','24','6','1'],300,'(b) ConflictLab')]:
                for m in MODES:self.err(ax,np.arange(len(ds)),self.matrix(d,f'tail_{model}_x_{window}',m,ds).values,**self.line_style(m))
                ax.set(xticks=range(len(ds)),xticklabels=labels,title=f'{title}, C = {window} ms',xlabel='Hot warehouse accesses (%)' if ax is axs[0] else 'Independent lanes',ylabel='Tail speedup (×)' if ax is axs[0] else None,yscale='log')
                ax.axhline(1,color='#333333',ls=':',lw=.7);ax.grid(axis='y',alpha=.2);ax.yaxis.set_minor_formatter(NullFormatter())
            handles,labels=axs[0].get_legend_handles_labels()
            fig.legend(handles,labels,frameon=False,loc='upper center',bbox_to_anchor=(.5,.91),ncol=6,handlelength=1.4,columnspacing=.8)
            fig.text(.5,.98,TAIL_LABELS[model],ha='center',va='top',fontsize=8)
            self.save(fig,name)
        contention_figure(primary,'original-contention')
        contention_figure('conservative','contention-feedback-conservative')
        contention_figure('offpath','contention-feedback-offpath-projected')
        contention_figure('next_budget','contention-feedback-next-window-projected')
        # Side-by-side numerical comparison at 300ms. Models are explicitly named in the CSV.
        summary=[]
        for ds in MW+CL:
            for mode in MODES:
                q=d[(d.dataset==ds)&(d['mode']==mode)&(d.workers==4)]
                for model in ['sync','conservative','offpath','next_budget']+(['between_blocks'] if measured_between else []):
                    v=q[f'tail_{model}_x_300'].values
                    summary.append(dict(dataset=ds,mode=mode,model=model,split_measured=q.feedback_split_measured.all(),median=np.median(v),mean=np.mean(v),minimum=min(v),maximum=max(v)))
        pd.DataFrame(summary).to_csv(self.out/'tail-accounting-300ms.csv',index=False)
        (self.out/'tail-accounting.txt').write_text('Primary: '+primary+'\nSynchronous split measured: '+str(split_ok)+'\nBetween-block lifecycle measured: '+str(measured_between)+'\nAll curves model execution overlap, not live consensus. In the between-block model the preceding measured post-commit feedback reduces the next budget (zero assumed overlap with selection). Off-path and legacy next-window remain projections; synchronous alternatives are counterfactual for deferred samples. All measured feedback remains in elapsed time.\n')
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
        means=q.groupby(['dataset','mode'])[phases].mean()/1e6;means.to_csv(self.out/'phase-means.csv'); phases.remove('Other')
        ds=[CL[-1],CL[2],CL[0],MW[0],MW[-2]];labels=['CL-1','CL-24','CL-384','MW-U','MW-H'];fig,ax=plt.subplots(figsize=(3.32,2.2),layout='constrained')
        for j,m in enumerate(['contract-reuse','symbolic']):
            a=means.loc[[(x,m) for x in ds]];bottom=np.zeros(len(ds));xx=np.arange(len(ds))+(j-.5)*.37
            for phase,col in zip(phases,['#D55E00','#0072B2','#56B4E9','#E69F00','#009E73','#777777']):
                ax.bar(xx,a[phase],.34,bottom=bottom,color=col,label=phase if j==0 else None,edgecolor='white',linewidth=.25);bottom+=a[phase].values
            for x in xx:ax.text(x,-.025,'S' if j==0 else 'B',transform=ax.get_xaxis_transform(),ha='center',va='top',fontsize=7)
        ax.set(xticks=range(len(ds)),xticklabels=labels,ylabel='Elapsed time (ms/block)');ax.tick_params(axis='x',pad=10,length=0);ax.legend(loc='lower center',bbox_to_anchor=(.5,1),ncol=3,frameon=False,fontsize=6.8,handlelength=1,columnspacing=.7);ax.grid(axis='y',alpha=.2);self.save(fig,'phases')
        # Short absolute windows show when preparation finishes and the tail saturates.
        # Linear residual-time scale avoids huge ratios from sub-ms denominators.
        windows=list(range(0,301,25))
        # One axis; colour identifies workload, line style identifies system.
        cases=[(CL[2],'CL-24','#0072B2','o'),(MW[0],'MW-U','#009E73','s'),(MW[-2],'MW-H','#D55E00','^')]
        def window_figure(model,name,normalized=False):
            fig,ax=plt.subplots(figsize=(3.32,2.38),layout='constrained')
            xs=np.arange(0,1.51,.125) if normalized else windows
            for ds,label,col,marker in cases:
                for m,ls in [('contract-reuse','--'),('symbolic','-')]:
                    a=d[(d.dataset==ds)&(d['mode']==m)&(d.workers==4)].sort_values('sample')
                    keys=[f'normalized_{model}_pct_{w:g}' if normalized else f'tail_{model}_pct_{w}' for w in xs]
                    v=np.stack([a[key].values for key in keys]);self.err(ax,xs,v,color=col,marker=marker,linestyle=ls,label=f'{label} / {LABELS[m]}',markevery=2,linewidth=1.2)
            ax.set(xlabel='Ordering window / serial time' if normalized else 'Ordering window (ms)',ylabel='Tail (% of serial time)',ylim=(0,None),xlim=(0,max(xs)))
            ax.set_xticks([0,.25,.5,.75,1,1.25,1.5] if normalized else [0,50,100,150,200,250,300]);ax.grid(axis='y',alpha=.2)
            if not normalized: ax.axvspan(250,300,color='#CCCCCC',alpha=.18,zorder=0)
            ax.legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1.01),ncol=2,fontsize=6.9,handlelength=1.9,columnspacing=.8)
            self.save(fig,name)
        for model,name in [(primary,'window-native'),('next_budget','window-next-window-projected'),('offpath','window-offpath-projected')]:
            window_figure(model,name)
        window_figure(primary,'window-normalized',normalized=True)
        if not measured_between: window_figure('next_budget','window-normalized-next-window-projected',normalized=True)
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
        failed=d[~d.status.eq('ok')]
        if not failed.empty and not ((failed.workload=='mw-hot')&(failed.n>1024)&(failed.status=='timeout-or-killed')).all(): raise ValueError('Unexpected planning probe failure: inspect archive')
        q=d[(d.probe=='graph-diagnostic')&d.status.eq('ok')]; required=['indexed_relationships','indexed_large_relationships','scalar_small_or_invalid','scalar_history_or_disabled']
        if any(c not in q or q[c].isna().any() for c in required):raise ValueError('Missing indexed-path counters; rebuild the FFI')
        large=q[(q.workload=='mw-uniform')&(q.n>=2048)]
        if large.empty or not (large.indexed_large_relationships>0).any():raise ValueError('Large warehouse relationships did not exercise tiled indexing')
        for probe,name in [('graph-plain','scaling-current'),('full-plan','scaling-full-plan')]:
            fig,ax=plt.subplots(figsize=(3.32,1.95),layout='constrained')
            for w,label,col,marker in [('cl-serial','CL-1','#777777','s'),('cl-24','CL-24','#009E73','^'),('cl-independent','CL-indep.','#0072B2','o'),('mw-uniform','MW-U','#D55E00','D'),('mw-hot','MW-H','#CC79A7','v')]:
                rows=d[(d.workload==w)&(d.probe==probe)].copy()
                if rows.empty: continue
                if rows.duplicated(['n','sample']).any() or not rows.groupby('n').size().eq(self.samples).all():raise ValueError('Incomplete planning sample grid')
                a=rows.pivot(index='n',columns='sample',values='plan_wall_nanos').sort_index()
                # A partially failed size is not a complete timing observation. Preserve its status, leave a gap.
                bad=rows[~rows.status.eq('ok')].n.unique();a.loc[a.index.isin(bad),:]=np.nan
                med=a.median(axis=1,skipna=False).to_numpy()/1e6; good=np.isfinite(med)
                ax.plot(a.index,med,color=col,marker=marker,label=label)
                if good.any():
                    _,rng=self.stats(a.values[good]/1e6);ax.errorbar(a.index[good],med[good],yerr=rng,fmt='none',ecolor=col,capsize=2)
            ax.set(xscale='log',yscale='log',xlabel='Candidate transactions',ylabel='Planning time (ms)');ax.set_xticks([32,128,384,1024,2048,6144] if probe=='graph-plain' or d[d.probe==probe].n.max()>1024 else [32,128,384,1024]);ax.xaxis.set_major_formatter(ScalarFormatter());ax.xaxis.set_minor_formatter(NullFormatter());ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,ncol=2,fontsize=7.2)
            bad=failed[failed.probe==probe]; hot=d[(d.workload=='mw-hot')&(d.probe==probe)]; max_n=d[d.probe==probe].n.max()
            note=''
            if not bad.empty: note='MW-H: no complete timing at '+', '.join(str(x) for x in sorted(bad.n.unique()))+' (resource limit)'
            elif not hot.empty and hot.n.max()<max_n: note=f'MW-H above {int(hot.n.max()):,}: not measured'
            if note: fig.supxlabel(note,fontsize=7)
            self.save(fig,name)
    def granularity(self):
        rows=[]
        for level in ['profile','resource','fine']:
            q=self.csv('native-'+level,'pairs-samples.csv');q=q[q['mode']=='no-feedback'];
            for dataset,group in q.groupby('dataset'):
                if len(group)!=self.samples or group[['candidate_tp','candidate_fp','candidate_fn']].isna().any().any():raise ValueError('Missing candidate accuracy diagnostics')
                tp,fp,fn=group[['candidate_tp','candidate_fp','candidate_fn']].sum();rows.append(dict(dataset=dataset,level=level,tp=tp,fp=fp,fn=fn,precision=100*tp/(tp+fp) if tp+fp else np.nan,recall=100*tp/(tp+fn) if tp+fn else np.nan))
        d=pd.DataFrame(rows);d.to_csv(self.out/'native-granularity.csv',index=False)
        # Per-workload candidate precision; empty actual conflict sets are not counted as perfect.
        if 'records-compact.jsonl' in self.stages['divergence'].getnames() and 'conflictlab-multi-resource' not in set(d.dataset):
            raise ValueError('Missing multi-resource accuracy experiment')
        levels=['profile','resource','fine'];ds=['conflictlab-multi-resource',MW[0],MW[-2]] if 'conflictlab-multi-resource' in set(d.dataset) else [CL[-1],CL[2],MW[0],MW[-2]]
        labels=['CL-multi','MW-U','MW-H'] if len(ds)==3 else ['CL-1','CL-24','MW-U','MW-H']
        a=d.pivot(index='dataset',columns='level',values='precision').reindex(index=ds,columns=levels)
        if a.isna().any().any():raise ValueError('Undefined precision in selected nonempty workloads')
        fig,ax=plt.subplots(figsize=(3.32,1.95),layout='constrained');x=np.arange(len(ds))
        for j,(level,col,label) in enumerate(zip(levels,['#999999','#E69F00','#0072B2'],['Entrypoint','Storage object','Key'])):
            ax.bar(x+(j-1)*.25,a[level],.23,color=col,label=label)
        ax.set(xticks=x,xticklabels=labels,ylabel='Candidate precision (%)',ylim=(0,105),yticks=[0,25,50,75,100]);ax.legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1),ncol=3,fontsize=7,handlelength=1.1,columnspacing=.8);ax.grid(axis='y',alpha=.2);self.save(fig,'granularity')
    def divergence(self):
        if 'records-compact.jsonl' in self.stages['divergence'].getnames():
            return self.native_divergence()
        f=self.flat('divergence');assert f['correctness.serial_equivalent'].astype(str).str.lower().isin(['true','1']).all()
        if 'param.divergence_measured_only' not in f or not f['param.divergence_measured_only'].astype(str).str.lower().eq('true').all():raise ValueError('Not a common-history experiment')
        if not f['param.consensus_cutoff_ms'].isin([25,50,100,250,300,500]).all():raise ValueError('Unexpected cutoff')
        f['reuse_pct']=100*f['execution.reused_results']/f['execution.decided_transactions'];f['ready_pct']=100*f['consensus.receipts_ready_by_cutoff']/f['consensus.candidate_transactions'];f['tail_ms']=f['consensus.post_consensus_nanos']/1e6
        f.to_csv(self.out/'divergence-per-sample.csv',index=False)
        # Fixed 300 ms cutoff, same categories in both panels. Full sweep stays in the CSV.
        # Vertically stacked panels fit one column and share the categories.
        fig,axs=plt.subplots(2,1,figsize=(3.32,3.00),sharex=True,layout='constrained');x=np.arange(len(DIVS))
        labels=['Same','Reverse\n5%','Reverse\n20%','Replace\n5%','Replace\n20%','Both\n10%']
        for ax,metric,title in zip(axs,['reuse_pct','tail_ms'],['(a) Reused results (%)','(b) Residual execution (ms)']):
            for j,(contention,col) in enumerate([('25pct','#0072B2'),('75pct','#999999')]):
                a=f[(f['param.consensus_cutoff_ms']==300)&(f['param.contention']==contention)].pivot(index='param.consensus_divergence',columns='metadata.seed',values=metric).reindex(DIVS)
                med,e=self.stats(a.values);ax.bar(x+(j-.5)*.34,med,.30,color=col,label=contention[:-3]+'% contention',yerr=e if self.samples>1 else None,error_kw={'elinewidth':.65,'capsize':2,'ecolor':'#333333'})
            ax.set(ylabel='Reuse (%)' if metric=='reuse_pct' else 'Post-order (ms)',ylim=(0,105) if metric=='reuse_pct' else (0,None));ax.grid(axis='y',alpha=.2)
            ax.set_title(title,loc='left',fontsize=8)
        axs[1].set(xticks=x,xticklabels=labels);axs[1].tick_params(axis='x',labelsize=6.9,length=0);axs[0].legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1.15),ncol=2,fontsize=7.2)
        self.save(fig,'divergence-reuse-performance')
    def native_divergence(self):
        raw=self.mode_rows(self.raw('divergence')); raw=raw[raw['mode']=='symbolic']
        workloads=[CL[2],MW[0]];cases=[('same',0),('reverse',5),('reverse',10),('reverse',20),('replace',5),('replace',10),('replace',20)]
        if set(raw.dataset)!=set(workloads) or len(raw)!=2*self.samples*20:raise ValueError('Incomplete native divergence design')
        rows=[]
        for (ds,sample),q in raw.groupby(['dataset','sample']):
            if set(q.block_number)!=set(range(1,21)) or len(q)!=20 or not q.workers.eq(4).all():raise ValueError('Unexpected divergence block design')
            for r in q.itertuples():
                alt=json.loads(r.native_divergence_json)
                if {(a['change'],a['percent']) for a in alt}!=set(cases) or len(alt)!=len(cases):raise ValueError('Incomplete divergence alternatives')
                if len({(a['ready'],a['planning_nanos'],a['preparation_nanos'],a['prior_feedback_nanos']) for a in alt})!=1:raise ValueError('Alternatives used different speculative input')
                for a in alt:
                    if not a['serial_equivalent'] or a['cutoff_ms']!=300 or a['transactions']!=384 or a['reused']+a['invalidated']+a['unready']+a['missing']!=384 or a['wasted_ready']!=a['ready']-a['reused']:raise ValueError('Invalid native divergence record')
                    rows.append(dict(dataset=ds,sample=sample,block_number=r.block_number,**a))
        f=pd.DataFrame(rows);f.to_csv(self.out/'divergence-per-block.csv',index=False)
        q=f.groupby(['dataset','sample','change','percent'],as_index=False)[['transactions','ready','reused','invalidated','unready','missing','wasted_ready','reconciliation_nanos']].sum()
        q['reuse_pct']=100*q.reused/q.transactions;q['ready_pct']=100*q.ready/q.transactions;q['tail_ms']=q.reconciliation_nanos/20/1e6
        q.to_csv(self.out/'divergence-per-sample.csv',index=False)
        fig,axs=plt.subplots(2,1,figsize=(3.32,3.0),sharex=True,layout='constrained');x=np.arange(len(cases));labels=['Same','Rev.\n5%','Rev.\n10%','Rev.\n20%','Repl.\n5%','Repl.\n10%','Repl.\n20%']
        for ax,metric,title in zip(axs,['reuse_pct','tail_ms'],['(a) Reused results','(b) Residual execution']):
            for j,(ds,label,col) in enumerate(zip(workloads,['CL-24','MW-U'],['#0072B2','#999999'])):
                a=q[q.dataset==ds].pivot(index=['change','percent'],columns='sample',values=metric).reindex(cases)
                med,e=self.stats(a.values);ax.bar(x+(j-.5)*.34,med,.30,color=col,label=label,yerr=e if self.samples>1 else None,error_kw={'elinewidth':.65,'capsize':2,'ecolor':'#333333'})
            ax.set(ylabel='Reuse (%)' if metric=='reuse_pct' else 'Post-order (ms/block)',ylim=(0,105) if metric=='reuse_pct' else (0,None));ax.grid(axis='y',alpha=.2);ax.set_title(title,loc='left',fontsize=8)
        axs[1].set(xticks=x,xticklabels=labels);axs[1].tick_params(axis='x',labelsize=7,length=0);axs[0].legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1.15),ncol=2,fontsize=7.2)
        self.save(fig,'divergence-reuse-performance')

    def supporting(self):
        c=self.csv('controls','timing-samples.csv');rows=[]
        for ds in CL+ [MW[0],MW[-2]]:
            base=self.matrix(c,'total_ms','contract-reuse',[ds]).values
            for m in ['serial-reuse','no-prediction','concrete-discovery','no-feedback','symbolic']:
                q=c[(c.dataset==ds)&(c['mode']==m)&(c.workers==4)];v=base/self.matrix(c,'total_ms',m,[ds]).values
                rows.append(dict(dataset=ds,mode=m,median_speedup=np.median(v),mean_speedup=np.mean(v),min_speedup=np.min(v),max_speedup=np.max(v),replay_pct=100*q.replays.sum()/q.transactions.sum()))
        data=pd.DataFrame(rows);data.to_csv(self.out/'acquisition-table.csv',index=False)
        # Optional visual alternative to the compact acquisition table. Keep the
        # same five workloads and all table controls; no favorable-case selection.
        ds=[CL[-1],CL[-2],CL[0],MW[0],MW[-2]];x=np.arange(len(ds));fig,axs=plt.subplots(2,1,figsize=(3.32,2.65),sharex=True,layout='constrained')
        for j,(mode,label,col) in enumerate([('serial-reuse','Serial reuse','#999999'),('no-prediction','Blind speculation','#D55E00'),('concrete-discovery','Concrete discovery','#009E73'),('symbolic','BEACON','#0072B2')]):
            q=data[data['mode']==mode].set_index('dataset').loc[ds];v=q.median_speedup.to_numpy();err=np.stack([v-q.min_speedup,v*0+q.max_speedup-v]);axs[0].bar(x+(j-1.5)*.19,v,.17,color=col,label=label,yerr=err if self.samples>1 else None,error_kw={'elinewidth':.6,'capsize':1.5});
        for j,(mode,col) in enumerate([('no-prediction','#D55E00'),('symbolic','#0072B2')]):
            q=data[data['mode']==mode].set_index('dataset').loc[ds];axs[1].bar(x+(j-.5)*.32,q.replay_pct,.29,color=col)
        axs[0].axhline(1,ls=':',color='#333333',lw=.8);axs[0].set_ylabel('Elapsed speedup (×)');axs[0].legend(frameon=False,ncol=2,loc='lower center',bbox_to_anchor=(.5,1),fontsize=6.9);axs[1].set(ylabel='Replayed (%)',ylim=(0,105),xticks=x,xticklabels=['CL-1','CL-6','CL-384','MW-U','MW-H']);axs[1].text(.98,.96,'Blind / BEACON',transform=axs[1].transAxes,ha='right',va='top',fontsize=6.9)
        for ax in axs:ax.grid(axis='y',alpha=.2)
        self.save(fig,'acquisition-controls')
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
    if 'records-compact.jsonl' in stages['divergence'].getnames():
        for stage in ['contention','ceiling','controls','complexity','native-profile','native-resource','native-fine','divergence']:
            meta=dict(line.split('=',1) for line in stages[stage].extractfile('design.txt').read().decode().splitlines() if '=' in line)
            expected_work='1 32768 131072 524288 786432' if stage=='complexity' else '786432'
            if meta.get('conflictlab_work_iterations')!=expected_work or meta.get('conflictlab_storage_rounds')!='3' or meta.get('order_lines')!='15' or meta.get('feedback_after_commit')!='1' or meta.get('samples')!=str(a.samples) or meta.get('pair_samples')!=str(a.samples):
                raise ValueError(f'Inconsistent final workload or sample settings: {stage}')
        design=json.load(stages['scalability'].extractfile('design.json'))
        if design.get('cl_work_iterations')!=786432 or design.get('warehouse_order_lines')!=15 or design.get('samples')!=a.samples:raise ValueError('Inconsistent planning workload')
    p=Plots(stages,a.out,a.samples);p.contention(a.warehouse_window_ms);p.ceiling();p.complexity();p.scalability();p.granularity();p.divergence();p.supporting();print(f'Plots and data in {a.out}; trace figures intentionally untouched')
if __name__=='__main__':main()
