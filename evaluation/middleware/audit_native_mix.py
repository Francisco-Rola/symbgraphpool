#!/usr/bin/env python3
"""Validate the prespecified composition grid; export realized counts and pool use."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'workloads'))
from generate_native_apps import NATIVE_MIX_COMPOSITIONS, native_mix_slots

FAMILIES = ('controlled-cw20', 'cw721-mintable', 'astroport-pair')
OPS = ('transfer', 'transfer_nft', 'swap')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(root):
    root = Path(root)
    rows, totals = [], []
    base_manifest, base_ids = None, None
    for variant, pct in NATIVE_MIX_COMPOSITIONS.items():
        name = 'native-mix' if variant == 'original' else f'native-mix-{variant}'
        folder = root / 'inputs' / name
        manifest = json.loads((folder / 'execution-manifest.json').read_text())
        meta = json.loads((folder / 'workload.json').read_text())
        require([meta['mix'][k] for k in ('cw20_transfer_pct', 'cw721_transfer_pct', 'amm_swap_pct')] == list(pct),
                f'{name}: incorrect target composition')
        # Dataset label is the only permitted manifest difference.
        common = {k: v for k, v in manifest.items() if k != 'dataset'}
        if base_manifest is None:
            base_manifest = common
        require(common == base_manifest, f'{name}: initial state or environment changed')
        blocks = [json.loads(line) for line in (folder / 'execution-plan.jsonl').read_text().splitlines() if line.strip()]
        n = len(blocks[0]['transactions'])
        require(n > 0 and n % 4 == 0, 'Composition grid requires positive block size divisible by four')
        require(len(blocks) == manifest['blocks'] and n * len(blocks) == manifest['transactions'], f'{name}: manifest size mismatch')
        ids = [[(t['tx_hash'], t['tx_index']) for t in b['transactions']] for b in blocks]
        if base_ids is None:
            base_ids = ids
        require(ids == base_ids, f'{name}: transaction positions changed')
        users = [x['address'] for x in next(i for i in manifest['instances'] if i['family'] == FAMILIES[0])['instantiate_msg']['initial_balances']]
        pools = [i['instance_id'] for i in manifest['instances'] if i['family'] == FAMILIES[2]]
        owners = {c['msg']['mint']['token_id']: c['msg']['mint']['owner'] for c in manifest['priming_calls'] if c['family'] == FAMILIES[1]}
        nft_cursor = 1
        overall, all_pools, all_nft = Counter(), Counter(), set()
        for b, (block, slots) in enumerate(zip(blocks, native_mix_slots(n, len(blocks), variant))):
            require(len(block['transactions']) == n, f'{name}: unequal block sizes')
            require(block['block_number'] == b + 1 and block['timestamp'] == 1_820_000_000 + b * 6, f'{name}: block metadata changed')
            counts, pool_counts, nft_ids = Counter(), Counter(), set()
            for i, (tx, (j, v)) in enumerate(zip(block['transactions'], slots)):
                require(tx['tx_index'] == i and not tx['source_failed'] and tx['source_compute_proxy'] == 1 and len(tx['calls']) == 1, f'{name}: unexpected transaction metadata')
                c = tx['calls'][0]
                require(c['family'] == FAMILIES[j] and set(c['msg']) == {OPS[j]} and c['kind'] == 'execute' and not c['funds'], f'{name}: unexpected call')
                counts[j] += 1
                msg = c['msg'][OPS[j]]
                if j == 0:
                    s = (b*n + v) % len(users)
                    r = (s + 1 + v % max(1, len(users)-1)) % len(users)
                    require(c['instance_id'] == 'token' and c['sender'] == users[s] and msg == {'recipient': users[r], 'amount': '1'}, f'{name}: CW20 stream changed')
                elif j == 1:
                    sender = owners[nft_cursor]
                    recipient = users[(users.index(sender)+1+b) % len(users)]
                    require(c['instance_id'] == 'nft' and c['sender'] == sender and msg == {'recipient': recipient, 'token_id': nft_cursor}, f'{name}: NFT stream/ownership mismatch')
                    owners[nft_cursor] = recipient
                    nft_ids.add(nft_cursor)
                    nft_cursor = nft_cursor % len(owners) + 1
                else:
                    pool = pools[(b*n+v) % len(pools)]
                    require(c['instance_id'] == pool and c['sender'] == users[v % len(users)] and msg == {'offer_index': v & 1, 'amount_in': '10', 'min_out': '0', 'recipient': users[(v+3) % len(users)]}, f'{name}: AMM stream changed')
                    pool_counts[pool] += 1
            require(sum(counts.values()) == n, f'{name}: incomplete block')
            for j in range(3):
                require(abs(100*counts[j] - n*pct[j]) < 100, f'{name}: per-block quota error')
            overall.update(counts)
            all_pools.update(pool_counts)
            all_nft.update(nft_ids)
            rows.append(dict(dataset=name, variant=variant, block=b+1, transactions=n,
                             cw20=counts[0], cw721=counts[1], amm=counts[2],
                             active_amm_pools=len(pool_counts), amm_pool_counts=json.dumps(pool_counts, sort_keys=True),
                             distinct_nft_ids=len(nft_ids)))
        count = n * len(blocks)
        for j in range(3):
            require(abs(100*overall[j]-count*pct[j]) < 100, f'{name}: cumulative quota error')
        totals.append(dict(dataset=name, variant=variant, blocks=len(blocks), transactions=count,
                           target_cw20_pct=pct[0], target_cw721_pct=pct[1], target_amm_pct=pct[2],
                           cw20=overall[0], cw721=overall[1], amm=overall[2],
                           realized_cw20_pct=100*overall[0]/count, realized_cw721_pct=100*overall[1]/count,
                           realized_amm_pct=100*overall[2]/count,
                           active_amm_pools=len(all_pools), amm_pool_counts=json.dumps(all_pools, sort_keys=True),
                           distinct_nft_ids=len(all_nft)))
    for filename, records in [('mix-composition.csv', rows), ('mix-composition-summary.csv', totals)]:
        with (root / filename).open('w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(records[0])); writer.writeheader(); writer.writerows(records)
    print(f'Validated {len(totals)} compositions, {len(rows)} blocks, unchanged initial state and operation streams')
    return totals


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('root', type=Path)
    audit(p.parse_args().root)
