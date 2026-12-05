"""Recovery must reject corrupt data and escaping paths before extracting files."""
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

from verify_evidence_archive import digest_file, verify


class EvidenceArchiveTests(unittest.TestCase):
    def make_archive(self, root, name="evidence/UTL-01/physical/test.wav"):
        archive = root / "fixture.zip"
        payload = b"RIFF synthetic recovery fixture"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr(name, payload)
        manifest = {
            "archive": {"bytes": archive.stat().st_size, "sha256": digest_file(archive)},
            "files": [{"path": name, "bytes": len(payload),
                       "sha256": hashlib.sha256(payload).hexdigest()}],
        }
        return archive, manifest

    def test_valid_archive_restores_exact_bytes_and_can_be_verified_again(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest = self.make_archive(root)
            self.assertEqual(verify(archive, manifest, root / "restore"), 1)
            self.assertEqual(verify(archive, manifest, root / "restore"), 1)
            restored = root / "restore" / manifest["files"][0]["path"]
            self.assertEqual(digest_file(restored), manifest["files"][0]["sha256"])

    def test_wrong_archive_or_entry_hash_is_rejected_without_writing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest = self.make_archive(root)
            for key in ("archive", "entry"):
                if key == "archive":
                    manifest["archive"]["sha256"] = "0" * 64
                else:
                    manifest["archive"]["sha256"] = digest_file(archive)
                    manifest["files"][0]["sha256"] = "0" * 64
                with self.assertRaises(ValueError):
                    verify(archive, manifest, root / "restore")
                self.assertFalse((root / "restore").exists())

    def test_path_traversal_and_duplicate_entries_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest = self.make_archive(root, "../escape.wav")
            with self.assertRaises(ValueError):
                verify(archive, manifest, root / "restore")
            archive, manifest = self.make_archive(root)
            manifest["files"].append(dict(manifest["files"][0]))
            with self.assertRaises(ValueError):
                verify(archive, manifest)

    def test_existing_different_file_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest = self.make_archive(root)
            target = root / "restore" / manifest["files"][0]["path"]
            target.parent.mkdir(parents=True)
            target.write_bytes(b"other evidence")
            with self.assertRaises(ValueError):
                verify(archive, manifest, root / "restore")
            self.assertEqual(target.read_bytes(), b"other evidence")


if __name__ == "__main__":
    unittest.main()
