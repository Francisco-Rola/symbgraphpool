#!/usr/bin/env python3
"""Stage original or explicitly source-audited NFT profile; never modify input."""
import argparse
import copy
import json
from pathlib import Path
import shutil


def audit(doc):
    doc = copy.deepcopy(doc)
    transfer, = [p for p in doc['profiles'] if p['entrypoint'] == 'execute::TransferNft']
    accesses = transfer['accesses']
    count, = [a for a in accesses if a['kind'] == 'write' and a['resource'] == 'OWNER_COUNT'
              and a['key'].get('depends_on', {}).get('origin_input') == 'recipient']
    assert 'OWNER_COUNT.update(deps.storage,old.as_str()' in count['evidence']['code']
    assert 'APPROVAL.remove(deps.storage,id)' in count['evidence']['code']
    assert not any(a['kind'] == 'write' and a['resource'] == 'APPROVAL' for a in accesses)
    assert sum(a['kind'] == 'write' and a['resource'] == 'OWNER_COUNT' for a in accesses) == 1
    # An authorized caller can be an approved operator, not necessarily the owner.
    old = copy.deepcopy(count)
    old['key']['depends_on'] = {'dependency_kind': 'state'}
    old['notes'] = ['Source audit: decrement previous owner count; old owner is returned by authorized(), not necessarily info.sender.']
    approval = copy.deepcopy(count)
    approval['resource'] = 'APPROVAL'
    approval['key'] = {'semantic_name': 'token_id', 'depends_on': {'dependency_kind': 'input', 'origin_input': 'token_id'}}
    approval['notes'] = ['Source audit: APPROVAL.remove is a write/delete effect.']
    accesses.extend([old, approval])
    prov = doc.setdefault('analysis_provenance', {})
    prov['method'] = 'llm-source-derived-plus-manual-source-audit'
    prov['note'] = 'Diagnostic variant after pilot replay investigation; adds previous-owner count write and approval deletion from contract source. Not an untouched LLM profile.'
    return doc


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path)
    ap.add_argument('destination', type=Path)
    ap.add_argument('variant', choices=['original', 'audited'])
    args = ap.parse_args()
    shutil.copytree(args.source, args.destination)
    if args.variant == 'audited':
        path = args.destination / 'cw721-mintable.symbolic.json'
        doc = audit(json.loads(path.read_text()))
        path.write_text(json.dumps(doc, indent=2) + '\n')


if __name__ == '__main__':
    main()
