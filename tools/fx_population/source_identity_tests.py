#!/usr/bin/env python3
"""Regression tests for archive identity, including an unrelated Git ancestor."""
import hashlib
import json
import pathlib
import subprocess
import tempfile
import unittest

from source_identity import source_identity


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.parent = pathlib.Path(self.temp.name)
        self.root = self.parent / "delivery"
        self.root.mkdir()
        self.payload = self.root / "example.cpp"
        self.payload.write_text("// synthetic unit-test fixture\n")
        self.manifest = {"schema": "usb-fx-source-snapshot-v1", "source_commit": "a" * 40,
                         "files": {"example.cpp": hashlib.sha256(self.payload.read_bytes()).hexdigest()}}
        self.save()

    def save(self):
        (self.root / "source-manifest.json").write_text(json.dumps(self.manifest))

    def test_original_archive(self):
        identity = source_identity(self.root)
        self.assertEqual(identity["source_commit"], "a" * 40)
        self.assertFalse(identity["working_tree_dirty"])

    def test_ancestor_git_does_not_replace_archive_identity(self):
        subprocess.run(["git", "init", "-q", str(self.parent)], check=True)
        self.assertEqual(source_identity(self.root)["source_kind"], "delivery-snapshot")

    def test_modified_source_is_dirty(self):
        self.payload.write_text("// edited unit-test fixture\n")
        identity = source_identity(self.root)
        self.assertTrue(identity["working_tree_dirty"])
        self.assertEqual(identity["changed_source_files"], ["example.cpp"])

    def test_missing_source_is_dirty(self):
        self.payload.unlink()
        self.assertTrue(source_identity(self.root)["working_tree_dirty"])

    def test_manifest_cannot_read_outside_snapshot(self):
        self.manifest["files"] = {"../outside": "0" * 64}
        self.save()
        with self.assertRaises(AssertionError):
            source_identity(self.root)

    def test_empty_manifest_is_not_source_evidence(self):
        self.manifest["files"] = {}
        self.save()
        with self.assertRaises(AssertionError):
            source_identity(self.root)


if __name__ == "__main__":
    unittest.main()
