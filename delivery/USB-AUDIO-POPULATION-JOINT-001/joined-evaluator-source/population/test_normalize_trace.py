"""Synthetic recorder-sidecar tests. No real capture or device access."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from normalize_trace import normalize, digest, SAFE, I64


def fixture(root, edit=lambda r, p: None):
    pcm = bytes(48)
    packets = [dict(sequence=i+1, device_position=pos, qpc_position=I64-i,
                    frames=4, flag_mask=mask, acquisition_ticks=I64-20+ticks,
                    raw_frame_offset=i*4) for i, (pos, mask, ticks) in enumerate(
                        [(100, 0, 0), (108, 6, 1), (104, 0x80000001, 3)])]
    t = dict(schema='usb-audio-packet-trace-v1', complete=True, outcome='COMPLETE-RECORDED-ROWS',
             capacity=3, observed_packets=3, stored_packets=3, overflow_packets=0, stored_frames=12,
             capture_packets=3, capture_frames=12, stopwatch_frequency=3000000,
             trace_file='test.packets.jsonl', raw_sha256=digest(pcm), error=None)
    r = dict(schema='usb-audio-capture-direct-v3', toolVersion='1.4.0-packet-trace-overlay', packetTrace=t,
             error=None, packetCount=3, capturedFrames=12, bytesWritten=48,
             waveFormat=dict(encoding='Pcm', sampleRate=48000, channels=2, bitsPerSample=16, blockAlign=4),
             rawPath='test.raw', rawSha256=digest(pcm), discontinuityPacketCount=1, silentPacketCount=1,
             timestampErrorPacketCount=1, strictOutcome='FAIL', recordingDisposition='PASS')
    edit(r, packets)
    raw = ''.join(json.dumps(p)+'\n' for p in packets).encode()
    t['trace_sha256'] = digest(raw)
    (root/'test.raw').write_bytes(pcm)
    (root/'test.packets.jsonl').write_bytes(raw)
    path = root/'test.receipt.json'
    path.write_text(json.dumps(r), encoding='utf-8')
    return path


class Tests(unittest.TestCase):
    def test_valid(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = fixture(root)
            data, receipt = normalize(path)
            rows = [json.loads(x) for x in data.splitlines()]
            self.assertEqual(rows, [dict(t_us=0, segment=0, position=100, frames=4, flags=[]),
                dict(t_us=0, segment=0, position=108, frames=4, flags=['SILENT','TIMESTAMP_ERROR']),
                dict(t_us=1, segment=0, position=104, frames=4, flags=['DATA_DISCONTINUITY','UNKNOWN_MASK_80000000'])])
            self.assertEqual(receipt['physical'], 'HOLD')
            self.assertEqual(receipt['original_strict_outcome'], 'FAIL')
            self.assertEqual(receipt['normalized_sha256'], digest(data))
            self.assertEqual(receipt['recorder_receipt_sha256'], digest(path.read_bytes()))
            self.assertEqual(receipt['stopwatch_origin_ticks'], str(I64-20))

    def test_rejections(self):
        cases = [
            ('overflow', lambda r,p:r['packetTrace'].update(overflow_packets=1)),
            ('not complete', lambda r,p:r['packetTrace'].update(complete=False)),
            ('error', lambda r,p:r.update(error='failed')),
            ('capacity', lambda r,p:r['packetTrace'].update(capacity=2)),
            ('outer count', lambda r,p:r.update(packetCount=2)),
            ('bool count', lambda r,p:r.update(packetCount=True)),
            ('wrong byte count', lambda r,p:r.update(bytesWritten=44)),
            ('wrong format', lambda r,p:r['waveFormat'].update(sampleRate=44100)),
            ('wrong basename', lambda r,p:r.update(rawPath='../test.raw')),
            ('hash', lambda r,p:r.update(rawSha256='0'*64)),
            ('sequence', lambda r,p:p[1].update(sequence=1)),
            ('offset', lambda r,p:p[1].update(raw_frame_offset=5)),
            ('negative position', lambda r,p:p[1].update(device_position=-1)),
            ('unsafe end', lambda r,p:p[1].update(device_position=SAFE-3)),
            ('raw qpc range', lambda r,p:p[1].update(qpc_position=I64+1)),
            ('float position', lambda r,p:p[1].update(device_position=108.0)),
            ('negative mask', lambda r,p:p[1].update(flag_mask=-1)),
            ('oversize mask', lambda r,p:p[1].update(flag_mask=2**32)),
            ('zero frames', lambda r,p:p[1].update(frames=0)),
            ('clock regression', lambda r,p:p[1].update(acquisition_ticks=0)),
            ('unsafe elapsed', lambda r,p:(r['packetTrace'].update(stopwatch_frequency=1),p[0].update(acquisition_ticks=0))),
            ('extra field', lambda r,p:p[1].update(unexpected=1)),
            ('flag counter mismatch', lambda r,p:r.update(timestampErrorPacketCount=0)),
            ('missing packet', lambda r,p:p.pop()),
        ]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name, edit in cases:
                with self.subTest(name=name):
                    path = fixture(root, edit)
                    with self.assertRaises(ValueError):
                        normalize(path)

    def test_file_mutations(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in ('raw-hash', 'trace-hash', 'duplicate-key', 'extra-newline', 'nan'):
                with self.subTest(name=name):
                    path = fixture(root)
                    trace = root/'test.packets.jsonl'
                    if name == 'raw-hash':
                        (root/'test.raw').write_bytes(b'x'*48)
                    elif name == 'trace-hash':
                        trace.write_bytes(trace.read_bytes()+b' ')
                    else:
                        data = trace.read_bytes()
                        if name == 'duplicate-key': data = data.replace(b'"sequence": 1', b'"sequence": 1, "sequence": 1',1)
                        if name == 'extra-newline': data += b'\n'
                        if name == 'nan': data = data.replace(b'"sequence": 1', b'"sequence": NaN',1)
                        trace.write_bytes(data)
                        r = json.loads(path.read_text()); r['packetTrace']['trace_sha256'] = digest(data)
                        path.write_text(json.dumps(r))
                    with self.assertRaises(ValueError): normalize(path)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = fixture(root)
            output = root/'new'
            cmd = [sys.executable, str(Path(__file__).with_name('normalize_trace.py')), str(path), str(output)]
            p = subprocess.run(cmd, capture_output=True, timeout=20)
            self.assertEqual(p.returncode, 0, p.stderr)
            before = (output/'host-capture-log.jsonl').read_bytes()
            p = subprocess.run(cmd, capture_output=True, timeout=20)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(before, (output/'host-capture-log.jsonl').read_bytes())
            fixture(root, lambda r,p:r['packetTrace'].update(complete=False))
            other = root/'rejected'
            p = subprocess.run(cmd[:-1]+[str(other)],capture_output=True,timeout=20)
            self.assertEqual(p.returncode, 2)
            self.assertFalse(other.exists())


if __name__ == '__main__':
    unittest.main()
