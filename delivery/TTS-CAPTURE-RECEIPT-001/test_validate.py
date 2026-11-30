import copy
import json
import pathlib
import tempfile
import unittest
import wave
from validate import PINS, ROLES, identity, template, validate, sha_file, read_json


class Intake(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.r = template(next(iter(PINS)))
        self.r.update(board_alias='fixture', host_os='fixture', capture_api='fixture', endpoint_alias='fixture', observation='OWNER-REPORTED')
        for role in ROLES:
            path = self.root / (role + ('.wav' if role == 'capture-wav' else '.txt'))
            if role == 'capture-wav':
                with wave.open(str(path), 'wb') as w:
                    w.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                    w.writeframes(b'\x00\x80\xff\x7f' * 16)
            else:
                path.write_text('synthetic fixture only')
            self.r['evidence'][role] = dict(file=path.name, sha256=sha_file(path))

    def test_all_pins_and_adverse_observations(self):
        for engine in PINS:
            for state in ('OWNER-REPORTED', 'OWNER-REPORTED-FAIL', 'OWNER-REPORTED-INCONCLUSIVE'):
                with self.subTest(engine=engine, state=state):
                    r = copy.deepcopy(self.r)
                    r.update(specimen=engine, identity=identity(engine), observation=state)
                    result = validate(self.root, r)
                    self.assertEqual((result['frames'], result['full_scale_samples'], result['physical']), (16, 32, 'HOLD'))

    def test_reject_mutations(self):
        edits = [lambda r: r.update(schema=True), lambda r: r.update(specimen='unknown'),
                 lambda r: r['identity'].update(pid='80B1'), lambda r: r['identity'].update(app_sha256='0'*64),
                 lambda r: r['identity'].update(artifact=0), lambda r: r['identity'].update(candidate='0'*40),
                 lambda r: r['identity'].update(bootloader_sha256='0'*64), lambda r: r['identity'].update(partition_sha256='0'*64),
                 lambda r: r.update(observation='PASS'), lambda r: r.update(board_alias=' '),
                 lambda r: r['evidence'].pop('cdc-transcript'), lambda r: r['evidence']['enumeration'].update(file='../x'),
                 lambda r: r['evidence']['enumeration'].update(file='CON.txt'), lambda r: r['evidence']['enumeration'].update(file='bad.'),
                 lambda r: r['evidence']['enumeration'].update(file='C:bad'), lambda r: r['evidence']['enumeration'].update(file='missing'),
                 lambda r: r['evidence']['enumeration'].update(sha256='0'*64), lambda r: r['evidence'].update(enumeration=r['evidence']['cdc-transcript'])]
        for i, edit in enumerate(edits):
            with self.subTest(i=i):
                r = copy.deepcopy(self.r); edit(r)
                with self.assertRaises(ValueError): validate(self.root, r)

    def test_wrong_format_and_truncation(self):
        p = self.root / self.r['evidence']['capture-wav']['file']
        good = p.read_bytes()
        for data in (good[:-1], good[:24] + (44100).to_bytes(4,'little') + good[28:]):
            p.write_bytes(data)
            self.r['evidence']['capture-wav']['sha256'] = sha_file(p)
            with self.assertRaises(ValueError): validate(self.root, self.r)

    def test_duplicate_keys(self):
        p = self.root / 'receipt.json'; p.write_text('{"schema":1,"schema":1}')
        with self.assertRaises(ValueError): read_json(p)

    def test_symlink(self):
        p = self.root / 'alias.txt'
        try: p.symlink_to(self.root / 'enumeration.txt')
        except (OSError, NotImplementedError): self.skipTest('symlink unavailable')
        self.r['evidence']['enumeration']['file'] = p.name
        with self.assertRaises(ValueError): validate(self.root, self.r)


if __name__ == '__main__': unittest.main()
