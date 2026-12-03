#!/usr/bin/env python3
"""Run portable host tests and the C protocol witness when a native compiler exists."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "host"
EVIDENCE = ROOT / "evidence" / "tests"


def main() -> int:
    started = time.time()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    os.chdir(HOST)
    suite = unittest.defaultTestLoader.discover(str(HOST / "tests"), pattern="test_*.py")
    stream = open(EVIDENCE / "python-tests.log", "w", encoding="utf-8")
    runner = unittest.TextTestRunner(stream=stream, verbosity=2)
    result = runner.run(suite)
    stream.close()

    c_status = "NOT-RUN: native C compiler unavailable"
    compiler = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if compiler:
        with tempfile.TemporaryDirectory(prefix="cmp01-c-") as temp_dir:
            executable = Path(temp_dir) / "cmp01-conformance"
            build = subprocess.run([
                compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                str(ROOT / "firmware" / "main" / "cmp01_protocol.c"),
                str(HOST / "firmware_conformance.c"),
                "-I", str(ROOT / "firmware" / "main"), "-o", str(executable),
            ], capture_output=True, text=True)
            (EVIDENCE / "c-build.log").write_text(build.stdout + build.stderr, encoding="utf-8")
            if build.returncode == 0:
                run = subprocess.run([str(executable)], capture_output=True, text=True)
                c_status = run.stdout.strip() if run.returncode == 0 else "FAILED: " + run.stderr.strip()
                (EVIDENCE / "c-conformance.log").write_text(
                    run.stdout + run.stderr, encoding="utf-8"
                )
            else:
                c_status = "FAILED: native C compile"

    files = [
        ROOT / "firmware" / "main" / "cmp01_protocol.c",
        ROOT / "firmware" / "main" / "cmp01_protocol.h",
        HOST / "cmp01" / "protocol.py",
        HOST / "tests" / "test_protocol.py",
        HOST / "tests" / "test_client.py",
        HOST / "firmware_conformance.c",
    ]
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    receipt = {
        "specimen": "CMP-01",
        "test_source_sha256": digest.hexdigest(),
        "python": sys.version.split()[0],
        "python_tests": {"run": result.testsRun, "failures": len(result.failures),
                         "errors": len(result.errors)},
        "native_c_conformance": c_status,
        "started_unix": started,
        "host_execution_only": True,
        "physical_usb_status": "NOT-RUN",
    }
    (EVIDENCE / "offline-test-receipt.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(receipt, indent=2))
    return 0 if result.wasSuccessful() and not c_status.startswith("FAILED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
