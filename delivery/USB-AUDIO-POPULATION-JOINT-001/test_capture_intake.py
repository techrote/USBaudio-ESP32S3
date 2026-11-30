import copy, json, tempfile, unittest, wave
from pathlib import Path
import capture_intake as c

class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def put(self, name, data):
        p = self.root/name; p.write_bytes(data)
        return dict(file=name, sha256=c.digest(p))
    def wav(self, name, rate=48000, frames=8):
        p = self.root/name
        with wave.open(str(p), 'wb') as w:
            w.setparams((2,2,rate,0,'NONE','not compressed')); w.writeframes(b'\x01\x00\xff\xff'*frames)
        return dict(file=name, sha256=c.digest(p))
    def fixture(self, label, packets=b'position,frames,flags\n100,4,0\n104,4,0\n'):
        r = c.template(label); r.update(host='synthetic', capture_api='fixture', board_alias='synthetic')
        for k in r['evidence']:
            r['evidence'][k] = self.put(k+'.txt', k.encode())
        r['evidence']['capture'] = self.wav('capture.wav')
        r['evidence']['packets'] = self.put('packets.csv', packets)
        if label.startswith('FX-'):
            r['evidence']['input_reference'] = self.wav('input.wav')
        return r
    def run_receipt(self, r):
        p = self.root/'receipt.json'; p.write_text(json.dumps(r)); return c.validate(p)
    def test_all_profiles(self):
        for label in c.profiles():
            with self.subTest(label=label):
                r = self.run_receipt(self.fixture(label)); self.assertEqual(r['physical'], 'HOLD')
                self.assertEqual(r['packets']['position_observation'], 'NO_REPORTED_POSITION_ANOMALY')
                self.assertEqual(r['capture']['frames'], 8)
    def test_adverse_retention(self):
        for pos, flags, key in [(105,0,'gap_events'),(103,0,'overlap_events'),(104,1,'discontinuity'),(104,4,'timestamp_error')]:
            with self.subTest(key=key):
                r = self.run_receipt(self.fixture('FX-05', f'position,frames,flags\n100,4,0\n{pos},4,{flags}\n'.encode()))
                self.assertEqual(r['packets'][key], 1); self.assertEqual(r['physical'], 'HOLD')
                self.assertEqual(r['packets']['position_observation'], 'ADVERSE_OR_UNTRUSTED')
    def test_bad_receipts(self):
        for key, value in [('pid','80C1'),('app_sha256','0'*64),('artifact',0),('source','0'*40),('profile','TTS-01')]:
            with self.subTest(key=key):
                r = self.fixture('SYN-01A-uac'); r['identity'][key] = value
                with self.assertRaises((ValueError,KeyError)): self.run_receipt(r)
        r = self.fixture('FX-05'); del r['evidence']['raw_playback_log']
        with self.assertRaises(ValueError): self.run_receipt(r)
        r = self.fixture('FX-05'); r['evidence']['enumeration'] = copy.deepcopy(r['evidence']['raw_host_log'])
        with self.assertRaises(ValueError): self.run_receipt(r)
        for name in ('../x','CON.txt','x:stream','abc.'):
            r = self.fixture('FX-05'); r['evidence']['enumeration']['file'] = name
            with self.subTest(name=name), self.assertRaises(ValueError): self.run_receipt(r)
        r = self.fixture('FX-05'); (self.root/'capture.wav').write_bytes(b'bad')
        with self.assertRaises(ValueError): self.run_receipt(r)
        r = self.fixture('FX-05'); r['evidence']['capture'] = self.wav('capture.wav',44100)
        with self.assertRaises(ValueError): self.run_receipt(r)
        r = self.fixture('FX-05'); r['evidence']['capture'] = self.wav('capture.wav',frames=7)
        with self.assertRaises(ValueError): self.run_receipt(r)
    def test_bad_packets(self):
        for payload in [b'',b'position,frames,flags\n',b'position,frames,flags\n0,0,0\n',b'position,frames,flags\n0,8,8\n',b'position,frames,flags\n-1,8,0\n',b'position,frames,flags\n18446744073709551615,8,0\n',b'position,frames,flags\n0,8,0,1\n',b'position,frames,flags\n0,7,0\n']:
            with self.subTest(payload=payload), self.assertRaises(ValueError): self.run_receipt(self.fixture('FX-05',payload))
    def test_duplicate_json(self):
        p = self.root/'receipt.json'; p.write_text('{"schema":1,"schema":2}')
        with self.assertRaises(ValueError): c.validate(p)

if __name__ == '__main__': unittest.main()
