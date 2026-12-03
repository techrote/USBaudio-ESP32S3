"""Exercise the final assembly PCM reader on actual in-memory RIFF bytes."""
import struct
import unittest
from assemble004 import pcm


def chunk(tag, data):
    return tag + struct.pack('<I', len(data)) + data + (b'\0' if len(data) % 2 else b'')


def build(samples, *, align=2, byte_rate=96000, valid_bits=None, tail=b'', extra=b'', duplicate_data=False, duplicate_fmt=False):
    fmt = struct.pack('<HHIIHH', 1 if valid_bits is None else 0xfffe, 1, 48000, byte_rate, align, 16)
    if valid_bits is not None:
        fmt += struct.pack('<HHI', 22, valid_bits, 4) + bytes.fromhex('0100000000001000800000aa00389b71')
    raw = struct.pack('<' + 'h' * len(samples), *samples) + tail
    body = b'WAVE' + chunk(b'fmt ', fmt) + (chunk(b'fmt ', fmt) if duplicate_fmt else b'') + extra + chunk(b'data', raw) + (chunk(b'data', raw) if duplicate_data else b'')
    return b'RIFF' + struct.pack('<I', len(body)) + body


class AuditionPCM(unittest.TestCase):
    def test_valid_pairs_preserve_samples(self):
        for opts in ({}, {'valid_bits': 16}, {'extra': chunk(b'JUNK', b'x')}):
            with self.subTest(opts=opts):
                p, a = pcm(build([800, -801], **opts))
                q, b = pcm(build([100, -100], **opts))
                self.assertEqual(p, q)
                self.assertEqual(list(a), [800, -801])
                self.assertEqual(list(b), [100, -100])

    def test_reject_invalid_wire_fields_and_chunks(self):
        for opts in ({'tail': b'X'}, {'align': 1}, {'byte_rate': 1}, {'valid_bits': 12}, {'duplicate_fmt': True}, {'duplicate_data': True}):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                pcm(build([800, -801], **opts))

    def test_reject_truncated_or_trailing_data(self):
        good = build([800, -801])
        for bad in (good[:-1], good + b'X', good[:4] + struct.pack('<I', len(good)-9) + good[8:]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pcm(bad)


if __name__ == '__main__':
    unittest.main()
