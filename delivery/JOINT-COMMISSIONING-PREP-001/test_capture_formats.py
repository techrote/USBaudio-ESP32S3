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


if __name__ == '__main__':
    unittest.main(defaultTest='RecorderFormatTests.test_recorder_format_seam')
