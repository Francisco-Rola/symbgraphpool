"""Composition and legacy-input compatibility regression tests."""
import hashlib
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from audit_native_mix import audit, NATIVE_MIX_COMPOSITIONS
from generate_native_apps import generate_native_mix, native_mix_slots


class NativeMixTests(unittest.TestCase):
    def test_quota_and_legacy_slots(self):
        for variant, pct in NATIVE_MIX_COMPOSITIONS.items():
            slots = list(native_mix_slots(384, 20, variant))
            counts = [sum(j == f for block in slots for j, _ in block) for f in range(3)]
            self.assertEqual(counts, [384*20*p//100 for p in pct])
            for block in slots:
                self.assertEqual(len(block), 384)
                for j, v in block:
                    self.assertIn(v % 4, ((0, 1), (2,), (3,))[j])
        original = next(native_mix_slots(384, 1, 'original'))
        self.assertEqual([v for _, v in original], list(range(384)))

    def test_grid_and_reference_hashes(self):
        # Hashes from the pre-change generator and the final3 primary archive.
        reference = {
            'execution-manifest.json': '5fdd684d87c880976164f2524cb7a1986b6b450543dc28ed2dc280c394f1b5ee',
            'execution-plan.jsonl': '32a0a318dd349bd792a1b28f9859e70c5586d1ca4a811e158d4e4380b7709fb7',
            'workload.json': '8129bd031e9c90366d92e50e4b4f942027b7af766c29a29ae9999075d7218650',
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for variant in NATIVE_MIX_COMPOSITIONS:
                name = 'native-mix' if variant == 'original' else f'native-mix-{variant}'
                generate_native_mix(Namespace(output_dir=root/'inputs'/name, users=256, pools=16, nft_tokens=4096,
                                              transactions=384, blocks=20, mix_variant=variant))
            for file, digest in reference.items():
                self.assertEqual(hashlib.sha256((root/'inputs/native-mix'/file).read_bytes()).hexdigest(), digest)
            totals = audit(root)
            self.assertEqual(len(totals), 5)
            self.assertTrue(all(r['active_amm_pools'] == 4 for r in totals))
            self.assertEqual([r['cw721'] for r in totals], [1920, 768, 768, 384, 3840])


if __name__ == '__main__':
    unittest.main()
