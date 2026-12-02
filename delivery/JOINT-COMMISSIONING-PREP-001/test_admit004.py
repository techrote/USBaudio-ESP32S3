"""Portable preflight/refusals only; never simulate a Windows PASS."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import admit004 as a
from commissioning_overlay import manifest, sha


class Admission(unittest.TestCase):
    def test_extraction_and_mutations(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            data = {'INPUTS.json': b'{"candidate":"USB-AUDIO-JOINT-COMMISSIONING-004"}', 'speech/index.html': b'preview'}
            data['SHA256SUMS'] = manifest(data)
            z = d/'candidate.zip'
            with zipfile.ZipFile(z, 'x') as f:
                for k, v in data.items(): f.writestr(k, v)
            h, m, n = a.digest(z), sha(data['SHA256SUMS']), len(data)
            root = d/'cold extraction'
            a.extract(z, h, m, n, root)
            with self.assertRaisesRegex(ValueError, 'destination exists'): a.extract(z,h,m,n,root)
            with self.assertRaisesRegex(ValueError, 'archive identity'): a.extract(z,'0'*64,m,n,d/'bad')
            with self.assertRaisesRegex(ValueError, 'manifest identity'): a.extract(z,h,'0'*64,n,d/'bad')
            self.assertFalse((d/'bad').exists())
            (root/'speech/index.html').write_bytes(b'mutation')
            with self.assertRaisesRegex(ValueError,'file digest'): a.verify(root,m,n)
            (root/'speech/index.html').write_bytes(data['speech/index.html'])
            (root/'extra').write_bytes(b'x')
            with self.assertRaisesRegex(ValueError,'inventory'): a.verify(root,m,n)

    def test_receipt_and_suite_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); good=d/'good'; actual=d/'actual'
            r=dict(outcome='PASS',hardwareAccessed=False,packetTrace=dict(cases=5))
            good.write_text(json.dumps(r));actual.write_text(json.dumps(r),encoding='utf-8-sig')
            a.recorder_receipt(actual,good)
            for bad in [dict(r,hardwareAccessed=True),dict(r,packetTrace=dict(cases=4)),dict(r,outcome='FAIL')]:
                actual.write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError,'receipt mismatch'): a.recorder_receipt(actual,good)
        a.suite_receipt('Ran 9 tests in 0.01s\r\n\r\nOK\r\n',9)
        for bad in ['Ran 0 tests in 0.0s\n\nOK\n','Ran 9 tests in 0.0s\n\nOK (skipped=9)\n','Ran 8 tests in 0.0s\n\nOK\n','Ran 9 tests in 0.0s\nFAILED\n']:
            with self.assertRaisesRegex(ValueError,'suite evidence'): a.suite_receipt(bad,9)

    def test_linux_never_admitted(self):
        with patch.object(a.sys,'platform','linux'):
            with self.assertRaisesRegex(ValueError,'native Windows'): a.admit(None,None,None,None,None,None)


if __name__ == '__main__': unittest.main()
