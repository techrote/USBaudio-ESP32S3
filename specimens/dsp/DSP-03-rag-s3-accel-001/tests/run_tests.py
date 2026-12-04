#!/usr/bin/env python3
"""Run offline capture integrity tests and emit a machine-readable receipt."""
import json
import sys
import unittest
from pathlib import Path


def main():
    test_dir = Path(__file__).resolve().parent
    suite = unittest.defaultTestLoader.discover(str(test_dir), pattern="test_*.py")
    result = unittest.TestResult()
    suite.run(result)
    failures = [
        {"test": test.id(), "traceback": traceback}
        for test, traceback in result.failures
    ]
    errors = [
        {"test": test.id(), "traceback": traceback}
        for test, traceback in result.errors
    ]
    receipt = {
        "suite": "DSP-03 capture integrity",
        "tests_run": result.testsRun,
        "failures": failures,
        "errors": errors,
        "skipped": [test.id() for test, _reason in result.skipped],
        "outcome": "PASS" if result.wasSuccessful() else "FAIL",
    }
    output = json.dumps(receipt, indent=2) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(output, encoding="utf-8")
    sys.stdout.write(output)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
