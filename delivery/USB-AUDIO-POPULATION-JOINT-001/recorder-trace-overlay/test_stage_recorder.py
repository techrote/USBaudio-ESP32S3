"""Exercise the real Git object path on a disposable synthetic repository."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import stage_recorder as s


class StageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Synthetic Test')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'core.autocrlf', 'false')
        self.donor = {}
        self.overlay = {}
        for name in s.DONOR_PINS:
            data = ('donor:' + name + '\r\n').encode()
            self.put(s.DROOT + name, data)
            self.donor[name] = s.blob(data)
        self.git('add', '.')
        self.git('commit', '-qm', 'donor')
        self.dref = self.git('rev-parse', 'HEAD').strip().decode()
        for name, (path, _) in s.OVERLAY_PINS.items():
            data = ('overlay:' + name + '\n').encode()
            self.put(s.OROOT + path, data)
            self.overlay[name] = (path, s.blob(data))
        self.git('add', '.')
        self.git('commit', '-qm', 'overlay')
        self.oref = self.git('rev-parse', 'HEAD').strip().decode()
        self.pins = patch.multiple(s, DONOR=self.dref, OVERLAY=self.oref,
                                   DONOR_PINS=self.donor, OVERLAY_PINS=self.overlay)
        self.pins.start()
        self.addCleanup(self.pins.stop)

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], timeout=20)

    def put(self, path, data):
        p = self.repo / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def test_exact_objects_not_dirty_worktree(self):
        self.put(s.DROOT + 'Program.cs', b'dirty donor')
        self.put(s.OROOT + 'Program.cs.overlay', b'dirty overlay')
        before = self.git('status', '--porcelain')
        dest = self.root / 'fresh'
        receipt = s.stage(self.repo, dest)
        self.assertEqual(len(receipt['inputs']), 10)
        self.assertEqual(len(receipt['outputs']), 8)
        self.assertEqual((dest / 'Program.cs').read_bytes(), b'overlay:Program.cs\n')
        self.assertEqual((dest / 'CaptureQualification.cs').read_bytes(), b'donor:CaptureQualification.cs\r\n')
        self.assertEqual(before, self.git('status', '--porcelain'))
        for name, item in receipt['outputs'].items():
            self.assertEqual(hashlib.sha256((dest / name).read_bytes()).hexdigest(), item['sha256'])
        self.assertEqual(json.loads((dest / 'source-stage.json').read_text()), receipt)
        self.assertEqual(receipt['native_build'], 'NOT-RUN')
        self.assertEqual(receipt['physical'], 'HOLD')

    def test_wrong_overwritten_donor_pin(self):
        self.donor['Program.cs'] = '0' * 40
        dest = self.root / 'fresh'
        with self.assertRaisesRegex(ValueError, 'pin mismatch'):
            s.stage(self.repo, dest)
        self.assertFalse(dest.exists())

    def test_wrong_overlay_pin(self):
        self.overlay['PacketTrace.cs'] = ('PacketTrace.cs', '0' * 40)
        dest = self.root / 'fresh'
        with self.assertRaisesRegex(ValueError, 'pin mismatch'):
            s.stage(self.repo, dest)
        self.assertFalse(dest.exists())

    def test_existing_destination_refused(self):
        dest = self.root / 'fresh'
        dest.mkdir()
        (dest / 'sentinel').write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            s.stage(self.repo, dest)
        self.assertEqual(list(dest.iterdir()), [dest / 'sentinel'])
        self.assertEqual((dest / 'sentinel').read_bytes(), b'original')

    def test_destination_inside_repo_refused(self):
        dest = self.repo / 'fresh'
        with self.assertRaisesRegex(ValueError, 'outside'):
            s.stage(self.repo, dest)
        self.assertFalse(dest.exists())

    def test_missing_object_refused(self):
        dest = self.root / 'fresh'
        with patch.object(s, 'OVERLAY', '0' * 40):
            with self.assertRaises(subprocess.CalledProcessError):
                s.stage(self.repo, dest)
        self.assertFalse(dest.exists())


if __name__ == '__main__':
    unittest.main()
