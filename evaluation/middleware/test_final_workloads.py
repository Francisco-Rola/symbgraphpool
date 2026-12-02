import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from prepare_native_divergence import prepare

ROOT=Path(__file__).resolve().parents[2]
class FinalWorkloads(unittest.TestCase):
    def run_gen(self,name,args):
        subprocess.run([sys.executable,str(ROOT/'evaluation/workloads'/name),*args],check=True,stdout=subprocess.DEVNULL)
    def test_multi_resource(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.run_gen('generate_conflictlab.py',['--output-dir',d,'--blocks','1','--transactions','384','--lanes','24','--multi-resource'])
            tx=json.loads((p/'execution-plan.jsonl').read_text())['transactions'];counts={}
            for t in tx:
                c=t['calls'][0];kind=next(iter(c['msg']));counts[kind]=counts.get(kind,0)+1
                if kind=='credit':self.assertEqual(c['msg'][kind]['work_iterations'],786432)
                if kind=='approve':self.assertEqual(c['sender'],c['msg'][kind]['owner'])
            self.assertEqual(counts,{'credit':128,'increment_counter':128,'approve':128})
    def test_replacements(self):
        with tempfile.TemporaryDirectory() as d:
            for name,args in [('conflictlab-lanes-24',['generate_conflictlab.py','--lanes','24','--work-iterations','786432','--storage-rounds','3','--tag','conflictlab-lanes-24']),('miniwarehouse-hot-0',['generate_native_apps.py','miniwarehouse','--hot-warehouse-bps','0','--order-lines','15'])]:
                p=Path(d)/name;self.run_gen(args[0],[*args[1:],'--output-dir',str(p),'--blocks','2','--transactions','24'])
                before=[json.loads(l) for l in (p/'execution-plan.jsonl').read_text().splitlines()];prepare(p)
                after=[json.loads(l) for l in (p/'execution-plan.jsonl').read_text().splitlines()]
                for a,b in zip(after,before):
                    pool=a.pop('replacement_transactions');self.assertEqual(a,b);self.assertEqual(len(pool),5);self.assertEqual([x['tx_index'] for x in pool],list(range(24,29)));self.assertFalse({x['tx_hash'] for x in pool}&{x['tx_hash'] for x in b['transactions']})
                    if name.startswith('miniwarehouse'):
                        for x in b['transactions']+pool:
                            msg=x['calls'][0]['msg'];
                            if 'new_order' in msg:self.assertEqual(len(msg['new_order']['lines']),15)
if __name__=='__main__':unittest.main()
