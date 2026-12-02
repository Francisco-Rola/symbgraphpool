#!/usr/bin/env python3
"""Apply exactly the original harness's conservative symbolic coarsening to generated copies."""
import argparse
import json
from pathlib import Path

def coarsen(document, level):
    if level == 'profile':
        document['storage_resources']['__PROFILE_STATE__'] = {'key_semantic_name':'all contract state'}
    for profile in document['profiles']:
        for access in profile['accesses']:
            if level == 'profile':
                access['resource'] = '__PROFILE_STATE__'
                access['key'] = {'semantic_name':['all'],'depends_on':None}
                access['guard'] = {'expression':'true','dependency_kind':'none'}
            elif level == 'resource':
                access['key']['semantic_name'] = ['__whole_resource__']
                access['key']['depends_on'] = None
    return document

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('inputs',type=Path);p.add_argument('level',choices=['profile','resource']);a=p.parse_args()
    paths=sorted(a.inputs.glob('*/symbolic/*.json'))
    if not paths: raise SystemExit('Missing generated symbolic profiles')
    for path in paths:
        doc=json.loads(path.read_text()); path.write_text(json.dumps(coarsen(doc,a.level),indent=2)+'\n')
if __name__=='__main__': main()
