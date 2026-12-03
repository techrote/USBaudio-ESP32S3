#!/usr/bin/env python3
"""Copy build-only ESP32-S3 artifacts and write hash-bound toolchain receipts."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime, timezone


FIRMWARE = Path(__file__).resolve().parents[1]
ROOT = FIRMWARE.parent
EVIDENCE = ROOT / "evidence" / "build" / "esp32s3"
EXPECTED_IDF = "880a203ae603d08a94d06aa01e0d6761958e5e9e"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def text_command(args: list[str]) -> str:
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT).strip()
    except Exception as exc:  # The missing executable is retained as a visible receipt value.
        return f"NOT-AVAILABLE: {exc}"


def main() -> int:
    idf_path = Path(os.environ.get("IDF_PATH", ""))
    if not idf_path.is_dir():
        raise SystemExit("IDF_PATH is unset or does not exist; export the pinned ESP-IDF first")
    idf_commit = text_command(["git", "-C", str(idf_path), "rev-parse", "HEAD"])
    if idf_commit != EXPECTED_IDF:
        raise SystemExit(f"Expected ESP-IDF {EXPECTED_IDF}, found {idf_commit}")

    build = FIRMWARE / "build"
    sources = [
        FIRMWARE / "CMakeLists.txt",
        FIRMWARE / "sdkconfig.defaults",
        FIRMWARE / "main" / "CMakeLists.txt",
        FIRMWARE / "main" / "idf_component.yml",
        FIRMWARE / "main" / "app_main.c",
        FIRMWARE / "main" / "cmp01_protocol.c",
        FIRMWARE / "main" / "cmp01_protocol.h",
    ]
    digest = hashlib.sha256()
    for source in sorted(sources):
        digest.update(source.relative_to(ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(source.read_bytes())
        digest.update(b"\0")

    artifact_sources = {
        "application.bin": build / "cmp01_cdc_fir.bin",
        "application.elf": build / "cmp01_cdc_fir.elf",
        "application.map": build / "cmp01_cdc_fir.map",
        "bootloader.bin": build / "bootloader" / "bootloader.bin",
        "partition-table.bin": build / "partition_table" / "partition-table.bin",
        "flasher_args.json": build / "flasher_args.json",
        "sdkconfig": FIRMWARE / "sdkconfig",
        "dependencies.lock": FIRMWARE / "dependencies.lock",
        "configuration_descriptor.bin": EVIDENCE / "configuration_descriptor.bin",
        "device_descriptor.bin": EVIDENCE / "device_descriptor.bin",
        "usb-profile.json": EVIDENCE / "usb-profile.json",
    }
    missing = [str(path) for path in artifact_sources.values() if not path.is_file()]
    if missing:
        raise SystemExit("Missing expected ESP-IDF build outputs:\n" + "\n".join(missing))

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    copied = {}
    for name, source in artifact_sources.items():
        destination = EVIDENCE / name
        if source.resolve() != destination.resolve():
            shutil.copy2(source, destination)
        copied[name] = {"bytes": destination.stat().st_size, "sha256": sha256(destination)}

    compiler_name = "xtensa-esp-elf-gcc"
    compiler_path = shutil.which(compiler_name)
    compiler = text_command([compiler_path, "--version"]) if compiler_path else "NOT-AVAILABLE"
    try:
        revision = text_command(["git", "-C", str(ROOT.parent.parent.parent), "rev-parse", "HEAD"])
    except Exception:
        revision = "NOT-RECORDED"

    receipt = {
        "specimen": "CMP-01",
        "qualification": "BUILD-REPRODUCED; no device executed",
        "target": "esp32s3",
        "esp_idf": {"version": "5.5.6", "commit": idf_commit},
        "component_lock_sha256": sha256(FIRMWARE / "dependencies.lock"),
        "component_manifest_sha256": sha256(FIRMWARE / "main" / "idf_component.yml"),
        "build_source_sha256": digest.hexdigest(),
        "repository_head": revision,
        "compiler": compiler,
        "usb_class": "CDC-ACM default descriptors from pinned Espressif TinyUSB wrapper",
        "artifacts": copied,
        "flashing": "NOT-PERFORMED",
        "physical_usb": "NOT-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    receipt_path = EVIDENCE / "build-receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    sums = [f"{entry['sha256']}  {name}" for name, entry in sorted(copied.items())]
    sums.append(f"{sha256(receipt_path)}  build-receipt.json")
    (EVIDENCE / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
