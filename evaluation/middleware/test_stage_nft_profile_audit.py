import json
import unittest
from pathlib import Path
from stage_nft_profile_audit import audit


class SourceAuditTests(unittest.TestCase):
    def test_only_transfer_profile_changes(self):
        root = Path(__file__).resolve().parents[2]
        original = json.loads((root / 'benchmarks/symbolic/native-s3/cw721-mintable.symbolic.json').read_text())
        before = json.dumps(original, sort_keys=True)
        changed = audit(original)
        self.assertEqual(before, json.dumps(original, sort_keys=True))
        a, b = [{p['entrypoint']: p for p in x['profiles']} for x in (original, changed)]
        self.assertEqual(set(a), set(b))
        for name in a:
            if name != 'execute::TransferNft':
                self.assertEqual(a[name], b[name])
        accesses = b['execute::TransferNft']['accesses']
        self.assertEqual(accesses[:-2], a['execute::TransferNft']['accesses'])
        old, deletion = accesses[-2:]
        self.assertEqual((old['kind'], old['resource'], old['key']['depends_on']), ('write', 'OWNER_COUNT', {'dependency_kind': 'state'}))
        self.assertEqual((deletion['kind'], deletion['resource'], deletion['key']['depends_on']['origin_input']), ('write', 'APPROVAL', 'token_id'))
        self.assertIn('manual-source-audit', changed['analysis_provenance']['method'])

if __name__ == '__main__':
    unittest.main()
