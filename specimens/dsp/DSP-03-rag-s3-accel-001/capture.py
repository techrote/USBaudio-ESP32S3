#!/usr/bin/env python3
"""Extract and strictly validate one complete target benchmark boot log."""
import argparse
import hashlib
import json
from pathlib import Path

from budget import validate_text

PREFIXES = (
    "META,", "SCHEMA,", "CHECK,", "QUALITY,", "BENCH,", "RAW,", "CYCLES,",
    "CORE,", "HEAP,", "SKIP,", "MEMORY_FAIL,", "SUMMARY,", "END",
)


def extract_records(log_text):
    lines = log_text.splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith("META,")]
    if len(starts) != 1:
        raise ValueError("Require exactly one META line (capture one fresh boot)")
    start = starts[0]
    ends = [index for index in range(start, len(lines)) if lines[index] == "END"]
    if len(ends) != 1:
        raise ValueError("Require exactly one END line after META")
    records = [line for line in lines[start:ends[0] + 1] if line.startswith(PREFIXES)]
    if not records or records[0] != lines[start] or records[-1] != "END":
        raise ValueError("Capture did not retain its META-to-END record boundaries")
    return "\n".join(records) + "\n"


def run(log_path, output_path):
    """Write the sanitized candidate even on validation failure for diagnosis."""
    log_path = Path(log_path)
    output_path = Path(output_path)
    try:
        source_bytes = log_path.read_bytes()
    except OSError as exc:
        raise ValueError(f"Cannot read source log: {exc}") from exc
    text = source_bytes.decode("utf-8", errors="replace")
    candidate = extract_records(text)
    try:
        output_path.write_text(candidate, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise ValueError(f"Cannot write candidate capture: {exc}") from exc

    # Leave the candidate file in place on failure so the rejected evidence can
    # be inspected; the caller still receives a non-zero CLI exit status.
    details = validate_text(candidate)
    result_bytes = output_path.read_bytes()
    return {
        "class": "PHYSICAL-UNVERIFIED-CAPTURE",
        "validation": "PASS",
        "benchmark_rows": details["benchmark_rows"],
        "raw_observations": details["raw_observations"],
        "skipped_workloads": details["skipped_workloads"],
        "checks": details["checks"],
        "failures": details["failures"],
        "core_id": details["core_id"],
        "configured_cpu_mhz": details["configured_cpu_mhz"],
        "timer_resolution_ns": details["timer_resolution_ns"],
        "source_log_bytes": len(source_bytes),
        "source_log_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "csv_bytes": len(result_bytes),
        "csv_sha256": hashlib.sha256(result_bytes).hexdigest(),
        "csv_file": str(output_path),
        "limitation": "Structure and percentile integrity are verified; board and firmware provenance are not authenticated by this capture tool.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("log", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = run(args.log, args.output)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
