#!/usr/bin/env python3
"""Merge the new CL acquisition rows with archival matched MW acquisition rows.
All ratios use per-run totals and references within the same campaign.
"""
import argparse
import csv
import io
import json
from collections import defaultdict
from pathlib import Path
from statistics import median, mean
import tarfile

MODES = ('contract-reuse', 'serial-reuse', 'no-prediction', 'concrete-discovery', 'symbolic', 'no-feedback')
CL = ['conflictlab-lanes-1', 'conflictlab-lanes-2-shuffled', 'conflictlab-lanes-4-shuffled', 'conflictlab-lanes-8-shuffled', 'conflictlab-lanes-384']
MW = ['miniwarehouse-hot-0', 'miniwarehouse-hot-9000']


def load(tar, datasets, samples, campaign):
    design = dict(line.split('=', 1) for line in tar.extractfile('design.txt').read().decode().splitlines() if '=' in line)
    expected = dict(blocks='20', transactions='384', workers='4', samples=str(samples), conflictlab_work_iterations='786432', conflictlab_storage_rounds='3', order_lines='15', feedback_after_commit='1', granularity='fine')
    for key, value in expected.items():
        if design.get(key) != value:
            raise ValueError(f'{campaign}: {key}={design.get(key)!r}, expected {value!r}')
    if campaign == 'shuffled' and design.get('conflictlab_shuffle_seed') != '20271202':
        raise ValueError('Missing fixed shuffle seed')
    groups = defaultdict(list)
    hashes = set()
    commitments = defaultdict(set)
    for line in tar.extractfile('records-compact.jsonl'):
        r = json.loads(line)
        parts = r['source'].split('/')
        if parts[0] != 'timing' or parts[1] not in datasets:
            continue
        d, mode = parts[1:3]
        if mode not in (*MODES, 'serial-reference'):
            raise ValueError(f'Unexpected mode {mode}')
        if r['serial_equivalent'] is not True or r['workers'] != 4 or r['transactions'] != 384:
            raise ValueError(f'Invalid record in {campaign}: {r["source"]}')
        if mode == 'symbolic' and r.get('symb_feedback_after_commit') is not True:
            raise ValueError('BEACON feedback lifecycle mismatch')
        hashes.add(r['evaluator_sha256'])
        commitments[d, r['block_number']].add(r['serial_commit_hash'])
        groups[d, mode, r['sample']].append(r)
    if len(hashes) != 1 or any(len(h) != 1 for h in commitments.values()):
        raise ValueError(f'Inconsistent binary/state commitments in {campaign}')
    actual = set(groups)
    required = {(d, m, s) for d in datasets for m in (*MODES, 'serial-reference') for s in range(samples)}
    if actual != required:
        raise ValueError(f'{campaign}: missing groups {sorted(required-actual)}, unexpected {sorted(actual-required)}')
    totals = {}
    for key, rs in groups.items():
        if sorted(r['block_number'] for r in rs) != list(range(1,21)):
            raise ValueError(f'Incomplete block sequence: {key}')
        totals[key] = (sum(r['strategy_total_nanos'] for r in rs), sum(r['reexecutions'] for r in rs)/7680*100)
    rows = []
    for d in datasets:
        for s in range(samples):
            sp = totals[d, 'contract-reuse', s][0]
            serial = totals[d, 'serial-reference', s][0]
            for m in MODES:
                elapsed, replay = totals[d, m, s]
                if min(sp, serial, elapsed) <= 0:
                    raise ValueError('Nonpositive elapsed time')
                rows.append(dict(campaign=campaign, dataset=d, mode=m, sample=s, elapsed_ms_per_block=elapsed/20e6,
                                 speedup_specpool=sp/elapsed, speedup_serial=serial/elapsed, replay_pct=replay,
                                 evaluator_sha256=next(iter(hashes))))
    return rows


def write(path, rows):
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('shuffled', type=Path)
    p.add_argument('publication', type=Path, help='Original publication3 aggregate archive')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--samples', type=int, default=3)
    p.add_argument('--round-robin', type=Path, help='Optional separate matched round-robin control')
    a = p.parse_args(); a.out.mkdir(parents=True, exist_ok=True)
    with tarfile.open(a.shuffled) as t:
        rows = load(t, CL, a.samples, 'shuffled')
    with tarfile.open(a.publication) as outer:
        names = [m for m in outer if m.isfile() and m.name.endswith('-controls-compact.tar.gz')]
        if len(names) != 1:
            raise ValueError('Expected exactly one publication controls archive')
        with tarfile.open(fileobj=io.BytesIO(outer.extractfile(names[0]).read()), mode='r:gz') as t:
            rows += load(t, MW, 3, 'publication3')
    if a.round_robin:
        with tarfile.open(a.round_robin) as t:
            rows += load(t, [f'conflictlab-lanes-{n}' for n in (2,4,8)], a.samples, 'round-robin')
    write(a.out/'ablation-per-sample.csv', rows)
    agg=[]
    for campaign, d, m in dict.fromkeys((r['campaign'],r['dataset'],r['mode']) for r in rows):
        rs=[r for r in rows if (r['campaign'],r['dataset'],r['mode']) == (campaign,d,m)]
        result=dict(campaign=campaign,dataset=d,mode=m,samples=len(rs),evaluator_sha256=rs[0]['evaluator_sha256'])
        for metric in ('elapsed_ms_per_block','speedup_specpool','speedup_serial','replay_pct'):
            v=[r[metric] for r in rs]
            result.update({f'{metric}_{k}':fn(v) for k,fn in [('median',median),('mean',mean),('min',min),('max',max)]})
        agg.append(result)
    write(a.out/'ablation-statistics.csv',agg)
    table=[]
    for d in CL+MW:
        rs={r['mode']:r for r in agg if r['dataset']==d and r['campaign']!='round-robin'}
        row=dict(dataset=d,campaign=rs['symbolic']['campaign'])
        for m in MODES:
            row[m]=round(rs[m]['speedup_specpool_median'],4)
        row['NP_replay_pct']=round(rs['no-prediction']['replay_pct_mean'],4)
        row['BEACON_replay_pct']=round(rs['symbolic']['replay_pct_mean'],4)
        table.append(row)
    write(a.out/'acquisition-table.csv',table)
    print('Dataset                 SR      NP      CD      B       NP replay  B replay')
    for r in table:
        print(f"{r['dataset']:25s} {r['serial-reuse']:6.2f} {r['no-prediction']:6.2f} {r['concrete-discovery']:6.2f} {r['symbolic']:6.2f} {r['NP_replay_pct']:9.2f}% {r['BEACON_replay_pct']:8.2f}%")
    if len({r['evaluator_sha256'] for r in rows}) != 1:
        print('NOTE: evaluator binary hashes differ across campaigns; ratios are matched within each campaign only.')
    print('CL rows from new campaign; MW rows from publication3; original round-robin publication data unchanged.')

if __name__ == '__main__':
    main()
