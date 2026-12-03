"""Exact assembler with synthetic descriptor-bearing, fully repinned archives."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import assemble004 as a
from test_assemble004 import prepare, zipmap


def run_case(root, kind):
    bp, sp, stage, pins, base, speech = prepare(root)
    receipt = json.loads(speech['receipt.json'])
    profile = receipt['profiles'][3]
    key = f"firmware/{profile['specimen']}/flash/{a.overlay.IMAGES['app_sha256']}"
    expected = bytes.fromhex(profile['device_hex'])
    old_pid = expected[:10] + bytes.fromhex('b480') + expected[12:]
    wrong_vid = expected[:8] + bytes.fromhex('3412') + expected[10:]
    if kind in ('wrong-pid', 'wrong-vid', 'short-marker'):
        claimed = {'wrong-pid': old_pid, 'wrong-vid': wrong_vid, 'short-marker': b'abc'}[kind]
        speech[key] = speech[key].replace(expected, claimed)
        profile['device_hex'] = claimed.hex()
    elif kind == 'old-and-new':
        speech[key] += old_pid
    elif kind == 'duplicate-current':
        speech[key] += expected
    elif kind == 'missing-current':
        speech[key] = speech[key].replace(expected, old_pid)
    old_hash = profile['app_sha256']
    profile['app_sha256'] = a.sha(speech[key])
    for name in ('PHYSICAL-EVALUATION.md', 'tools/receipt/validate.py'):
        p = stage / name
        data = p.read_bytes().replace(old_hash.encode(), profile['app_sha256'].encode())
        p.write_bytes(data)
        pins['staged_sha256'][name] = a.sha(data)
    speech['receipt.json'] = json.dumps(receipt).encode()
    speech['SHA256SUMS.txt'] = a.manifest({k: v for k, v in speech.items() if k != 'SHA256SUMS.txt'})
    old = {k[7:]: v for k, v in base.items() if k.startswith('speech/')}
    pins['speech_changes'] = {k: [a.sha(old[k]) if k in old else None,
                                 a.sha(speech[k]) if k in speech else None]
                              for k in old.keys() | speech.keys() if old.get(k) != speech.get(k)}
    sp.unlink()
    zipmap(sp, speech)
    pins['speech_sha256'] = a.digest(sp)
    pin = root / 'pins.json'
    pin.write_text(json.dumps(pins))
    out = root / 'out.zip'
    with patch.multiple(a, BASE_SHA=a.digest(bp), BASE_COUNT=len(base)):
        return a.assemble(bp, sp, stage, pin, a.digest(pin), out)


class DeviceArchive(unittest.TestCase):
    def test_valid_device_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_case(Path(tmp), 'valid')
            self.assertEqual(result['windows'], 'NOT-RUN')
            self.assertEqual(result['physical'], 'NOT-RUN')

    def test_refuse_repinned_wrong_device_identity(self):
        for kind in ('wrong-pid', 'wrong-vid', 'short-marker', 'old-and-new', 'duplicate-current', 'missing-current'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.assertRaisesRegex(ValueError, 'device (identity|descriptor|family)'):
                    run_case(root, kind)
                self.assertFalse((root / 'out.zip').exists())


if __name__ == '__main__':
    unittest.main()
