import importlib.util, tempfile, unittest, sys, pathlib, json
from unittest.mock import patch
p=pathlib.Path(__file__).with_name('replay_package.py')
spec=importlib.util.spec_from_file_location('replay',p); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
class Runner(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.base=pathlib.Path(self.tmp.name); self.root=self.base/'package';self.root.mkdir();self.out=self.base/'receipt'
        (self.root/'package-manifest.json').write_text('{}');(self.root/'verify_package.py').write_text('print("synthetic verification only")\n')
        self.hashes=[m.digest(self.root/x) for x in ('package-manifest.json','verify_package.py')]
    def run_replay(self, plan):
        with patch.object(m,'plan',return_value=plan): return m.replay(self.root,self.out,*self.hashes,1)
    def test_good(self):
        rows=[(f'case-{i}','.',[sys.executable,'-c','print(1)']) for i in range(13)]
        self.assertEqual(self.run_replay(rows),0); r=json.loads((self.out/'receipt.json').read_text()); self.assertEqual(len(r['steps']),16); self.assertEqual(r['physical'],'HOLD');self.assertEqual(r['native_build'],'NOT-RUN')
        for x in r['steps']: self.assertEqual(x['sha256'],m.digest(self.out/x['log']))
    def test_fail_timeout_blocked(self):
        rows=[('fail','.',[sys.executable,'-c','raise SystemExit(1)']),('timeout','.',[sys.executable,'-c','import time;time.sleep(3)']),('blocked','.',[str(self.base/'missing')])]
        self.assertEqual(self.run_replay(rows),2); r=json.loads((self.out/'receipt.json').read_text()); self.assertEqual([x['status'] for x in r['steps'][2:5]],['FAIL','TIMEOUT','BLOCKED'])
    def test_bad_anchor(self):
        with self.assertRaisesRegex(ValueError,'trust anchor'): m.replay(self.root,self.out,'0'*64,self.hashes[1],1)
        self.assertFalse(self.out.exists())
    def test_inside(self):
        with self.assertRaisesRegex(ValueError,'outside'): m.replay(self.root,self.root/'out',*self.hashes,1)
    def test_nonempty(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError): m.replay(self.root,self.out,*self.hashes,1)
    def test_verify_fail(self):
        (self.root/'verify_package.py').write_text('raise SystemExit(2)\n'); self.hashes[1]=m.digest(self.root/'verify_package.py'); self.assertEqual(self.run_replay([]),2); self.assertEqual(len(json.loads((self.out/'receipt.json').read_text())['steps']),1)
    def test_work_copy(self):
        rows=[('mutate','.',[sys.executable,'-c','from pathlib import Path;Path("generated.txt").write_text("x")'])]
        self.assertEqual(self.run_replay(rows),2);self.assertFalse((self.root/'generated.txt').exists())
    def test_plan(self):
        plan=m.plan('python','node'); self.assertEqual(len(plan),13);self.assertEqual(len({x[0] for x in plan}),13);self.assertFalse(any('recorder/' in ' '.join(x[2]) for x in plan))
if __name__=='__main__':unittest.main(verbosity=2)
