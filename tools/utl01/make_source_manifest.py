#!/usr/bin/env python3
"""Record the exact source inputs for a UTL-01 firmware profile build."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _files(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    if not root.is_dir():
        raise SystemExit(f"source input does not exist: {root}")
    ignored = {"build", "build-speaker-core1", ".git", "__pycache__"}
    return sorted(
        (path for path in root.rglob("*")
         if path.is_file() and not any(part in ignored for part in path.relative_to(root).parts)),
        key=lambda path: path.as_posix().casefold(),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", required=True, type=Path)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--profile-input", action="append", default=[], type=Path,
                        help="profile-specific build input, relative to project-dir or repository root")
    parser.add_argument("--build-receipt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repository-root", type=Path,
                        help="explicit source repository root for isolated staging trees")
    args = parser.parse_args()

    project = args.project_dir.resolve()
    repo = args.repository_root.resolve() if args.repository_root else project.parents[3]
    input_roots = [
        project / "CMakeLists.txt",
        project / "dependencies.lock",
        project / "sdkconfig.defaults",
        project / "main",
        project / "managed_components" / "espressif__cmake_utilities",
        project / "managed_components" / "espressif__tinyusb",
        project / "managed_components" / "espressif__usb_device_uac",
        repo / "tools" / "utl01" / "apply_uac_lifecycle_patch.py",
        repo / "tools" / "utl01" / "make_source_manifest.py",
    ]
    for value in args.profile_input:
        path = value if value.is_absolute() else project / value
        if not path.exists():
            path = repo / value
        input_roots.append(path.resolve())

    files: dict[str, Path] = {}
    for root in input_roots:
        for path in _files(root):
            try:
                relative = path.resolve().relative_to(repo).as_posix()
            except ValueError as error:
                raise SystemExit(f"source input is outside the repository: {path}") from error
            files[relative] = path

    records = [
        {"path": name, "bytes": path.stat().st_size, "sha256": sha256(path)}
        for name, path in sorted(files.items())
    ]
    tree_digest = hashlib.sha256()
    for item in records:
        tree_digest.update(item["path"].encode("utf-8"))
        tree_digest.update(b"\0")
        tree_digest.update(item["sha256"].encode("ascii"))
        tree_digest.update(b"\n")

    try:
        revision = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"cannot identify repository HEAD: {error}") from error

    receipt_path = args.build_receipt.resolve()
    if not receipt_path.is_file():
        raise SystemExit(f"build receipt does not exist: {receipt_path}")
    build_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    application = build_receipt.get("artifacts", {}).get("application", {})
    if not application.get("sha256"):
        raise SystemExit("build receipt has no application SHA-256")

    result = {
        "schema": "utl01-target-source-manifest-1",
        "profile": args.profile,
        "source_revision": revision,
        "source_tree_sha256": tree_digest.hexdigest(),
        "source_file_count": len(records),
        "source_files": records,
        "build_receipt": {
            "path": receipt_path.name,
            "sha256": sha256(receipt_path),
            "application_sha256": application["sha256"],
            "application_bytes": application.get("bytes"),
        },
        "scope": "Hash-addressed repo source/config inputs for this profile; generated sdkconfig and compiler/toolchain identity remain separate build-receipt inputs.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in (
        "schema", "profile", "source_revision", "source_tree_sha256",
        "source_file_count", "build_receipt",
    )}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
