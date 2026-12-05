#!/usr/bin/env python3
"""Verify a UTL evidence ZIP against its committed manifest; optionally restore WAVs."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath


def digest_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(archive: Path, manifest: dict, destination: Path | None = None) -> int:
    expected = manifest["archive"]
    if archive.stat().st_size != expected["bytes"] or digest_file(archive) != expected["sha256"]:
        raise ValueError("archive byte length or SHA-256 differs from the manifest")
    records = manifest["files"]
    names = [record["path"] for record in records]
    if len(names) != len(set(names)):
        raise ValueError("duplicate manifest path")
    for name in names:
        path = PurePosixPath(name)
        if (path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name
                or not name.startswith("evidence/UTL-01/physical/") or path.suffix != ".wav"):
            raise ValueError("manifest path is outside the physical WAV evidence tree")
    with zipfile.ZipFile(archive) as bundle:
        if sorted(bundle.namelist()) != sorted(names):
            raise ValueError("archive contents differ from the manifest")
        for record in records:
            info = bundle.getinfo(record["path"])
            if info.file_size != record["bytes"]:
                raise ValueError("archive entry length differs from the manifest")
            with bundle.open(info) as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != record["sha256"]:
                raise ValueError("archive entry SHA-256 differs from the manifest")
        if destination is not None:
            base = destination.resolve()
            for record in records:
                target = base.joinpath(*PurePosixPath(record["path"]).parts)
                if not target.resolve().is_relative_to(base):
                    raise ValueError("restore path escapes destination")
                if target.exists() and digest_file(target) != record["sha256"]:
                    raise ValueError("refusing to replace an existing file with different bytes")
            for record in records:
                target = base.joinpath(*PurePosixPath(record["path"]).parts)
                if target.exists():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = None
                try:
                    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
                        temporary = Path(out.name)
                        with bundle.open(record["path"]) as stream:
                            shutil.copyfileobj(stream, out)
                    if digest_file(temporary) != record["sha256"]:
                        raise ValueError("restored temporary file failed SHA-256")
                    temporary.replace(target)
                finally:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
    return len(records)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--restore-to", type=Path, help="repository root; omitted for verification only")
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        count = verify(args.archive, manifest, args.restore_to)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(json.dumps({"verdict": "FAIL", "error": str(error)}))
        return 1
    print(json.dumps({"verdict": "PASS", "verified_files": count, "restored": args.restore_to is not None}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
