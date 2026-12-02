#!/usr/bin/env python3
"""Prepare one original ConflictLab grid with an explicit seed count and worker count."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('grid',choices=['prediction-granularity','prediction-recovery','adaptation','consensus-divergence','semantics','compaction'])
p.add_argument('out',type=Path)
p.add_argument('--samples',type=int,default=1)
p.add_argument('--workers',type=int,default=4)
p.add_argument('--scope',choices=['initial','full'],default='initial')
a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=True)
source=ROOT/'evaluation/grids/conflictlab'/f'{a.grid}.grid.json'
materialized=a.out/'grid.json'
subprocess.run([sys.executable,str(ROOT/'evaluation/lib/materialize_conflictlab_grid.py'),str(source),str(materialized),
    '--workers',str(a.workers),'--profile','paper','--samples',str(a.samples)],check=True)
d=json.loads(materialized.read_text())
if a.scope=='initial' and a.grid=='consensus-divergence':
    # Hold the prediction model and policy fixed. Preserve both mixed-cost
    # contention regimes and all six original divergence levels/five cutoffs.
    m=d['matrix']; m['modes']=['cost-aware']; m['parameters']['prediction_quality']=['bucketed']
    m['cases']=[c for c in m['cases'] if c['parameters']['complexity']=='mixed']
    if len(m['cases'])!=2: raise SystemExit('unexpected original divergence grid')
    d['experiment_id']+='-initial-slice'
if a.grid=='consensus-divergence' and os.environ.get('MW_PAIRED_DIVERGENCE')=='1':
    d['base_run']['parameters']['divergence_measured_only']='true'
    d['matrix']['parameters']['consensus_cutoff_ms']=['25','50','100','250','300','500']
    d['experiment_id']+='-common-history'
if a.grid=='prediction-recovery' and os.environ.get('MW_PERSISTENT_FAULT')=='1':
    m=d['matrix']; m['modes']=['static','cost-aware']
    m['parameters']['postchange_warmup_blocks']=['0','1','4','8','19']
    m['cases']=[c for c in m['cases'] if c['parameters'].get('prediction_fault_mode')=='hidden-key' and c['parameters'].get('prediction_fault_rate_bps')=='500']
    if not m['cases']: raise SystemExit('persistent fault cases missing')
    d['base_run']['parameters']['prediction_fault_duration_blocks']='9223372036854775807'
    for c in m['cases']: c['parameters']['prediction_fault_duration_blocks']='9223372036854775807'
    d['experiment_id']+='-persistent-control'
materialized.write_text(json.dumps(d,indent=2)+'\n')
manifest=a.out/'manifest.json'
subprocess.run([sys.executable,str(ROOT/'tools/internal/generate-manifest-matrix.py'),str(materialized),str(manifest)],check=True)
runs=json.loads(manifest.read_text())['runs']
if len({r['seed'] for r in runs})!=a.samples: raise SystemExit('seed-count mismatch')
(a.out/'design.json').write_text(json.dumps(dict(source=str(source.relative_to(ROOT)),scope=a.scope,workers=a.workers,samples=a.samples,runs=len(runs),
    seed_values=sorted({r['seed'] for r in runs}),transaction_sizes=sorted({r['parameters']['transactions'] for r in runs})),indent=2)+'\n')
print(f'{a.grid}: {len(runs)} runs, {a.samples} seed(s), {a.workers} workers')
