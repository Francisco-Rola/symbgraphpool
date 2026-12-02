#!/usr/bin/env python3
"""Export only scalar block fields and small summary/provenance files."""
import argparse
import json
import tarfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('root', type=Path, help='Completed native experiment output directory')
a = parser.parse_args()
root = a.root.resolve()
paths = [p for phase in ('timing', 'pairs') for p in sorted((root / phase).rglob('records.jsonl'))]
if not paths:
    raise SystemExit(f'No records.jsonl files in {root}')
phase = 'timing' if (root / 'timing').is_dir() else 'pairs'
for name in (f'{phase}-samples.csv', f'{phase}-summary.csv'):
    if not (root / name).is_file():
        raise SystemExit(f'Missing {root / name}; experiment not complete?')
output = root / 'records-compact.jsonl'
archive = Path(root.name + '-compact.tar.gz')
count = 0
with output.open('w') as dst:
    for path in paths:
        with path.open() as src:
            for line in src:
                if not line.strip():
                    continue
                record = json.loads(line)
                compact = {k: v for k, v in record.items() if isinstance(v, (str, int, float, bool))}
                compact['source'] = str(path.relative_to(root))
                dst.write(json.dumps(compact) + '\n')
                count += 1
if not count:
    raise SystemExit('No nonempty records found')
with tarfile.open(archive, 'w:gz') as tar:
    tar.add(output, arcname=output.name)
    for path in sorted(root.glob('*.csv')):
        tar.add(path, arcname=path.name)
    for name in ('design.txt', 'binary.sha256', 'inputs.sha256', 'datasets.txt', 'profiles.sha256', 'environment.txt'):
        if (root / name).is_file():
            tar.add(root / name, arcname=name)
    # Isolated process peak RSS and resource usage, not graph heap size.
    for phase in ('timing', 'pairs'):
        for path in sorted((root / phase).rglob('*.resource.txt')):
            tar.add(path, arcname=str(path.relative_to(root)))
        for path in sorted((root / phase).rglob('resource-usage.csv')):
            tar.add(path, arcname=str(path.relative_to(root)))
print(f'Extracted {count} records from {len(paths)} files')
print(f'Archive: {archive.resolve()} ({archive.stat().st_size/1024:.1f} KB)')
