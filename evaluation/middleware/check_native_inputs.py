#!/usr/bin/env python3
"""Fail closed if a generator starts using calls outside the inspected, direct-only workloads."""
import json, sys
from pathlib import Path
ALLOWED={"conflictlab":{"credit","increment_counter","approve"},"miniwarehouse":{"new_order","payment","restock"},"controlled-cw20":{"transfer"},"cw721-mintable":{"transfer_nft"},"astroport-pair":{"swap"}}
# Only operations exercised by the three native generators are admitted.
for folder in sorted(Path(sys.argv[1]).iterdir()):
    if not folder.is_dir(): continue
    manifest=json.loads((folder/'execution-manifest.json').read_text()); instances={(x['family'],x['instance_id']) for x in manifest['instances']}
    for line in (folder/'execution-plan.jsonl').read_text().splitlines():
        block=json.loads(line)
        for tx in block['transactions']+block.get('replacement_transactions', []):
            if not tx['calls']: raise SystemExit('empty tx')
            for call in tx['calls']:
                fam=call.get('family'); msg=call.get('msg',{})
                if call.get('kind')!='execute' or (fam,call.get('instance_id')) not in instances or call.get('funds') or len(msg)!=1 or not set(msg)<=ALLOWED.get(fam,set()):
                    raise SystemExit(f'Out-of-scope call in {folder}: {call}')
    print(f'checked direct-only workload: {folder.name}')
