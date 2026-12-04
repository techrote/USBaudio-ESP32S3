#!/usr/bin/env python3
"""Analyze a saved TTS CDC transcript without treating STATUS as USB proof."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from status_telemetry import analyze_lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path, help="saved output from tools/tts/tts_serial.py")
    parser.add_argument("--json-out", type=Path, help="write structured analysis to this file")
    args = parser.parse_args(argv)
    try:
        raw = args.transcript.read_bytes()
        text = raw.decode("utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"could not read UTF-8 transcript: {exc}", file=sys.stderr)
        return 2

    report = analyze_lines(text.splitlines())
    report["source"] = {
        "path": str(args.transcript),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    rendered = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered, encoding="utf-8")
    sys.stdout.write(rendered)
    if report["status"] == "FAIL":
        return 1
    if report["status"] == "INCONCLUSIVE":
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
