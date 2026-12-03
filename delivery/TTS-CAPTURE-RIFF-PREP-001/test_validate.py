import copy
import json
import pathlib
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import validate as v


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)

    def receipt(self, engine):
        r = v.template(engine)
        r.update(board_alias='synthetic', host_os='test', capture_api='test', endpoint_alias='test', observation='OWNER-REPORTED')
        for role in v.ROLES:
            p = self.root / (role + ('.wav' if role == 'capture-wav' else '.txt'))
            if role == 'capture-wav':
                with wave.open(str(p), 'wb') as w:
                    w.setparams((2, 2, 48000, 0, 'NONE', ''))
                    w.writeframes(struct.pack('<hhhh', -32768, 32767, 17, -17))
            else:
                p.write_text('synthetic test only: ' + role, encoding='utf-8')
            r['evidence'][role] = dict(file=p.name, sha256=v.sha_file(p))
        return r

    def test_all_profiles_and_observations(self):
        for engine in v.PINS:
            for observation in ('OWNER-REPORTED', 'OWNER-REPORTED-FAIL', 'OWNER-REPORTED-INCONCLUSIVE'):
                with self.subTest(engine=engine, observation=observation):
                    r = self.receipt(engine); r['observation'] = observation
                    out = v.validate(self.root, r)
                    self.assertEqual((out['result'], out['physical'], out['independent_review']), ('INTAKE-VALID', 'HOLD', 'REQUIRED'))
                    self.assertEqual((out['frames'], out['peak_abs'], out['full_scale_samples']), (2, 32768, 2))
                    self.assertEqual(out['identity'], r['identity'])

    def test_stale_neurovox_same_pid(self):
        r = self.receipt('TTS-03-neurovox')
        stale = dict(candidate='749df2948312c275be0d911df18d62a3a3a61b3e', artifact=15374292590,
                     app_sha256='e071393c057250d8639dd668306d605320dac22e59c9c85123edd2fe517c6e7b',
                     bootloader_sha256='55ff70ad013cfcb307a9b306bb1ae7d872ac6b5a2ae47c0f69bb731eb0b7e3e4')
        for changes in [stale] + [{k: val} for k, val in stale.items()]:
            with self.subTest(changes=changes):
                bad = copy.deepcopy(r); bad['identity'].update(changes)
                self.assertEqual(bad['identity']['pid'], '80C3')
                with self.assertRaisesRegex(ValueError, 'incorrect firmware or USB pin'):
                    v.validate(self.root, bad)

    def test_all_identity_fields_and_schema_fail_closed(self):
        for engine in v.PINS:
            r = self.receipt(engine)
            for key in r['identity']:
                with self.subTest(engine=engine, key=key):
                    bad = copy.deepcopy(r); del bad['identity'][key]
                    with self.assertRaises(ValueError): v.validate(self.root, bad)
            bad = copy.deepcopy(r); bad['schema'] = 1
            with self.assertRaisesRegex(ValueError, 'schema'): v.validate(self.root, bad)
        r = self.receipt('TTS-04-polyglot')
        r['identity']['source'] = '10ae10fcf0f9be9714c8fabb9a289f5cb16968c1'
        with self.assertRaises(ValueError): v.validate(self.root, r)

    def test_retained_evidence_gates(self):
        r = self.receipt('TTS-03-neurovox')
        for name in ('../escape', 'CON.txt', 'x.', 'firmware-custody.txt'):
            bad = copy.deepcopy(r); bad['evidence']['enumeration']['file'] = name
            with self.subTest(name=name), self.assertRaises(ValueError): v.validate(self.root, bad)
        bad = copy.deepcopy(r); bad['evidence']['enumeration']['sha256'] = '0'*64
        with self.assertRaises(ValueError): v.validate(self.root, bad)
        p = self.root / r['evidence']['capture-wav']['file']
        with wave.open(str(p), 'wb') as w:
            w.setparams((1, 2, 48000, 0, 'NONE', '')); w.writeframes(b'\0\0')
        r['evidence']['capture-wav']['sha256'] = v.sha_file(p)
        with self.assertRaisesRegex(ValueError, 'expected unprocessed stereo'): v.validate(self.root, r)

    def test_cli_roundtrip(self):
        script = pathlib.Path(v.__file__)
        for engine in v.PINS:
            p = subprocess.run([sys.executable, str(script), 'template', engine], capture_output=True, check=True)
            self.assertEqual(json.loads(p.stdout), v.template(engine))
        r = self.receipt('TTS-03-neurovox')
        path = self.root / 'receipt.json'; path.write_text(json.dumps(r), encoding='utf-8')
        cmd = [sys.executable, str(script), 'validate', str(path)]
        p = subprocess.run(cmd, capture_output=True, check=True)
        self.assertEqual(json.loads(p.stdout)['physical'], 'HOLD')
        r['identity']['artifact'] = 15374292590; path.write_text(json.dumps(r), encoding='utf-8')
        p = subprocess.run(cmd, capture_output=True)
        self.assertEqual(p.returncode, 2); self.assertIn(b'REJECTED', p.stderr)


if __name__ == '__main__':
    unittest.main()
