#!/usr/bin/env python3
"""Fresh-process, planning-only candidate-batch sweep (not incremental admission)."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    with path.open('rb') as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def configs(sizes, hot_max=1024):
    for n in sizes:
        for label, lanes in [('cl-serial', 1), ('cl-24', min(24, n)), ('cl-independent', n)]:
            yield dict(workload=label, n=n, lanes=lanes, hot_bps=None)
        yield dict(workload='mw-uniform', n=n, lanes=None, hot_bps=0)
        # Dense non-compact warehouse graphs are much more memory intensive.
        # The default hot sweep is deliberately bounded, not silently censored.
        if n <= hot_max:
            yield dict(workload='mw-hot', n=n, lanes=None, hot_bps=9000)
    yield dict(workload='native-mix', n=384, lanes=None, hot_bps=None)


def generate(out, config):
    n, workload = config['n'], config['workload']
    path = out / 'inputs' / f'{workload}-{n}'
    if workload.startswith('cl-'):
        cmd = [sys.executable, 'evaluation/workloads/generate_conflictlab.py',
               '--output-dir', str(path), '--blocks', '1', '--transactions', str(n),
               '--lanes', str(config['lanes']), '--work-iterations', '786432',
               '--storage-rounds', '3', '--tag', f'scale-{workload}-{n}']
    else:
        mode = 'native-mix' if workload == 'native-mix' else 'miniwarehouse'
        cmd = [sys.executable, 'evaluation/workloads/generate_native_apps.py', mode,
               '--output-dir', str(path), '--blocks', '1', '--transactions', str(n)]
        if mode == 'miniwarehouse':
            cmd += ['--hot-warehouse-bps', str(config['hot_bps']), '--order-lines', '15']
    subprocess.run(cmd, cwd=ROOT, check=True)
    return path


def collect_resource(path):
    vals = {}
    if path.exists():
        for line in path.read_text(errors='replace').splitlines():
            for label, field in [('Maximum resident set size (kbytes)', 'max_rss_kib'),
                                 ('User time (seconds)', 'user_seconds'),
                                 ('System time (seconds)', 'system_seconds')]:
                if line.strip().startswith(label + ':'):
                    vals[field] = float(line.rsplit(':', 1)[1])
    return vals


def run_probe(binary, input_dir, profile_dir, out, config, kind, sample, timeout):
    diag = kind == 'graph-diagnostic'
    pairs = kind == 'full-plan'
    directory = out / 'probes' / f"{config['workload']}-{config['n']}" / kind / f'sample-{sample}'
    directory.mkdir(parents=True, exist_ok=False)
    cmd = ['/usr/bin/time', '-v', '-o', str(directory / 'resource.txt'),
           'timeout', '--kill-after=5s', f'{timeout}s', str(binary),
           '--middleware-plan-only', f'--middleware-plan-feedback-pairs={str(pairs).lower()}',
           f'--symbgraph-rust-dependency-diagnostics={str(diag).lower()}',
           '--plan', str(input_dir / 'execution-plan.jsonl'), '--symbolic-dir', str(profile_dir),
           '--repo-root', str(ROOT), '--dataset', f"{config['workload']}-{config['n']}"]
    env = dict(os.environ, LC_ALL='C')
    with (directory / 'plan.json').open('w') as stdout, (directory / 'stderr.txt').open('w') as stderr:
        result = subprocess.run(cmd, cwd=ROOT, env=env, stdout=stdout, stderr=stderr)
    row = dict(config, probe=kind, sample=sample, returncode=result.returncode, status='failed')
    row.update(collect_resource(directory / 'resource.txt'))
    if result.returncode == 0:
        try:
            data = json.loads((directory / 'plan.json').read_text())
            if data['candidate_transactions'] != config['n'] or data['feedback_pairs_enabled'] != pairs or data['diagnostics'] != diag:
                raise ValueError('probe configuration mismatch')
            if diag and not all(k in data for k in ('candidate_graph_nanos','profile_vertices','profile_edges','profile_artifact_json_bytes')):
                raise ValueError('missing diagnostic metrics')
            row.update(data, status='ok')
        except (ValueError, KeyError) as err:
            row['error'] = str(err)
    elif result.returncode in (124, 137):
        row['status'] = 'timeout-or-killed'
    (directory / 'status.json').write_text(json.dumps(row, indent=2) + '\n')
    print(f"{config['workload']} {config['n']} {kind} sample {sample}: {row['status']}", flush=True)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--binary', type=Path)
    p.add_argument('--samples', type=int, default=1)
    p.add_argument('--sizes', nargs='+', type=int, default=[32,128,384,512,1024,2048,4096,6144])
    p.add_argument('--workloads', nargs='+', choices=['cl-serial','cl-24','cl-independent','mw-uniform','mw-hot','native-mix'])
    p.add_argument('--full-max', type=int, default=1024)
    p.add_argument('--hot-max', type=int, default=1024)
    p.add_argument('--allow-dense-resource-limits', action='store_true',
                   help='retain timeout/killed results for MW-H above 1024; fail other errors')
    p.add_argument('--timeout', type=int, default=180)
    p.add_argument('--prepare-only', action='store_true')
    a = p.parse_args()
    if a.samples < 1 or a.timeout < 1 or not a.sizes or min(a.sizes) < 1 or len(set(a.sizes)) != len(a.sizes):
        p.error('positive, distinct sizes and positive samples/timeout required')
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    grid = [c for c in configs(a.sizes,a.hot_max) if not a.workloads or c['workload'] in a.workloads]
    if not grid: p.error('empty planning grid')
    (out / 'design.json').write_text(json.dumps(dict(samples=a.samples, sizes=a.sizes, full_max=a.full_max,
        timeout_seconds=a.timeout, cl_work_iterations=786432, warehouse_order_lines=15, equal_cost_hints=1, feedback_learning=False, hot_max=a.hot_max, allow_dense_resource_limits=a.allow_dense_resource_limits, configs=grid), indent=2)+'\n')
    inputs = [(c, generate(out,c)) for c in grid]
    with (out / 'inputs.sha256').open('w') as f:
        for path in sorted((out/'inputs').rglob('*')):
            if path.is_file(): f.write(f'{digest(path)}  {path.relative_to(out)}\n')
    with (out / 'native-profiles.sha256').open('w') as f:
        for path in sorted((ROOT/'benchmarks/symbolic/native-s3').glob('*.json')):
            f.write(f'{digest(path)}  {path.relative_to(ROOT)}\n')
    inventory = []
    for path in sorted((ROOT/'benchmarks/symbolic/native-s3').glob('*.symbolic.json')):
        doc = json.loads(path.read_text())
        source = ROOT / doc['source'] if isinstance(doc.get('source'),str) else None
        prov = doc.get('analysis_provenance',{})
        inventory.append(dict(contract=doc['contract'], file=str(path.relative_to(ROOT)),
            profile_count=len(doc['profiles']), access_count=sum(len(p.get('accesses',[])) for p in doc['profiles']),
            profile_json_bytes=path.stat().st_size, provenance=prov,
            current_source_sha256=digest(source) if source and source.is_file() else None))
    (out/'native-profile-inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
    with (out/'environment.txt').open('w') as f:
        for command in (['git','rev-parse','HEAD'],['git','status','--porcelain'],['uname','-a'],['lscpu']):
            try:
                subprocess.run(command,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=False)
            except FileNotFoundError:
                pass
    if a.prepare_only:
        return
    if not a.binary or not a.binary.is_file():
        p.error('--binary must exist unless --prepare-only')
    binary = a.binary.resolve()
    (out / 'binary.sha256').write_text(f'{digest(binary)}  {binary.name}\n')
    rows = []
    for c, path in inputs:
        profile = ROOT/'benchmarks/symbolic/native-s3' if c['workload']=='native-mix' else path/'symbolic'
        kinds = ['graph-plain','graph-diagnostic']
        if c['n'] <= a.full_max:
            kinds.append('full-plan')
        for kind in kinds:
            for sample in range(a.samples):
                rows.append(run_probe(binary,path,profile,out,c,kind,sample,a.timeout))
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (out/'planning-samples.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    archive=ROOT/(out.name+'-compact.tar.gz')
    with tarfile.open(archive,'w:gz') as tar:
        for path in sorted(out.rglob('*')):
            if path.is_file() and ('inputs' not in path.relative_to(out).parts):
                tar.add(path,arcname=str(path.relative_to(out)))
    failures=sum(r['status']!='ok' for r in rows)
    print(f'{len(rows)} planning probes, {failures} failures; {archive}')
    # Retain timeout/OOM evidence in the archive, and signal incompleteness.
    if any(r['status'] != 'ok' and not (a.allow_dense_resource_limits and r['workload']=='mw-hot' and r['n']>1024 and r['status']=='timeout-or-killed') for r in rows):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
