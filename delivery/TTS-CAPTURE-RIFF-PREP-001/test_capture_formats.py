"""Synthetic format seam between Windows recorder PCM output and Speech receipt intake."""
import struct
import unittest
import wave
import test_validate
import validate as v

PCM_GUID = bytes.fromhex('0100000000001000800000aa00389b71')
FLOAT_GUID = bytes.fromhex('0300000000001000800000aa00389b71')


def riff(extensible, subtype=PCM_GUID, rate=48000, channels=2):
    samples = struct.pack('<hhhh', -32768, 32767, 17, -17)
    fmt = struct.pack('<HHIIHH', 0xfffe if extensible else 1, channels, rate, rate * channels * 2, channels * 2, 16)
    if extensible:
        fmt += struct.pack('<HHI', 22, 16, 3) + subtype
    body = b'WAVEfmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(samples)) + samples
    return b'RIFF' + struct.pack('<I', len(body)) + body


class RecorderFormatTests(unittest.TestCase):
    setUp = test_validate.IntakeTests.setUp
    receipt = test_validate.IntakeTests.receipt

    def test_recorder_format_seam(self):
        r = self.receipt('TTS-03-neurovox')
        p = self.root / r['evidence']['capture-wav']['file']
        for ext in (False, True):
            with self.subTest(extensible=ext):
                p.write_bytes(riff(ext))
                r['evidence']['capture-wav']['sha256'] = v.sha_file(p)
                result = v.validate(self.root, r)
                self.assertEqual((result['frames'], result['peak_abs'], result['full_scale_samples'], result['physical']), (2, 32768, 2, 'HOLD'))
        for data in (riff(True, FLOAT_GUID), riff(True, rate=44100), riff(True, channels=1), riff(True)[:-2]):
            p.write_bytes(data)
            r['evidence']['capture-wav']['sha256'] = v.sha_file(p)
            with self.assertRaises((ValueError, wave.Error, EOFError)):
                v.validate(self.root, r)

    def test_riff_wire_fields_and_chunk_boundaries(self):
        r = self.receipt('TTS-03-neurovox')
        p = self.root / r['evidence']['capture-wav']['file']

        def edited(offset, value, fmt='<H'):
            data = bytearray(riff(True))
            struct.pack_into(fmt, data, offset, value)
            return bytes(data)

        def chunk(kind, data, declared=None):
            return kind + struct.pack('<I', len(data) if declared is None else declared) + data + (b'\0' if len(data) % 2 else b'')

        def wrap(body):
            return b'RIFF' + struct.pack('<I', len(body)) + body

        original = riff(True)
        prefix = original[8:60]  # WAVE + fmt header + 40-byte extensible fmt
        samples = original[68:]
        positive = (original, riff(False), wrap(prefix + chunk(b'JUNK', b'x') + chunk(b'data', samples)),
                    wrap(prefix + chunk(b'data', samples) + chunk(b'LIST', b'INFO')))
        negative = (edited(38, 12), edited(38, 24), edited(32, 2), edited(28, 96000, '<I'),
                    edited(36, 21), edited(36, 23),
                    *(wrap(prefix + chunk(b'data', samples + b'x' * n)) for n in (1, 2, 3)),
                    wrap(prefix + chunk(b'data', samples, 9)),
                    wrap(prefix + chunk(b'data', samples, 12)),
                    original + b'extra', wrap(prefix + chunk(b'data', samples) + chunk(b'data', samples)),
                    wrap(prefix + chunk(b'data', samples) + b'x'))
        for data in positive:
            p.write_bytes(data)
            r['evidence']['capture-wav']['sha256'] = v.sha_file(p)
            self.assertEqual(v.validate(self.root, r)['frames'], 2)
        for index, data in enumerate(negative):
            with self.subTest(case=index):
                p.write_bytes(data)
                r['evidence']['capture-wav']['sha256'] = v.sha_file(p)
                with self.assertRaises((ValueError, wave.Error, EOFError)):
                    v.validate(self.root, r)


if __name__ == '__main__':
    unittest.main()
