#!/usr/bin/env python3
"""Validate and summarize a parsed DSP-PHY-001 target capture."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("capture", type=Path, help="CSV produced by DSP-03 capture.py")
    parser.add_argument("output", type=Path, help="JSON summary path")
    args = parser.parse_args()

    rows = list(csv.reader(args.capture.open(encoding="utf-8", newline="")))
    rows = [row for row in rows if row]
    meta = {row[0]: row[1:] for row in rows if row[0] in {"META", "CORE", "HEAP", "SUMMARY"}}
    checks = [row for row in rows if row[0] == "CHECK"]
    qualities = [row for row in rows if row[0] == "QUALITY"]
    raw = [row for row in rows if row[0] == "RAW"]
    bench = [row for row in rows if row[0] == "BENCH"]
    cycles = [row for row in rows if row[0] == "CYCLES"]
    skips = [row[1:] for row in rows if row[0] in {"SKIP", "MEMORY_FAIL"}]

    raw_groups: dict[tuple[str, int, int], list[list[str]]] = defaultdict(list)
    for row in raw:
        raw_groups[(row[1], int(row[2]), int(row[3]))].append(row)
    bench_by_key = {(row[1], int(row[2]), int(row[3])): row for row in bench}
    cycle_by_key = {(row[1], int(row[2]), int(row[3])): row for row in cycles}
    if len(bench_by_key) != len(bench) or len(cycle_by_key) != len(cycles):
        raise SystemExit("duplicate BENCH or CYCLES key")

    mismatches = []
    for key, stat in bench_by_key.items():
        samples = raw_groups.get(key, [])
        times = sorted(int(row[5]) for row in samples)
        if len(times) != 101 or [int(row[4]) for row in samples] != list(range(101)):
            mismatches.append({"case": key[0], "block": key[1], "reason": "not 101 ordered paired repetitions"})
            continue
        declared = [int(x) for x in stat[5:9]]
        measured = [times[50], times[95], times[99], times[100]]
        if declared != measured:
            mismatches.append({"case": key[0], "block": key[1], "reason": "elapsed quantiles disagree with RAW"})
        cyc = cycle_by_key.get(key)
        if cyc:
            counts = sorted(int(row[6]) for row in samples)
            declared_cycles = [int(x) for x in cyc[5:9]]
            measured_cycles = [counts[50], counts[95], counts[99], counts[100]]
            if declared_cycles != measured_cycles:
                mismatches.append({"case": key[0], "block": key[1], "reason": "cycle quantiles disagree with RAW"})

    failures = [row[1:] for row in checks if row[2] != "PASS"]
    if mismatches:
        raise SystemExit(json.dumps({"capture_mismatches": mismatches}, indent=2))

    timings = []
    for row in bench:
        timings.append({
            "kernel": row[1], "block": int(row[2]), "work_units": int(row[3]),
            "repetitions": int(row[4]), "p50_ns": int(row[5]), "p95_ns": int(row[6]),
            "p99_ns": int(row[7]), "observed_max_ns": int(row[8]),
        })
    summary = {
        "classification": "PHYSICAL_TARGET_CAPTURE",
        "capture_csv": args.capture.name,
        "metadata": meta,
        "check_count": len(checks),
        "check_failures": failures,
        "quality_rows": len(qualities),
        "bench_rows": len(bench),
        "raw_rows": len(raw),
        "cycle_rows": len(cycles),
        "all_repetitions_validated": len(raw_groups) == len(bench) and all(len(v) == 101 for v in raw_groups.values()),
        "raw_quantiles_match_summaries": True,
        "skipped_or_failed_memory_cases": skips,
        "timings": timings,
        "limitations": [
            "Isolated CPU benchmark with no USB streaming load.",
            "Observed p99 and maxima are not worst-case guarantees.",
            "1 microsecond elapsed timer resolution; cycle counts are the finer-grained target measure.",
        ],
    }
    args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in {"timings", "metadata"}}, indent=2))


if __name__ == "__main__":
    main()
