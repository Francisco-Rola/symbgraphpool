"""Dependency-free checks for the new export/experiment orchestration."""
import json
from pathlib import Path
import tempfile
import unittest
from run_planning_scalability import configs, run_probe
from summarize_native_specpool import summarize


class RemainingExperimentsTests(unittest.TestCase):
    def test_scale_grid(self):
        grid = list(configs([32, 128, 384, 512, 1024, 2048, 4096, 6144]))
        self.assertEqual(len(grid), 38)
        self.assertEqual({c['workload'] for c in grid if c['n']==6144}, {'cl-serial','cl-24','cl-independent','mw-uniform'})
        self.assertEqual(sum(2+(c['n']<=1024) for c in grid), 102)

    def test_probe_success_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root/'fake-planner'
            binary.write_text('#!/bin/sh\n' + "echo '{\"candidate_transactions\":32,\"diagnostics\":false,\"feedback_pairs_enabled\":false,\"plan_wall_nanos\":123}'\n")
            binary.chmod(0o755)
            config=dict(workload='cl-independent',n=32,lanes=32,hot_bps=None)
            row=run_probe(binary,root,root,root,config,'graph-plain',0,10)
            self.assertEqual(row['status'],'ok')
            self.assertEqual(row['plan_wall_nanos'],123)
            self.assertIn('max_rss_kib',row)
            binary.write_text('#!/bin/sh\nexit 2\n')
            row=run_probe(binary,root,root,root,config,'graph-plain',1,10)
            self.assertEqual(row['status'],'failed')
            self.assertEqual(row['returncode'],2)

    def test_history_warm_summary(self):
        base=dict(matched_serial_nanos=1000,pre_consensus_nanos=400,post_consensus_nanos=50,
                  transactions=4,strategy_total_nanos=450,reused_transactions=4,
                  history_measured=True,schedule_pairs_measured=True)
        rows={('d',4,0,1):dict(base,block_number=1,history_tp=2,history_fp=4),
              ('d',4,0,2):dict(base,block_number=2,history_tp=2,history_hits=4)}
        row=next(summarize(rows,'no-feedback'))
        self.assertEqual(row['history_precision'],0.5)
        self.assertEqual(row['history_precision_warm'],1)
        self.assertEqual(row['history_hit_fraction'],0.5)
        self.assertEqual(row['history_hit_fraction_warm'],1)


if __name__=='__main__':
    unittest.main()
