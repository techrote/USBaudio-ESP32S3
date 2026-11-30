"""Identify a checkout or verify the source snapshot in an extracted delivery."""
import hashlib
import json
import pathlib
import re
import subprocess


def source_identity(root):
    root = pathlib.Path(root).resolve()
    manifest_path = root / "source-manifest.json"
    # An extracted delivery may sit inside an unrelated Git checkout. Its own
    # manifest takes precedence over any ancestor repository's identity.
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text())
        assert manifest["schema"] == "usb-fx-source-snapshot-v1"
        assert re.fullmatch(r"[0-9a-f]{40}", manifest["source_commit"])
        assert manifest["files"], "Empty source manifest"
        changed = []
        for name, expected in manifest["files"].items():
            rel = pathlib.PurePosixPath(name)
            assert not rel.is_absolute() and ".." not in rel.parts, name
            assert re.fullmatch(r"[0-9a-f]{64}", expected), name
            path = root / pathlib.Path(name)
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                changed.append(name)
        return {"source_commit": manifest["source_commit"],
                "source_kind": "delivery-snapshot",
                "working_tree_dirty": bool(changed), "changed_source_files": changed,
                "source_files_modified": bool(changed),
                "source_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest()}
    top = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=root, text=True).strip()
    if pathlib.Path(top).resolve() != root:
        raise RuntimeError("Source must be its own Git checkout or contain source-manifest.json")
    return {"source_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
            "source_kind": "git-checkout",
            "source_files_modified": bool(subprocess.check_output(
                ["git", "diff", "--name-only", "HEAD", "--"], cwd=root)),
            "working_tree_dirty": bool(subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=root))}
