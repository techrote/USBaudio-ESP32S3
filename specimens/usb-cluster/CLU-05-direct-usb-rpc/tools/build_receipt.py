#!/usr/bin/env python3
"""Write a small provenance receipt for one CLU-05 ESP-IDF build."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def run_text(args: list[str], *, cwd: Path | None = None) -> str | None:
    try:
        result = subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def artifact(path: Path, root: Path) -> dict[str, object] | None:
    if not path.is_file():
        return None
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", required=True, type=Path)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    repository = args.repository.resolve()
    project = args.project.resolve()
    output = args.output.resolve()
    try:
        project_relative = project.relative_to(repository).as_posix()
    except ValueError:
        parser.error("--project must be under --repository")

    idf_path_value = os.environ.get("IDF_PATH")
    idf_path = Path(idf_path_value).resolve() if idf_path_value else None
    idf_commit = run_text(["git", "-C", str(idf_path), "rev-parse", "HEAD"]) if idf_path and idf_path.is_dir() else None
    worktree_status = run_text([
        "git", "-C", str(repository), "status", "--porcelain", "--untracked-files=all"
    ])
    if worktree_status:
        parser.error("build receipts require a clean source worktree; commit source changes and keep build evidence outside it")
    source_commit = run_text(["git", "-C", str(repository), "rev-parse", "HEAD"])
    source_tree = run_text(["git", "-C", str(repository), "rev-parse", "HEAD^{tree}"])
    idf_version = run_text([sys.executable, str(idf_path / "tools" / "idf.py"), "--version"]) if idf_path and idf_path.is_dir() else None
    compiler = run_text(["xtensa-esp32s3-elf-gcc", "--version"])

    build = project / "build"
    app_name = f"clu05_{project.name}"
    candidates = [
        build / f"{app_name}.bin",
        build / f"{app_name}.elf",
        build / f"{app_name}.map",
        build / "bootloader" / "bootloader.bin",
        build / "partition_table" / "partition-table.bin",
        project / "sdkconfig",
        project / "dependencies.lock",
    ]
    artifacts = [item for path in candidates if (item := artifact(path, repository)) is not None]
    if not any(item["path"].endswith(f"/{app_name}.bin") for item in artifacts):
        parser.error(f"no application image found under {build}")

    receipt = {
        "schema": "usbaudio-build-receipt/1",
        "candidate": "CLU-05-direct-usb-rpc",
        "project": project_relative,
        "target": "esp32s3",
        "source": {"commit": source_commit, "tree": source_tree},
        "sdk": {"version": idf_version, "git_commit": idf_commit},
        "compiler": compiler.splitlines()[0] if compiler else None,
        "qualification": {"software_build": "PASS", "physical_usb": "NOT-RUN"},
        "artifacts": artifacts,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
