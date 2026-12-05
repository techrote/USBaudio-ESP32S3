#!/usr/bin/env python3
"""Run compiled-descriptor mutation regressions and write a JSON receipt."""

from __future__ import annotations

import argparse
import json
import sys
import unittest
from io import StringIO
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import test_descriptor_audit  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-revision", required=True)
    args = parser.parse_args()

    stream = StringIO()
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_descriptor_audit)
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    report = {
        "schema": "utl01-descriptor-mutation-tests-1",
        "verdict": "PASS" if result.wasSuccessful() else "FAIL",
        "source_revision": args.source_revision,
        "tests_run": result.testsRun,
        "failures": [f"{test.id()}\n{detail}" for test, detail in result.failures],
        "errors": [f"{test.id()}\n{detail}" for test, detail in result.errors],
        "skipped": [test.id() for test, _reason in result.skipped],
        "stdout": stream.getvalue(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(stream.getvalue(), end="")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
