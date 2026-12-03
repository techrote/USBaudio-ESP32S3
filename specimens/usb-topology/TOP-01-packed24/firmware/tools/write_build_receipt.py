#!/usr/bin/env python3
"""Write source and firmware hashes for one TOP-01 ESP-IDF build."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PINNED_IDF = "880a203ae603d08a94d06aa01e0d6761958e5e9e"
PROJECT = "top01_packed24"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_text(*args: str, cwd: Path) -> str | None:
    try:
        return subprocess.check_output(["git", *args], cwd=cwd, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def parse_sdkconfig(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
            result[key] = value.strip('"')
    return result


def source_inventory(specimen_root: Path) -> tuple[dict[str, str], str]:
    excluded = {"build", "managed_components", "__pycache__", "node_modules"}
    files: dict[str, str] = {}
    for path in sorted(specimen_root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(specimen_root)
        parts = set(relative.parts)
        if parts & excluded:
            continue
        if relative.parts[:2] in {("evidence", "build"), ("evidence", "tests")}:
            continue
        if any(part.startswith("build-") for part in relative.parts):
            continue
        if path.name.startswith("sdkconfig") and path.name != "sdkconfig.defaults" and not path.name.endswith(".defaults"):
            continue
        if path.suffix in {".bin", ".elf", ".map", ".pyc"}:
            continue
        files[relative.as_posix()] = sha256(path)
    tree_hash = hashlib.sha256(
        "".join(f"{name}\0{digest}\n" for name, digest in files.items()).encode("utf-8")
    ).hexdigest()
    return files, tree_hash


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print("usage: write_build_receipt.py BUILD_DIR PROFILE OUTPUT_DIR", file=sys.stderr)
        return 2
    build_dir = Path(argv[1]).resolve()
    profile = argv[2]
    output_dir = Path(argv[3]).resolve()
    firmware_dir = build_dir.parent
    specimen_root = firmware_dir.parent
    repo_root_text = git_text("rev-parse", "--show-toplevel", cwd=specimen_root)
    repo_root = Path(repo_root_text) if repo_root_text else specimen_root
    output_dir.mkdir(parents=True, exist_ok=True)
    built_application = build_dir / f"{PROJECT}.bin"
    retained_application = output_dir / f"{PROJECT}.bin"
    if not built_application.is_file():
        print(f"missing build evidence: application_bin ({built_application})", file=sys.stderr)
        return 1
    shutil.copyfile(built_application, retained_application)

    artifact_candidates = {
        "application_bin": retained_application,
        "elf": build_dir / f"{PROJECT}.elf",
        "sdkconfig": firmware_dir / f"sdkconfig.{profile}",
        "dependencies_lock": firmware_dir / "dependencies.lock",
        "compiled_descriptors": output_dir / "descriptors.json",
        "transport_budget": output_dir / "transport-budget.json",
    }
    missing = [name for name, path in artifact_candidates.items() if not path.is_file()]
    if missing:
        print("missing build evidence: " + ", ".join(missing), file=sys.stderr)
        return 1

    source_files, source_tree_sha = source_inventory(specimen_root)
    sdk = parse_sdkconfig(artifact_candidates["sdkconfig"])
    compile_database = build_dir / "compile_commands.json"
    main_compile_flags: list[str] = []
    if compile_database.is_file():
        commands = json.loads(compile_database.read_text(encoding="utf-8"))
        for entry in commands:
            if entry.get("file", "").replace("\\", "/").endswith("/main/main.c"):
                command = entry.get("command", "")
                main_compile_flags = [token for token in command.split() if token.startswith("-O")]
                break

    artifacts: dict[str, dict[str, Any]] = {}
    for name, path in artifact_candidates.items():
        artifacts[name] = {
            "path": path.relative_to(specimen_root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        }

    receipt = {
        "schema": "techrote.usbaudio.top01.build-receipt.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "specimen": "TOP-01-packed24",
        "build_profile": profile,
        "qualification": {
            "build": "PASS",
            "host_oracle": "NOT-RUN",
            "physical_usb": "NOT-RUN",
        },
        "source": {
            "repository": "https://github.com/techrote/USBaudio-ESP32S3",
            "base_revision": git_text("rev-parse", "HEAD", cwd=repo_root),
            "source_tree_sha256": source_tree_sha,
            "files": source_files,
        },
        "toolchain": {
            "idf_version": "5.5.6",
            "idf_commit": PINNED_IDF,
            "target": "esp32s3",
            "optimization_kconfig": "PERF",
            "main_compile_optimization_flags": main_compile_flags,
        },
        "profile": {
            "sample_rate_hz": int(sdk.get("CONFIG_UAC_SAMPLE_RATE", "0")),
            "channels": 2,
            "valid_bits": int(sdk.get("CONFIG_UAC_BIT_RESOLUTION", "0")),
            "subslot_bytes": int(sdk.get("CONFIG_UAC_BYTES_PER_SAMPLE", "0")),
            "sequence_generator": sdk.get("CONFIG_TOP01_CAPTURE_SEQUENCE", "n") == "y",
        },
        "dependencies_lock_sha256": sha256(artifact_candidates["dependencies_lock"]),
        "artifacts": artifacts,
        "physical_usb_claim": "NOT-RUN; descriptor ELF evidence is not an on-wire capture",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = output_dir / "build-receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": "PASS", "receipt": str(receipt_path), "source_tree_sha256": source_tree_sha}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
