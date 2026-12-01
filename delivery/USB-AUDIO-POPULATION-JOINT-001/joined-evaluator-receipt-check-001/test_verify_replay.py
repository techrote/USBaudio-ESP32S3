"""Synthetic receipt controls only; no production suite execution."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import verify_replay as v


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.receipt = self.root / 'receipt.json'
        self.data = dict(schema='usb-audio-joined-offline-replay-v1', manifest_sha256=v.MANIFEST,
                         verifier_sha256=v.VERIFIER, planned_suites=13, outcome='OFFLINE-SUITES-PASS',
                         native_build='NOT-RUN', native_self_check='NOT-RUN', physical='HOLD', steps=[])
        for step in v.STEPS:
            log = self.root / (step + '.log')
            log.write_bytes(('synthetic ' + step + '\n').encode())
            self.data['steps'].append(dict(step=step, status='PASS', exit_code=0, log=log.name,
                                           sha256=v.sha256(log)))
        self.save()

    def save(self):
        self.receipt.write_text(json.dumps(self.data), encoding='utf-8')

    def reject(self):
        with self.assertRaises(ValueError):
            v.verify(self.root)

    def test_valid(self):
        self.assertEqual(v.verify(self.root)['outcome'], 'RECEIPT-CONSISTENT-ONLY')

    def test_fixed_fields(self):
        baseline = copy.deepcopy(self.data)
        for field, value in [('manifest_sha256', '0'*64), ('verifier_sha256', '1'*64),
                             ('planned_suites', 12), ('planned_suites', 13.0), ('physical', 'PASS'),
                             ('native_build', 'PASS'), ('native_self_check', 'PASS'),
                             ('outcome', 'INCOMPLETE/HOLD'), ('schema', 'other')]:
            with self.subTest(field=field, value=value):
                self.data = copy.deepcopy(baseline)
                self.data[field] = value
                self.save()
                self.reject()

    def test_step_mutations(self):
        baseline = copy.deepcopy(self.data)
        for field, value in [('step', v.STEPS[1]), ('status', 'TIMEOUT'), ('exit_code', False),
                             ('exit_code', 1), ('log', '../receipt.json'), ('sha256', '0'*64)]:
            with self.subTest(field=field):
                self.data = copy.deepcopy(baseline)
                self.data['steps'][0][field] = value
                self.save()
                self.reject()

    def test_order_and_count(self):
        baseline = copy.deepcopy(self.data)
        for rows in [baseline['steps'][::-1], baseline['steps'][:-1], baseline['steps'] + baseline['steps'][:1]]:
            self.data['steps'] = rows
            self.save()
            self.reject()

    def test_extra_fields(self):
        self.data['physical_receipt'] = 'PASS'
        self.save()
        self.reject()
        del self.data['physical_receipt']
        self.data['steps'][0]['extra'] = True
        self.save()
        self.reject()

    def test_duplicate_json(self):
        self.receipt.write_text(self.receipt.read_text().replace('"physical": "HOLD"',
                                '"physical": "PASS", "physical": "HOLD"'), encoding='utf-8')
        self.reject()

    def test_log_mutation(self):
        (self.root / self.data['steps'][0]['log']).write_bytes(b'changed')
        self.reject()

    def test_missing_log(self):
        (self.root / self.data['steps'][0]['log']).unlink()
        self.reject()

    def test_extra_file(self):
        (self.root / 'extra.log').touch()
        self.reject()

    def test_symlink(self):
        first = self.root / self.data['steps'][0]['log']
        first.unlink()
        try:
            first.symlink_to(self.root / self.data['steps'][1]['log'])
        except OSError as exc:
            self.skipTest(str(exc))
        self.reject()

    def test_oversize(self):
        self.receipt.write_bytes(b' ' * (1024*1024+1))
        self.reject()

    def test_cli(self):
        cmd = [sys.executable, '-B', str(Path(v.__file__).resolve()), str(self.root)]
        good = subprocess.run(cmd, capture_output=True, check=False)
        self.assertEqual(good.returncode, 0)
        self.assertEqual(json.loads(good.stdout)['steps'], 16)
        self.data['physical'] = 'PASS'
        self.save()
        bad = subprocess.run(cmd, capture_output=True, check=False)
        self.assertEqual(bad.returncode, 2)
        self.assertIn(b'REFUSED/HOLD', bad.stderr)


if __name__ == '__main__':
    unittest.main()
