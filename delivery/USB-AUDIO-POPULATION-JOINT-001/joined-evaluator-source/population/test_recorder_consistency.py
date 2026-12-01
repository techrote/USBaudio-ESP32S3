"""Synthetic witnesses; no device access or physical qualification."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from normalize_trace import digest, normalize
from recorder_consistency import verify


def fixture(root, packets=None, edits=None, bad_silent=False):
    # (reported position, frames, raw mask); non-silent rows intentionally nonzero.
    packets = packets if packets is not None else [(100,4,0),(500,3,6),(108,2,0x80000001),(105,3,0)]
    pos = 0; rows = []; pcm = bytearray()
    for i,(p,n,m) in enumerate(packets):
        rows.append(dict(sequence=i+1,device_position=p,qpc_position=100+i,frames=n,flag_mask=m,
                         acquisition_ticks=1000+i,raw_frame_offset=pos))
        pcm.extend((b'\x00' if m&2 and not bad_silent else b'\x7f')*(4*n))
        pos += n
    trace = b''.join((json.dumps(p)+'\n').encode() for p in rows)
    raw_hash = digest(pcm)
    t = dict(schema='usb-audio-packet-trace-v1',complete=True,outcome='COMPLETE-RECORDED-ROWS',
             capacity=len(rows),observed_packets=len(rows),stored_packets=len(rows),overflow_packets=0,
             stored_frames=pos,capture_packets=len(rows),capture_frames=pos,stopwatch_frequency=1000000,
             trace_file='x.packets.jsonl',raw_sha256=raw_hash,trace_sha256=digest(trace),error=None)
    r = dict(schema='usb-audio-capture-direct-v3',toolVersion='1.4.0-packet-trace-overlay',packetTrace=t,
             error=None,packetCount=len(rows),capturedFrames=pos,bytesWritten=len(pcm),rawPath='x.raw',
             rawSha256=raw_hash,waveFormat=dict(encoding='Pcm',sampleRate=48000,channels=2,bitsPerSample=16,blockAlign=4),
             discontinuityPacketCount=sum(bool(m&1) for _,_,m in packets),silentPacketCount=sum(bool(m&2) for _,_,m in packets),
             timestampErrorPacketCount=sum(bool(m&4) for _,_,m in packets),strictOutcome='FAIL',recordingDisposition='PASS',
             devicePositionDiscontinuityCount=2,devicePositionGapFrames=4,devicePositionOverlapFrames=5,
             firstDevicePosition=100,lastDevicePositionEnd=108)
    r.update(edits or {})
    (root/'x.raw').write_bytes(pcm); (root/'x.packets.jsonl').write_bytes(trace)
    p = root/'x.receipt.json'; p.write_text(json.dumps(r),encoding='utf-8'); return p


class TestWitness(unittest.TestCase):
    def test_baseline(self):
        with tempfile.TemporaryDirectory() as d:
            p=fixture(Path(d)); v=verify(p)
            self.assertEqual(v['silent_zero_frames'],3)
            self.assertEqual(v['frames'],12)
            self.assertEqual(v['historical_position_counters']['devicePositionOverlapFrames'],5)
            self.assertEqual(v['original_strict_outcome'],'FAIL')
            self.assertEqual(v['physical'],'HOLD')

    def test_all_timestamp_errors(self):
        with tempfile.TemporaryDirectory() as d:
            p=fixture(Path(d),[(20,4,4),(40,2,6)],dict(devicePositionDiscontinuityCount=0,
                devicePositionGapFrames=0,devicePositionOverlapFrames=0,firstDevicePosition=None,lastDevicePositionEnd=None))
            self.assertIsNone(verify(p)['historical_position_counters']['firstDevicePosition'])

    def test_clean_and_unknown_flag_only(self):
        with tempfile.TemporaryDirectory() as d:
            for mask in (0,0x80000000):
                with self.subTest(mask=mask):
                    p=fixture(Path(d),[(20,4,0),(24,2,mask)],dict(devicePositionDiscontinuityCount=0,
                        devicePositionGapFrames=0,devicePositionOverlapFrames=0,firstDevicePosition=20,
                        lastDevicePositionEnd=26,strictOutcome='INCONCLUSIVE'))
                    self.assertEqual(verify(p)['original_strict_outcome'],'INCONCLUSIVE')

    def test_negative_witnesses(self):
        edits=[dict(devicePositionDiscontinuityCount=1),dict(devicePositionGapFrames=3),
               dict(devicePositionOverlapFrames=4),dict(firstDevicePosition=500),dict(lastDevicePositionEnd=110),
               dict(devicePositionDiscontinuityCount=True),dict(firstDevicePosition=None),
               dict(strictOutcome='PASS'),dict(strictOutcome='INCONCLUSIVE'),dict(strictOutcome=None),
               dict(recordingDisposition='FAIL')]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for edit in edits:
                with self.subTest(edit=edit):
                    p=fixture(root,edits=edit)
                    normalize(p) # historical limited-scope adapter accepts these submitted bytes
                    with self.assertRaises(ValueError): verify(p)
            p=fixture(root,bad_silent=True)
            normalize(p) # rehashed nonzero SILENT payload also accepted by original scope
            with self.assertRaisesRegex(ValueError,'SILENT'): verify(p)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); p=fixture(root)
            cmd=[sys.executable,str(Path(__file__).with_name('recorder_consistency.py')),str(p)]
            baseline={x.name:x.read_bytes() for x in root.iterdir()}
            r=subprocess.run(cmd,capture_output=True,timeout=20)
            self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout)['physical'],'HOLD')
            self.assertEqual(baseline,{x.name:x.read_bytes() for x in root.iterdir()})
            fixture(root,bad_silent=True)
            r=subprocess.run(cmd,capture_output=True,timeout=20)
            self.assertEqual(r.returncode,2); self.assertEqual(r.stdout,b'')


if __name__ == '__main__': unittest.main()
