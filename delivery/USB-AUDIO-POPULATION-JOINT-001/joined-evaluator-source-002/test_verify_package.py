import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from verify_package import verify, SCHEMA, MANIFEST


def row(path, data):
    return dict(path=path, bytes=len(data), blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest(), sha256=hashlib.sha256(data).hexdigest())


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.p = self.root / 'tools' / 'probe.py'
        self.p.parent.mkdir()
        self.p.write_bytes(b'example\n')
        self.m = dict(schema=SCHEMA, physical='HOLD', native_build='NOT-RUN', files=[row('tools/probe.py', self.p.read_bytes())])
        self.save()

    def save(self):
        (self.root / MANIFEST).write_text(json.dumps(self.m), encoding='utf-8')

    def rejected(self):
        with self.assertRaises((ValueError, OSError)):
            verify(self.root)

    def test_valid_and_cli(self):
        self.assertEqual(verify(self.root)['files'], 1)
        command = [sys.executable, '-B', str(Path(__file__).with_name('verify_package.py')), str(self.root)]
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.p.write_bytes(b'Example\n')
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 2)

    def test_mutated(self):
        self.p.write_bytes(b'Example\n')
        self.rejected()

    def test_missing(self):
        self.p.unlink()
        self.rejected()

    def test_extra(self):
        (self.root / 'extra').write_bytes(b'x')
        self.rejected()

    def test_extra_dir(self):
        (self.root / 'extra').mkdir()
        self.rejected()

    def test_bad_paths(self):
        for name in ('../x', '/x', 'tools\\probe.py', 'tools//x', 'tools/NUL.py', 'tools/a.', 'tools/x:ads'):
            with self.subTest(name=name):
                self.m['files'][0]['path'] = name
                self.save()
                self.rejected()

    def test_case_and_duplicate(self):
        original = self.m['files'][0]
        for name in ('tools/probe.py', 'Tools/other.py', 'tools/PROBE.py', MANIFEST):
            with self.subTest(name=name):
                self.m['files'] = [original, row(name, b'x')]
                self.save()
                self.rejected()

    def test_symlink(self):
        self.p.unlink()
        self.p.symlink_to(self.root / MANIFEST)
        self.rejected()

    def test_duplicate_key(self):
        (self.root / MANIFEST).write_text('{"schema":"x","schema":"y"}')
        self.rejected()

    def test_scope(self):
        self.m['physical'] = 'PASS'
        self.save()
        self.rejected()


if __name__ == '__main__':
    unittest.main()
