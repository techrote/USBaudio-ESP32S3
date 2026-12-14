"""Cold-extracted CDC component seam, not whole-evaluator admission."""
import argparse
import copy
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import admit004 as a
from commissioning_overlay import manifest, sha

HERE = Path(__file__).resolve().parent


def source_files():
    session = HERE / 'inputs/session'
    return {name: (session / name).read_bytes() for name in ('tts_serial.py', 'test_session.py')}


def receipt_fixture():
    return dict(status='PASS', platform='Windows-fixture', python='3.13.5 (fixture)', pyserial='3.5',
                backend='socket://127.0.0.1', hardwareAccessed=False,
                results=[dict(case=name, outcome='PASS' if i == 0 else 'SESSION_LOST',
                              elapsed_seconds=0.1 if i == 0 else 1.0,
                              original_timeout_restored=True, original_write_timeout_restored=True,
                              commands_received=1) for i, name in enumerate(a.CDC_CASES)])


class ColdCDC(unittest.TestCase):
    def test_receipt_refusals(self):
        good = receipt_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            path.write_text(json.dumps(good), encoding='utf-8')
            self.assertEqual(a.socket_receipt(path), good)
            bad = [dict(good, status='FAIL'), dict(good, hardwareAccessed=True),
                   dict(good, platform='Linux'), dict(good, python='3.13.6 (fixture)'),
                   dict(good, pyserial='3.4'), dict(good, backend='COM1'),
                   dict(good, results=good['results'][:3]),
                   dict(good, results=[good['results'][0]] * 4)]
            for key, value in [('outcome', 'PASS'), ('elapsed_seconds', float('nan')),
                               ('elapsed_seconds', True), ('elapsed_seconds', 0.1),
                               ('original_timeout_restored', False),
                               ('original_write_timeout_restored', False),
                               ('commands_received', 2), ('commands_received', True)]:
                r = copy.deepcopy(good); r['results'][1][key] = value; bad.append(r)
            for i, r in enumerate(bad):
                with self.subTest(case=i):
                    path.write_text(json.dumps(r), encoding='utf-8')
                    with self.assertRaises(ValueError): a.socket_receipt(path)

    def test_isolated_bootstrap(self):
        files = source_files()
        self.assertEqual(a.git_blob(files['tts_serial.py']), a.CDC_CONTROLLER)
        self.assertEqual(a.git_blob(files['test_session.py']), a.CDC_TESTS)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            controller = root / 'cold tts_serial.py'; controller.write_bytes(files['tts_serial.py'])
            witness = root / 'witness.py'
            witness.write_text("from tts_serial import Controller, SessionLost\n"
                               "def main():\n    import tts_serial\n"
                               "    print(tts_serial.__file__)\n", encoding='utf-8')
            decoy = root / 'tts_serial.py'; decoy.write_text("raise RuntimeError('wrong module')\n", encoding='utf-8')
            cmd = [sys.executable, '-I', '-B', '-c', a.CDC_BOOTSTRAP, str(controller), str(witness),
                   a.CDC_CONTROLLER, a.git_blob(witness.read_bytes())]
            p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=20)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(Path(p.stdout.strip()), controller)
            controller.write_bytes(files['tts_serial.py'] + b'\n')
            p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=20)
            self.assertNotEqual(p.returncode, 0); self.assertIn('changed witness input', p.stderr)
            controller.write_bytes(files['tts_serial.py']); witness.write_bytes(witness.read_bytes() + b'\n')
            p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=20)
            self.assertNotEqual(p.returncode, 0); self.assertIn('changed witness input', p.stderr)
            self.assertFalse(list(root.rglob('*.pyc')))

    def test_mandatory_suite_minima(self):
        # Confirm actual admission function uses both minima, not just the helper.
        import ast
        tree = ast.parse(Path(a.__file__).read_text(encoding='utf-8'))
        admit = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'admit')
        loops = [n for n in admit.body if isinstance(n, ast.For)]
        minima = {row[0]: row[-1] for row in ast.literal_eval(loops[0].iter)}
        self.assertEqual(minima, {'receipt': 10, 'session': 26})
        for n in (10, 26):
            a.suite_receipt(f'Ran {n} tests in 1.0s\n\nOK\n', n)
            with self.assertRaises(ValueError): a.suite_receipt(f'Ran {n-1} tests in 1.0s\n\nOK\n', n)


def native_fixture(evidence):
    if sys.platform != 'win32': raise RuntimeError('native Windows only')
    evidence = evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=False)
    files = {'speech/tools/tts/' + name: data for name, data in source_files().items()}
    files['INPUTS.json'] = b'{"candidate":"USB-AUDIO-JOINT-COMMISSIONING-004"}'
    files['SHA256SUMS'] = manifest(files)
    archive = evidence / 'CDC-seam-fixture.zip'
    with zipfile.ZipFile(archive, 'x') as z:
        for name, data in files.items(): z.writestr(name, data)
    h, m, n = a.digest(archive), sha(files['SHA256SUMS']), len(files)
    with tempfile.TemporaryDirectory(prefix='cdc-seam-') as tmp:
        root = Path(tmp) / 'cold extracted CDC'
        a.extract(archive, h, m, n, root)
        c = root / 'speech/tools/tts/tts_serial.py'
        original = c.read_bytes(); c.write_bytes(original + b'\n')
        try:
            a.packaged_cdc_witness(root, evidence, HERE / 'test_pyserial_loopback.py')
        except ValueError as exc:
            if 'wrong CDC source' not in str(exc): raise
        else: raise RuntimeError('mutated controller accepted')
        finally: c.write_bytes(original)
        if (evidence / 'pyserial.stdout').exists(): raise RuntimeError('adverse case ran witness')
        receipt = a.packaged_cdc_witness(root, evidence, HERE / 'test_pyserial_loopback.py')
        a.verify(root, m, n)
    result = dict(scope='synthetic cold archive with exact real CDC sources; NOT complete 004 admission',
                  fixture_sha256=h, fixture_manifest_sha256=m, files=n,
                  controller=a.CDC_CONTROLLER, tests=a.CDC_TESTS, witness=a.CDC_WITNESS,
                  modified_controller_refused=True, post_execution_integrity='PASS',
                  socket_cases=len(receipt['results']), hardwareAccessed=False, final_admission='NOT-RUN')
    (evidence / 'seam.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--native-evidence', type=Path)
    args = p.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ColdCDC)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful(): sys.exit(1)
    if args.native_evidence is not None: native_fixture(args.native_evidence)
