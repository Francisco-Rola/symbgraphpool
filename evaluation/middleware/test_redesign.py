import copy
import unittest
import json
from pathlib import Path
from coarsen_native_profiles import coarsen
from summarize_native_specpool import check_match

class RedesignTests(unittest.TestCase):
    def test_coarsening_keeps_access_kinds_and_profiles(self):
        root=Path(__file__).resolve().parents[2]
        for name in ['conflictlab','miniwarehouse']:
            orig=json.loads((root/f'benchmarks/symbolic/{name}.symbolic.json').read_text())
            for level in ['profile','resource']:
                x=coarsen(copy.deepcopy(orig),level)
                self.assertEqual(len(orig['profiles']),len(x['profiles']))
                for a,b in zip(orig['profiles'],x['profiles']):
                    self.assertEqual(a['entrypoint'],b['entrypoint'])
                    self.assertEqual(len(a['accesses']),len(b['accesses']))
                    for old,new in zip(a['accesses'],b['accesses']):
                        self.assertEqual(old['kind'],new['kind'])
                        self.assertIsNone(new['key']['depends_on'])
                        if level=='profile':self.assertEqual(new['resource'],'__PROFILE_STATE__')
                        else:self.assertEqual(new['resource'],old['resource'])
    def test_vegeta_reference_and_state_audit(self):
        a={'matched_serial_nanos':1000,'historical_serial_nanos':1000,'transactions':384,'serial_commit_hash':'abcd','serial_commit_version':1,'evaluator_sha256':'test','compute_scale':0,'go_iterations_per_nano':1.0,'iavl_cache_size':0,'iavl_sync_pruning':True,'strategy_total_nanos':2000,'post_consensus_nanos':1000,'reexecutions':384}
        key=('cl',4,0,1);b=dict(a,matched_serial_nanos=800)
        check_match({key:a},{key:b},'vegeta')
        with self.assertRaises(ValueError):check_match({key:a},{key:dict(b,historical_serial_nanos=800)},'vegeta')
        with self.assertRaises(ValueError):check_match({key:a},{key:dict(b,serial_commit_hash='oops')},'vegeta')
if __name__=='__main__':unittest.main()
