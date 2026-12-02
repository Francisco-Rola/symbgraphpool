#!/usr/bin/env python3
"""Validate complete per-block same-receipt divergence observations."""
import argparse
import json
from pathlib import Path

CASES={('same',0),('reverse',5),('reverse',10),('reverse',20),('replace',5),('replace',10),('replace',20)}
WORKLOADS={'conflictlab-lanes-24','miniwarehouse-hot-0'}

def check(records,samples,blocks):
    seen=set();count=0
    for r in records:
        if r['source'].split('/')[2]!='symbolic':continue
        key=(r['dataset'],r['sample'],r['block_number']);assert key not in seen;seen.add(key)
        assert r['serial_equivalent'] and r['workers']==4 and r['transactions']==384
        alt=json.loads(r['native_divergence_json'])
        assert len(alt)==7 and {(a['change'],a['percent']) for a in alt}==CASES
        assert len({(a['ready'],a['planning_nanos'],a['preparation_nanos'],a['prior_feedback_nanos']) for a in alt})==1
        for a in alt:
            assert a['serial_equivalent'] and a['cutoff_ms']==300 and a['transactions']==384
            assert a['reused']+a['invalidated']+a['unready']+a['missing']==384
            assert a['wasted_ready']==a['ready']-a['reused']>=0
            assert a['missing']==(a['changed'] if a['change']=='replace' else 0)
            count+=1
    assert seen=={(ds,s,b) for ds in WORKLOADS for s in range(samples) for b in range(1,blocks+1)},seen
    return count

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('records',type=Path);ap.add_argument('--samples',type=int,required=True);ap.add_argument('--blocks',type=int,required=True);a=ap.parse_args()
    count=check((json.loads(l) for l in a.records.read_text().splitlines() if l.strip()),a.samples,a.blocks)
    print(f'Validated {count} native divergence alternatives on common speculative receipts')
