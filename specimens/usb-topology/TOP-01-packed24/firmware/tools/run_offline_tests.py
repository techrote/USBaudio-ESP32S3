#!/usr/bin/env python3
"""Run and retain the TOP-01 host-oracle and firmware-tool offline suites."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    specimen_root = Path(__file__).resolve().parents[2]
    repository_root = specimen_root.parents[2]
    evidence_dir = specimen_root / "evidence" / "tests"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    suites = (
        ("host_oracle", specimen_root / "host"),
        ("firmware_tools", specimen_root / "firmware" / "tools" / "tests"),
    )
    results: dict[str, object] = {}
    failed = False
    for name, start_dir in suites:
        log_path = evidence_dir / f"{name}.log"
        command = [sys.executable, "-m", "unittest", "discover", "-s", str(start_dir), "-v"]
        completed = subprocess.run(
            command,
            cwd=repository_root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        log_path.write_text(completed.stdout, encoding="utf-8")
        match = re.search(r"Ran (\d+) tests? in ", completed.stdout)
        count = int(match.group(1)) if match else None
        suite_passed = completed.returncode == 0 and count is not None and "\nOK\n" in completed.stdout
        failed |= not suite_passed
        results[name] = {
            "command": command,
            "verdict": "PASS" if suite_passed else "FAIL",
            "tests_run": count,
            "return_code": completed.returncode,
            "log": log_path.relative_to(specimen_root).as_posix(),
            "log_sha256": sha256(log_path),
        }

    try:
        source_revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repository_root, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        source_revision = None

    source_paths = (
        "host/packed24_oracle.py",
        "host/test_packed24_oracle.py",
        "firmware/tools/check_transport_budget.py",
        "firmware/tools/extract_descriptors.py",
        "firmware/patches/apply_uac_buffer_safety_patch.py",
        "firmware/tools/run_offline_tests.py",
        "firmware/tools/write_build_receipt.py",
        "firmware/tools/tests/test_extract_descriptors.py",
        "firmware/tools/tests/test_component_patch.py",
        "firmware/tools/tests/test_build_receipt.py",
        "firmware/tools/tests/test_transport_budget.py",
    )
    receipt = {
        "schema": "techrote.usbaudio.top01.offline-tests.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "specimen": "TOP-01-packed24",
        "verdict": "FAIL" if failed else "PASS",
        "source_revision": source_revision,
        "source_files": {
            relative: sha256(specimen_root / relative) for relative in source_paths
        },
        "python": sys.version,
        "suites": results,
        "qualification_scope": "Offline host/oracle and firmware-tool tests only; no physical USB qualification.",
    }
    receipt_path = evidence_dir / "offline-test-receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": receipt["verdict"], "receipt": str(receipt_path)}))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
