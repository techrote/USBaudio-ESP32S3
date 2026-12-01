"""Synthetic controls; no USB, firmware or application execution."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from wav_payload_witness import LIMIT, witness


def sha(b):
    return hashlib.sha256(b).hexdigest()


def wav_bytes(pcm, ext=False):
    fmt = struct.pack('<HHIIHH', 1, 2, 48000, 192000, 4, 16) + (b'\0\0' if ext else b'')
    body = b'WAVEfmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(pcm)) + pcm
    return b'RIFF' + struct.pack('<I', len(body)) + body


class Witness(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.root = Path(self.td.name)
        self.paths = [self.root / (n + '.json') for n in ('rec', 'conv', 'speech', 'env')]
        self.pcm = struct.pack('<hhhh', 12, -12, 23, -23)
        for name, data in [('capture.raw', self.pcm), ('capture.packets.jsonl', b'raw trace\n'),
                           ('capture.wav', wav_bytes(self.pcm)), ('log.jsonl', b'packet\n'), ('cdc.jsonl', b'status\n')]:
            (self.root / name).write_bytes(data)
        self.rec = dict(schema='usb-audio-capture-direct-v3', toolVersion='1.4.0-packet-trace-overlay',
                        error=None, capturedFrames=2, bytesWritten=8, rawPath='capture.raw', rawSha256=sha(self.pcm),
                        strictOutcome='FAIL', recordingDisposition='SYNTHETIC', waveFormat=dict(encoding='Pcm',
                        sampleRate=48000, channels=2, bitsPerSample=16, blockAlign=4), packetTrace=dict(
                        schema='usb-audio-packet-trace-v1', complete=True, outcome='COMPLETE-RECORDED-ROWS',
                        overflow_packets=0, error=None, trace_file='capture.packets.jsonl',
                        raw_sha256=sha(self.pcm), trace_sha256=sha(b'raw trace\n')))
        self.conv = dict(schema='usb-audio-trace-normalization-v1', outcome='NORMALIZED-ROWS-ONLY',
                         physical='HOLD', frames=2, raw_pcm_sha256=sha(self.pcm),
                         original_trace_sha256=sha(b'raw trace\n'), normalized_sha256=sha(b'packet\n'),
                         original_strict_outcome='FAIL', original_recording_disposition='SYNTHETIC')
        self.speech = dict(specimen='TTS-01-microvox', identity=dict(candidate='749df2948312c275be0d911df18d62a3a3a61b3e',
                           vid='303A', pid='80C1', artifact=15375585996), evidence={})
        for role, name in [('capture-wav','capture.wav'), ('host-capture-log','log.jsonl'), ('cdc-transcript','cdc.jsonl')]:
            self.speech['evidence'][role] = dict(file=name, sha256=sha((self.root / name).read_bytes()))
        self.env = dict(self.speech['identity'], specimen=self.speech['specimen'], capture_log_sha256=sha(b'packet\n'),
                        transcript_sha256=sha(b'status\n'), status=[], packets=[])
        self.write()

    def write(self):
        for path, data in zip(self.paths, (self.rec, self.conv, self.speech, self.env)):
            if path == self.paths[1]:
                self.conv['recorder_receipt_sha256'] = sha(self.paths[0].read_bytes())
            path.write_text(json.dumps(data), encoding='utf-8')

    def replace_wav(self, data):
        (self.root / 'capture.wav').write_bytes(data)
        self.speech['evidence']['capture-wav']['sha256'] = sha(data)
        self.write()

    def test_profiles(self):
        for specimen, pid, artifact in [('TTS-01-microvox','80C1',15375585996),
                                        ('TTS-02-lpc-speak','80C2',15374352385),
                                        ('TTS-03-neurovox','80C3',15374292590),
                                        ('TTS-04-polyglot','80C4',15375211324)]:
            for ext in (False, True):
                with self.subTest(specimen=specimen, ext=ext):
                    self.speech.update(specimen=specimen)
                    self.speech['identity'].update(pid=pid, artifact=artifact)
                    self.env.update(self.speech['identity'], specimen=specimen)
                    self.replace_wav(wav_bytes(self.pcm, ext))
                    result = witness(*self.paths)
                    self.assertEqual((result['result'],result['physical'],result['original_strict_outcome'],result['frames']),
                                     ('PAYLOAD-EQUALITY-ONLY','HOLD','FAIL',2))

    def test_rehashed_wav_mutations(self):
        good = wav_bytes(self.pcm)
        cases = [(wav_bytes(b'\0'*8),'PCM payload mismatch'), (good[:-1],'RIFF extent'),
                 (good+b'junk','RIFF extent'), (good[:20]+b'\x03'+good[21:],'PCM format'),
                 (good[:40]+struct.pack('<I',4)+good[44:],'data length'),
                 (good[:36]+b'JUNK'+good[40:],'data length'),
                 (wav_bytes(self.pcm+b'\0'*4),'data length'),
                 (good[:4]+struct.pack('<I',len(good)-9)+good[8:],'RIFF extent')]
        for data, error in cases:
            with self.subTest(error=error):
                self.replace_wav(data)
                with self.assertRaisesRegex(ValueError,error): witness(*self.paths)

    def test_raw_mutation(self):
        for raw, error in [(self.pcm[:-1],'truncated raw'),(self.pcm+b'\0','trailing bytes'),(b'\0'*8,'PCM payload mismatch')]:
            with self.subTest(error=error):
                (self.root/'capture.raw').write_bytes(raw)
                with self.assertRaisesRegex(ValueError,error): witness(*self.paths)

    def test_binding_mutations(self):
        for obj,key,value,error in [(self.rec['packetTrace'],'complete',False,'incomplete'),
                                    (self.rec['packetTrace'],'overflow_packets',1,'incomplete'),
                                    (self.conv,'physical','PASS','conversion receipt'),
                                    (self.conv,'original_strict_outcome','PASS','verdict'),
                                    (self.conv,'frames',3,'frame accounting'),
                                    (self.conv,'normalized_sha256','0'*64,'source hash'),
                                    (self.conv,'raw_pcm_sha256','0'*64,'raw PCM hash'),
                                    (self.conv,'original_trace_sha256','0'*64,'original trace hash'),
                                    (self.env,'pid','80C4','envelope identity'),
                                    (self.env,'transcript_sha256','0'*64,'source hash'),
                                    (self.speech['evidence']['capture-wav'],'sha256','0'*64,'WAV hash'),
                                    (self.rec,'rawPath','../capture.raw','unsafe filename')]:
            with self.subTest(key=key):
                old=obj[key]; obj[key]=value; self.write()
                with self.assertRaisesRegex(ValueError,error): witness(*self.paths)
                obj[key]=old; self.write()

    def test_envelope_boundary_and_cli(self):
        base = self.paths[-1].read_bytes()
        self.paths[-1].write_bytes(base+b' '*(LIMIT-len(base)))
        self.assertEqual(witness(*self.paths)['envelope_bytes'], LIMIT)
        with self.paths[-1].open('ab') as f: f.write(b' ')
        with self.assertRaisesRegex(ValueError,'exceeds bound'): witness(*self.paths)
        self.paths[-1].write_bytes(b'{"x":1,"x":2}')
        with self.assertRaisesRegex(ValueError,'duplicate key'): witness(*self.paths)
        self.write()
        args = [sys.executable, str(Path(__file__).with_name('wav_payload_witness.py')), *map(str,self.paths)]
        p = subprocess.run(args,capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)['physical'],'HOLD')
        self.replace_wav(wav_bytes(b'\0'*8))
        p = subprocess.run(args,capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,2,p.stderr)
        self.assertIn('PCM payload mismatch',p.stderr)
        self.assertEqual(p.stdout,'')


if __name__ == '__main__':
    unittest.main()
