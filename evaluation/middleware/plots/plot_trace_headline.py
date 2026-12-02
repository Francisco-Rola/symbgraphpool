#!/usr/bin/env python3
"""Regenerate Figure 4 from recovered trace campaign per-sample.csv files."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('result_root',type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--workers',type=int,default=4);p.add_argument('--samples',type=int,default=5)
a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Serif','font.size':8.5,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'axes.axisbelow':True,'legend.fontsize':7.2})
fig,ax=plt.subplots(figsize=(3.32,1.65),layout='constrained');rows=[]
styles=[('BlockSTM','BlockSTM','#777777','o'),('AriaFB','AriaFB','#CC79A7','s'),('Vegeta','Vegeta','#D55E00','^'),('Rust-ACG','BEACON','#0072B2','D')]
for j,(dataset,directory) in enumerate([('S1','01-s1'),('S4','02-s4')]):
    df=pd.read_csv(a.result_root/directory/'summary/per-sample.csv');df=df[df.workers==a.workers]
    for i,(label,name,color,marker) in enumerate(styles):
        q=df[df.label==label].sort_values('sample'); assert len(q)==a.samples and q['sample'].nunique()==a.samples, f'{dataset}/{label}: missing samples'
        assert q.serial_equivalent.astype(str).str.lower().isin(['true','1']).all(), f'{dataset}/{label}: serial equivalence failure'
        speed=q.throughput_speedup.to_numpy(float); assert np.isfinite(speed).all() and (speed>0).all()
        v=100/speed; m=np.median(v); y=1-j+(i-1.5)*.16
        ax.errorbar(m,y,xerr=[[m-v.min()],[v.max()-m]],fmt=marker,color=color,markersize=4,capsize=2,elinewidth=.8,label=name if j==0 else None)
        rows.append(dict(dataset=dataset,strategy=name,workers=a.workers,samples=a.samples,median_post_speedup=np.median(speed),mean_post_speedup=np.mean(speed),min_speedup=np.min(speed),max_speedup=np.max(speed),median_normalized_post_time=m))
ax.axvline(100,ls=':',color='#333333',lw=.8);ax.set_yticks([1,0],['S1','S4']);ax.set_ylim(-.45,1.45);ax.set_xlim(left=0);ax.grid(axis='x',alpha=.2);ax.set_xlabel('Post-order time (% of Serial)');ax.legend(loc='lower center',bbox_to_anchor=(.5,1.02),ncol=4,frameon=False,handlelength=1,columnspacing=.8)
for ext in ('pdf','png'):fig.savefig(a.out/f'compact-headline.{ext}',bbox_inches='tight',pad_inches=.035,dpi=240)
pd.DataFrame(rows).to_csv(a.out/'trace-headline-statistics.csv',index=False)
