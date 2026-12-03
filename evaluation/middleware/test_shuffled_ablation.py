import json
from collections import Counter
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GEN = Path(__file__).resolve().parents[1] / 'workloads/generate_conflictlab.py'

class ShuffleTest(unittest.TestCase):
    def test_balanced_reproducible_and_irregular(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            for lanes in (1,2,4,8,384):
                paths=[]
                for name,extra in [('rr',[]),('sh1',['--shuffle-seed','20271202']),('sh2',['--shuffle-seed','20271202'])]:
                    out=base/f'{lanes}-{name}';paths.append(out)
                    subprocess.run([sys.executable,str(GEN),'--output-dir',str(out),'--blocks','2','--transactions','384','--lanes',str(lanes),*extra],check=True,capture_output=True)
                rr,sh1,sh2=paths
                self.assertEqual((sh1/'execution-plan.jsonl').read_bytes(),(sh2/'execution-plan.jsonl').read_bytes())
                def blocks(p): return [json.loads(l)['transactions'] for l in (p/'execution-plan.jsonl').read_text().splitlines()]
                for a,b in zip(blocks(rr),blocks(sh1)):
                    def keys(t): return [r['calls'][0]['msg']['credit']['account'] for r in t]
                    self.assertEqual(Counter(keys(a)),Counter(keys(b)))
                    self.assertEqual(set(Counter(keys(b)).values()),{384//lanes})
                    if 1<lanes<384:
                        self.assertNotEqual(keys(a),keys(b))
                        self.assertTrue(any(x==y for x,y in zip(keys(b),keys(b)[1:])))
                    for x,y in zip(a,b):
                        x['calls'][0]['msg']['credit'].pop('account');y['calls'][0]['msg']['credit'].pop('account')
                        self.assertEqual(x,y)

if __name__=='__main__': unittest.main()
