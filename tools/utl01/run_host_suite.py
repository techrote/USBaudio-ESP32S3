#!/usr/bin/env python3
"""Run the offline UTL-01 Python/native suites and write JSON receipts."""

from __future__ import annotations

import argparse
import io
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    specimen = root / "specimens" / "utilities" / "UTL-01-sequence-signal"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", help="C++17 compiler executable")
    parser.add_argument("--skip-native", action="store_true", help="run only the Python/offline suite")
    parser.add_argument("--flags", default="-std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-revision", default="unknown")
    args = parser.parse_args()
    if not args.compiler and not args.skip_native:
        parser.error("--compiler is required unless --skip-native is set")
    args.output.mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(specimen))
    sys.path.insert(0, str(root / "tools" / "utl01"))
    suite = unittest.TestSuite()
    suite.addTests(unittest.defaultTestLoader.discover(
        str(specimen / "tests"), top_level_dir=str(specimen)
    ))
    suite.addTests(unittest.defaultTestLoader.discover(
        str(root / "tools" / "utl01"), pattern="test_*.py", top_level_dir=str(root / "tools" / "utl01")
    ))
    py_stream = io.StringIO()
    py_result = unittest.TextTestRunner(stream=py_stream, verbosity=2).run(suite)
    python_report = {
        "verdict": "PASS" if py_result.wasSuccessful() else "FAIL",
        "tests_run": py_result.testsRun,
        "failures": [f"{test.id()}\n{detail}" for test, detail in py_result.failures],
        "errors": [f"{test.id()}\n{detail}" for test, detail in py_result.errors],
        "skipped": [test.id() for test, _reason in py_result.skipped],
        "stdout": py_stream.getvalue(),
    }
    (args.output / "python-tests.json").write_text(
        json.dumps(python_report, indent=2) + "\n", encoding="utf-8"
    )
    print(py_stream.getvalue(), end="")

    if args.skip_native:
        native_ok = True
        native_report = {"verdict": "NOT-RUN", "reason": "native C++ suite was omitted for the Python-only host job"}
    else:
        with tempfile.TemporaryDirectory(prefix="utl01-native-") as temporary:
            executable = Path(temporary) / ("utl01-tests.exe" if sys.platform == "win32" else "utl01-tests")
            compile_command = [
                args.compiler,
                *shlex.split(args.flags),
                str(specimen / "tests.cpp"),
                "-o",
                str(executable),
            ]
            compile_result = subprocess.run(compile_command, capture_output=True, text=True, check=False)
            run_result = None
            if compile_result.returncode == 0:
                run_result = subprocess.run([str(executable)], capture_output=True, text=True, check=False)
            version_result = subprocess.run([args.compiler, "--version"], capture_output=True, text=True, check=False)

        native_ok = compile_result.returncode == 0 and run_result is not None and run_result.returncode == 0
        native_report = {
            "verdict": "PASS" if native_ok else "FAIL",
            "compiler": args.compiler,
            "compiler_version": (version_result.stdout or version_result.stderr).splitlines()[:2],
            "flags": shlex.split(args.flags),
            "compile_exit_code": compile_result.returncode,
            "compile_stdout": compile_result.stdout,
            "compile_stderr": compile_result.stderr,
            "run_exit_code": run_result.returncode if run_result else None,
            "run_stdout": run_result.stdout if run_result else "",
            "run_stderr": run_result.stderr if run_result else "",
        }
    (args.output / "native-tests.json").write_text(
        json.dumps(native_report, indent=2) + "\n", encoding="utf-8"
    )
    print(native_report.get("run_stdout", ""), end="")

    receipt = {
        "schema": "utl01-offline-test-receipt-1",
        "source_revision": args.source_revision,
        "verdict": "PASS" if py_result.wasSuccessful() and native_ok else "FAIL",
        "validation_scope": "python-only" if args.skip_native else "python-and-native",
        "python": {key: value for key, value in python_report.items() if key != "stdout"},
        "native": {key: value for key, value in native_report.items() if key not in ("compile_stdout", "compile_stderr", "run_stdout", "run_stderr")},
    }
    (args.output / "offline-tests.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
    )
    return 0 if receipt["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
