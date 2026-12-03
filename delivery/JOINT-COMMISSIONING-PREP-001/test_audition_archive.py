"""Actual 004 archive assembly with synthetic repinned RIFF inputs; no hardware."""
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import assemble004 as a
from test_assemble004 import prepare, zipmap


def chunk(tag, payload):
    return tag + struct.pack('<I', len(payload)) + payload + b'\0' * (len(payload) % 2)


def wav(samples, kind):
    ext = kind in ('extensible', 'valid-bits')
    fmt = struct.pack('<HHIIHH', 0xfffe if ext else 1, 1, 48000,
                      1 if kind == 'byte-rate' else 96000,
                      1 if kind == 'alignment' else 2, 16)
    if ext:
        fmt += struct.pack('<HHI', 22, 12 if kind == 'valid-bits' else 16, 4)
        fmt += bytes.fromhex('0100000000001000800000aa00389b71')
    data = struct.pack('<hh', *samples) + (b'x' if kind == 'partial' else b'')
    body = b'WAVE' + chunk(b'fmt ', fmt)
    if kind == 'duplicate-fmt':
        body += chunk(b'fmt ', fmt)
    if kind == 'ancillary':
        body += chunk(b'JUNK', b'x')
    body += chunk(b'data', data)
    if kind == 'duplicate-data':
        body += chunk(b'data', data)
    return b'RIFF' + struct.pack('<I', len(body)) + body + (b'x' if kind == 'trailing' else b'')


def run_case(root, kind):
    bp, sp, stage, pins, base, speech = prepare(root)
    receipt = json.loads(speech['receipt.json'])
    row = receipt['native_wavs'][-1]
    for role, samples in [('original', (1600, -1601)), ('preview', (200, -200))]:
        path = row[role]
        speech[path] = wav(samples, kind)
        row[role + '_sha256'] = a.sha(speech[path])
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
        result = a.assemble(bp, sp, stage, pin, a.digest(pin), out)
    with zipfile.ZipFile(out) as z:
        assert z.read('speech/' + row['original']) == speech[row['original']]
        assert z.read('speech/' + row['preview']) == speech[row['preview']]
        assert z.read('windows/recorder.dll') == base['windows/recorder.dll']
        assert result['windows'] == 'NOT-RUN'
    return result


class AuditionArchive(unittest.TestCase):
    def test_valid_cold_archives(self):
        for kind in ('pcm', 'extensible', 'ancillary'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                result = run_case(Path(tmp), kind)
                self.assertEqual(result['physical'], 'NOT-RUN')

    def test_reject_repinned_malformed_pair_before_publication(self):
        for kind in ('partial', 'alignment', 'byte-rate', 'valid-bits', 'duplicate-fmt', 'duplicate-data', 'trailing'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.assertRaisesRegex(ValueError, 'speech (RIFF|PCM|extensible)'):
                    run_case(root, kind)
                self.assertFalse((root / 'out.zip').exists())


if __name__ == '__main__':
    unittest.main()
