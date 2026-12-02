#!/usr/bin/env python3
"""Original trace-only worker/window panels; no SpecPool or native-workload records."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from plot_redesign import configure, Plots

STYLES=[('Serial','Serial','#555555','x'),('BlockSTM','BlockSTM','#999999','s'),('AriaFB','AriaFB','#CC79A7','v'),('Vegeta','Vegeta','#D55E00','^'),('Rust-ACG','BEACON','#0072B2','o')]
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('result_root',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--samples',type=int,default=5);a=p.parse_args();configure();plot=Plots({},a.out,a.samples)
    frames={}
    for ds,path in [('S1','01-s1'),('S4','02-s4')]:
        root=a.result_root/path/'summary'; d=pd.read_csv(root/'consensus-sweep-per-sample.csv');q=pd.read_csv(root/'per-sample.csv');
        if not q.serial_equivalent.astype(str).str.lower().isin(['true','1']).all():raise ValueError(f'{ds}: invalid serial state')
        if not set(d.label).issuperset([x[0] for x in STYLES]):raise ValueError(f'{ds}: missing trace baseline')
        frames[ds]=d
        q.to_csv(a.out/f'{ds}-trace-worker-details.csv',index=False)
        d.to_csv(a.out/f'{ds}-trace-window-details.csv',index=False)
    fig,axs=plt.subplots(1,2,figsize=(7.1,2.1),layout='constrained')
    for ax,(ds,d) in zip(axs,frames.items()):
        q=d[d.consensus_window_ms==300]
        for mode,label,col,marker in STYLES:
            a1=q[q.label==mode].pivot(index='workers',columns='sample',values='overlap_tail_x');plot.err(ax,a1.index,a1.values,color=col,marker=marker,label=label)
        ax.set(xlabel='Workers',ylabel='Tail speedup (×)',title=ds,yscale='log',xticks=a1.index);ax.grid(axis='y',alpha=.2)
    axs[1].legend(frameon=False,loc='lower center',bbox_to_anchor=(-.05,1.05),ncol=5,handlelength=1.1,columnspacing=.8);plot.save(fig,'trace-workers')
    # S1/S4 remain separate, not averaged or conflated with native experiments.
    fig,axs=plt.subplots(1,2,figsize=(7.1,2.1),layout='constrained')
    for ax,(ds,d) in zip(axs,frames.items()):
        q=d[(d.workers==4)&(d.consensus_window_ms<=300)]
        for mode,label,col,marker in STYLES:
            a1=q[q.label==mode].pivot(index='consensus_window_ms',columns='sample',values='overlap_tail_x');plot.err(ax,a1.index,a1.values,color=col,marker=marker,label=label)
        ax.axvspan(250,300,color='#CCCCCC',alpha=.3);ax.set(xlim=(0,300),xticks=[0,50,100,150,200,250,300],xlabel='Ordering window (ms)',ylabel='Tail speedup (×)',title=ds,yscale='log');ax.grid(axis='y',alpha=.2)
    axs[1].legend(frameon=False,loc='lower center',bbox_to_anchor=(-.05,1.05),ncol=5,handlelength=1.1,columnspacing=.8);plot.save(fig,'trace-window')
if __name__=='__main__':main()
