#!/usr/bin/env python3
import csv, sys, statistics
from collections import defaultdict
from pathlib import Path
root=Path(sys.argv[1])
for phase in ('timing','pairs'):
    files=sorted((root/phase).glob('*/summary.csv'))
    if not files: continue
    rows=[r for p in files for r in csv.DictReader(p.open())]
    with (root/f'{phase}-samples.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    groups=defaultdict(list)
    for r in rows: groups[r['dataset'],r['mode'],r['workers']].append(r)
    output=[]
    for (dataset,mode,workers),rs in sorted(groups.items()):
        o=dict(dataset=dataset,mode=mode,workers=workers,samples=len(rs))
        for key in rs[0]:
            if key in ('dataset','mode','workers','sample'): continue
            if key == 'feedback_after_commit':
                # Preserve raw booleans in samples; aggregate as a 0/1 fraction.
                vs=[{'False': 0.0, 'True': 1.0}[r[key]] for r in rs if r[key]!='']
            else:
                vs=[float(r[key]) for r in rs if r[key]!='']
            if vs: o[key+'_mean']=statistics.mean(vs);o[key+'_sd']=statistics.stdev(vs) if len(vs)>1 else ''
        output.append(o)
    fields=list(dict.fromkeys(k for r in output for k in r))
    with (root/f'{phase}-summary.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(output)
