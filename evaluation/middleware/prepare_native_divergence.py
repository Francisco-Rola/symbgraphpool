#!/usr/bin/env python3
"""Create a deterministic, disjoint alternative pool from the same generator.
Each canonical block retains its original transactions, order and initial state.
Replacement candidates are drawn from a separate generated suffix, never used
in canonical warmup or planning. Their input arguments retain the same workload
parameters; warehouse order/history IDs are disjoint by construction.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]

def prepare(folder):
    p=folder/'execution-plan.jsonl'
    blocks=[json.loads(line) for line in p.read_text().splitlines()]
    n=len(blocks[0]['transactions']); b=len(blocks)
    with tempfile.TemporaryDirectory() as tmp:
        alt=Path(tmp)/'suffix'
        if folder.name=='conflictlab-lanes-24':
            args=['generate_conflictlab.py','--lanes','24','--work-iterations','786432','--storage-rounds','3','--tag','conflictlab-lanes-24']
        elif folder.name=='miniwarehouse-hot-0':
            args=['generate_native_apps.py','miniwarehouse','--hot-warehouse-bps','0','--order-lines','15']
        else: raise ValueError(f'Unexpected divergence workload {folder.name}')
        subprocess.run([sys.executable,str(ROOT/'evaluation/workloads'/args[0]),*args[1:],'--output-dir',str(alt),'--blocks',str(2*b),'--transactions',str(n)],check=True)
        suffix=[json.loads(line) for line in (alt/'execution-plan.jsonl').read_text().splitlines()]
        if suffix[:b]!=blocks: raise ValueError('Replacement pool generator changed candidate inputs')
        for candidate,other in zip(blocks,suffix[b:]):
            pool=other['transactions'][:(n*20+99)//100]
            for i,tx in enumerate(pool): tx['tx_index']=n+i
            if {tx['tx_hash'] for tx in pool}&{tx['tx_hash'] for tx in candidate['transactions']}: raise ValueError('Replacement IDs overlap')
            candidate['replacement_transactions']=pool
        p.write_text(''.join(json.dumps(x,sort_keys=True)+'\n' for x in blocks))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('inputs',type=Path);a=ap.parse_args()
    for folder in sorted(a.inputs.iterdir()): prepare(folder)
