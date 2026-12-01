import json, tempfile, unittest
from pathlib import Path
from summarize_native_specpool import load, validate_design, check_match, summarize

class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.key=('native',2,1,1)
        self.a=dict(dataset='native',workers=2,sample=1,block_number=1,strategy='cosmos-wasmd-direct-serial',serial_equivalent=True,transactions=4,matched_serial_nanos=100,serial_commit_hash='ab',serial_commit_version=2,evaluator_sha256='cd',compute_scale=0,go_iterations_per_nano=1,iavl_cache_size=0,iavl_sync_pruning=True)
        self.b=dict(self.a,strategy='cosmos-wasmd-symbgraph-rust',middleware_planner='symbolic',post_consensus_nanos=20,pre_consensus_nanos=50,strategy_total_nanos=80,reused_transactions=3,reexecutions=1,schedule_pairs_measured=True,schedule_tp=2,schedule_fp=2,schedule_fn=1)
    def test_matched_and_metrics(self):
        a,b={self.key:self.a},{self.key:self.b}
        validate_design(a,1,4,1,[2]); check_match(a,b,'symbolic')
        s=next(summarize(b,'symbolic'))
        self.assertAlmostEqual(s['tail_speedup_0ms'],100/70)
        self.assertAlmostEqual(s['tail_speedup_025serial'],100/45)
        self.assertEqual(s['reuse_fraction'],.75)
        self.assertEqual(s['schedule_precision'],.5)
        self.assertAlmostEqual(s['schedule_recall'],2/3)
    def test_oracle_not_measured_is_not_zero_conflicts(self):
        s=next(summarize({self.key:dict(self.b,symb_oracle_measured=False)},'symbolic'))
        self.assertIsNone(s['mean_oracle_edges'])
        self.assertIsNone(s['oracle_ms'])
        s=next(summarize({self.key:dict(self.b,symb_oracle_measured=True,symb_oracle_conflict_edges=0,symb_oracle_nanos=100)},'symbolic'))
        self.assertEqual(s['mean_oracle_edges'],0)
        self.assertAlmostEqual(s['oracle_ms'],0.0001)
    def test_reject_mismatch(self):
        for field,val in [('serial_commit_hash','wrong'),('middleware_planner','wrong'),('reused_transactions',2)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_match({self.key:self.a},{self.key:dict(self.b,**{field:val})},'symbolic')
    def test_reject_duplicate_and_non_equivalent(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'rows.jsonl'
            for rows in [[self.a,self.a],[dict(self.a,serial_equivalent=False)]]:
                p.write_text('\n'.join(map(json.dumps,rows)))
                with self.assertRaises(ValueError): load(p,self.a['strategy'])
if __name__=='__main__': unittest.main()
