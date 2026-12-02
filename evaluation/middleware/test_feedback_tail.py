import sys
import unittest
from pathlib import Path
import numpy as np
from run_planning_scalability import configs
sys.path.insert(0,str(Path(__file__).parent/'plots'))
from plot_redesign import tail_models

class FeedbackTailTests(unittest.TestCase):
    def test_saturated_overlap(self):
        x=tail_models([70,70],[2,2],[5,5],100,[3,3])
        np.testing.assert_array_equal(x['sync'],[4,4])
        np.testing.assert_array_equal(x['conservative'],[7,7])
        np.testing.assert_array_equal(x['offpath'],[2,2])
        np.testing.assert_array_equal(x['next_budget'],[2,2])
    def test_budget_and_previous_block(self):
        x=tail_models([100,100,100],[2,2,2],[10,20,30],105,[4,5,6])
        np.testing.assert_array_equal(x['next_budget'],[2,7,17])
        np.testing.assert_array_equal(x['sync'],[8,17,27])
        np.testing.assert_array_equal(x['offpath'],[2,2,2])
    def test_zero_overlap(self):
        x=tail_models([10,20],[1,2],[3,4],0,[1,2])
        np.testing.assert_array_equal(x['sync'],[14,26])
        np.testing.assert_array_equal(x['conservative'],[14,26])
        np.testing.assert_array_equal(x['next_budget'],[11,25])
    def test_legacy_is_conservative(self):
        x=tail_models([70,70],[2,2],[5,5],100)
        np.testing.assert_array_equal(x['sync'],x['conservative'])
    def test_normalized_window_and_no_feedback(self):
        x=tail_models([80,90],[1,2],[0,0],[40,100])
        for v in x.values(): np.testing.assert_array_equal(v,[41,2])
    def test_invalid_split(self):
        with self.assertRaises(ValueError):tail_models([1],[1],[1],1,[2])
    def test_measured_after_commit_uses_wall_time_and_prior_block(self):
        x=tail_models([100,100,100],[2,2,2],[10,20,30],105,[4,5,6],[12,24,35])
        np.testing.assert_array_equal(x['between_blocks'],[2,9,21])
        self.assertNotIn('between_blocks',tail_models([100],[2],[10],105,[4]))
    def test_measured_after_commit_rejects_short_duration(self):
        with self.assertRaises(ValueError):tail_models([100],[2],[10],105,[4],[9])
    def test_measured_after_commit_no_feedback(self):
        x=tail_models([70,120],[2,2],[0,0],100,[0,0],[0,0])
        np.testing.assert_array_equal(x['between_blocks'],[2,22])
    def test_hot_sweep(self):
        old=list(configs([1024,2048,6144]));new=list(configs([1024,2048,6144],6144))
        self.assertEqual([x['n'] for x in old if x['workload']=='mw-hot'],[1024])
        self.assertEqual([x['n'] for x in new if x['workload']=='mw-hot'],[1024,2048,6144])
if __name__=='__main__':unittest.main()
