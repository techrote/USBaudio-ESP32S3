#!/usr/bin/env python3
"""Summarize Windows QPC timings by paired case/engine/round blocks."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
from typing import Any
import zipfile


REFERENCE_COMMIT = "beb2ec2848fc8a38d6114e6a23272c74b08365f1"
FLOAT = "float_reference"
Q15 = "q15_tanh_lut"
VARIANTS = {FLOAT, Q15}
HEADER = ["case_id", "engine", "variant", "round", "packet", "render_ns"]


def nearest_rank(values: list[int | float], quantile: float) -> int | float:
    if not values or not 0.0 < quantile <= 1.0:
        raise ValueError("nearest-rank requires values and a quantile in (0, 1]")
    ordered = sorted(values)
    return ordered[math.ceil(quantile * len(ordered)) - 1]


def summarize_ratios(values: list[float]) -> dict[str, Any]:
    ordered = sorted(values)
    return {
        "pairs": len(ordered),
        "median": round(float(nearest_rank(ordered, 0.50)), 6),
        "iqr_nearest_rank": [
            round(float(nearest_rank(ordered, 0.25)), 6),
            round(float(nearest_rank(ordered, 0.75)), 6),
        ],
        "range": [round(ordered[0], 6), round(ordered[-1], 6)],
        "q15_lower_count": sum(value > 1.0 for value in ordered),
        "tie_count": sum(value == 1.0 for value in ordered),
    }


def analyze_run(run_id: str, artifact_id: str, archive_path: Path,
                report_path: Path, trace_path: Path) -> dict[str, Any]:
    archive_bytes = archive_path.read_bytes()
    report_bytes = report_path.read_bytes()
    trace_bytes = trace_path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        members = archive.namelist()
        for name, expected in (("report.json", report_bytes), ("packet-timings.csv.gz", trace_bytes)):
            if members.count(name) != 1:
                raise ValueError(f"run {run_id}: artifact ZIP must contain one {name}")
            if archive.read(name) != expected:
                raise ValueError(f"run {run_id}: supplied {name} does not match artifact ZIP member")
    report = json.loads(report_bytes.decode("utf-8"))
    if report["reference"]["commit"] != REFERENCE_COMMIT:
        raise ValueError(f"run {run_id}: wrong PR #30 reference commit")
    if report["host"]["clock_api"] != "QueryPerformanceCounter/QueryPerformanceFrequency":
        raise ValueError(f"run {run_id}: report is not native Windows QPC")
    if report["measurement"]["percentile_method"] != "nearest-rank: ceil(p*n)-1":
        raise ValueError(f"run {run_id}: unexpected within-block percentile rule")
    rounds = int(report["measurement"]["rounds"])
    case_reports = report["cases"]
    expected_pairs = {
        (str(item["case_id"]), str(item["engine"])): item
        for item in case_reports
    }
    if len(expected_pairs) != len(case_reports):
        raise ValueError(f"run {run_id}: duplicate case/engine report rows")
    for pair_index, ((case_id, engine), case_report) in enumerate(expected_pairs.items()):
        orders = case_report["measurement_order"]
        expected_start = FLOAT if pair_index % 2 == 0 else Q15
        if not orders or orders[0][0] != expected_start:
            raise ValueError(f"run {run_id}: case/engine start order does not alternate at {case_id}/{engine}")
        if any(orders[index][0] == orders[index - 1][0] for index in range(1, len(orders))):
            raise ValueError(f"run {run_id}: within-pair AB/BA order does not alternate at {case_id}/{engine}")

    blocks: dict[tuple[str, str, int], dict[str, Any]] = {}
    row_count = 0
    with gzip.open(io.BytesIO(trace_bytes), "rt", newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != HEADER:
            raise ValueError(f"run {run_id}: unexpected raw timing header")
        for row in reader:
            row_count += 1
            case_id, engine, variant = row["case_id"], row["engine"], row["variant"]
            if (case_id, engine) not in expected_pairs or variant not in VARIANTS:
                raise ValueError(f"run {run_id}: unexpected pair or variant in row {row_count}")
            if not row["round"].isdecimal() or not row["packet"].isdecimal() or not row["render_ns"].isdecimal():
                raise ValueError(f"run {run_id}: non-decimal timing coordinate at row {row_count}")
            round_index, packet, duration = int(row["round"]), int(row["packet"]), int(row["render_ns"])
            if not 0 <= round_index < rounds:
                raise ValueError(f"run {run_id}: round out of range at row {row_count}")
            key = (case_id, engine, round_index)
            block = blocks.setdefault(key, {"order": [], "times": {FLOAT: [], Q15: []}})
            if not block["order"] or block["order"][-1] != variant:
                block["order"].append(variant)
            if packet != len(block["times"][variant]):
                raise ValueError(f"run {run_id}: missing or reordered packet at row {row_count}")
            block["times"][variant].append(duration)

    expected_block_count = len(expected_pairs) * rounds
    if len(blocks) != expected_block_count:
        raise ValueError(f"run {run_id}: expected {expected_block_count} blocks, got {len(blocks)}")

    paired: list[dict[str, Any]] = []
    for (case_id, engine), case_report in expected_pairs.items():
        expected_order = case_report["measurement_order"]
        if len(expected_order) != rounds:
            raise ValueError(f"run {run_id}: case {case_id}/{engine} has bad order metadata")
        for round_index, order in enumerate(expected_order):
            if len(order) != 2 or set(order) != VARIANTS:
                raise ValueError(f"run {run_id}: malformed order metadata for {case_id}/{engine}")
            key = (case_id, engine, round_index)
            block = blocks[key]
            if block["order"] != order:
                raise ValueError(f"run {run_id}: measured execution order disagrees with report for {key}")
            float_times, q15_times = block["times"][FLOAT], block["times"][Q15]
            if not float_times or len(float_times) != len(q15_times):
                raise ValueError(f"run {run_id}: paired block call counts differ for {key}")
            row = {"case_id": case_id, "engine": engine, "round": round_index,
                   "first_variant": order[0], "calls": len(float_times)}
            for label, quantile in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99)):
                float_value = float(nearest_rank(float_times, quantile))
                q15_value = float(nearest_rank(q15_times, quantile))
                if q15_value <= 0:
                    raise ValueError(f"run {run_id}: zero Q1.15 percentile prevents a finite ratio for {key}/{label}")
                row[f"{label}_ratio"] = float_value / q15_value
            paired.append(row)

    by_engine: dict[str, Any] = {}
    per_case: dict[str, Any] = {}
    for engine in sorted({row["engine"] for row in paired}):
        engine_rows = [row for row in paired if row["engine"] == engine]
        by_engine[engine] = {
            f"{label}_float_over_q15": summarize_ratios([row[f"{label}_ratio"] for row in engine_rows])
            for label in ("p50", "p95", "p99")
        }
        order_split: dict[str, float | None] = {}
        for variant, label in ((FLOAT, "float_first"), (Q15, "q15_first")):
            values = [row["p50_ratio"] for row in engine_rows if row["first_variant"] == variant]
            order_split[label] = round(float(nearest_rank(values, 0.50)), 6) if values else None
        by_engine[engine]["first_variant_split_p50_median_ratio"] = order_split
        by_engine[engine]["paired_call_count_range"] = [
            min(row["calls"] for row in engine_rows), max(row["calls"] for row in engine_rows)
        ]

    for case_id in sorted({row["case_id"] for row in paired}):
        per_case[case_id] = {}
        for engine in sorted({row["engine"] for row in paired if row["case_id"] == case_id}):
            rows = [row for row in paired if row["case_id"] == case_id and row["engine"] == engine]
            per_case[case_id][engine] = {
                f"{label}_float_over_q15": summarize_ratios([row[f"{label}_ratio"] for row in rows])
                for label in ("p50", "p95", "p99")
            }

    return {
        "run_id": run_id,
        "artifact_id": artifact_id,
        "source_commit": report["harness_source"]["commit"],
        "reference_commit": report["reference"]["commit"],
        "corpus_sha256": report["corpus"]["combined_sha256"],
        "case_count": report["corpus"]["case_count"],
        "rounds": rounds,
        "paired_block_count": len(paired),
        "timing_row_count": row_count,
        "archive_sha256": hashlib.sha256(archive_bytes).hexdigest(),
        "report_sha256": hashlib.sha256(report_bytes).hexdigest(),
        "raw_timing_gzip_sha256": hashlib.sha256(trace_bytes).hexdigest(),
        "host_clock_pair_p50_ns": report["host"]["clock_pair_p50_ns"],
        "engine_summary": by_engine,
        "per_case_summary": per_case,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", action="append", nargs=5, required=True,
        metavar=("RUN_ID", "ARTIFACT_ID", "ZIP", "REPORT_JSON", "TIMINGS_CSV_GZ"),
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    runs = [analyze_run(run_id, artifact_id, Path(archive), Path(report), Path(trace))
            for run_id, artifact_id, archive, report, trace in args.run]
    if len({run["corpus_sha256"] for run in runs}) != 1:
        raise SystemExit("input runs do not use the same corpus identity")
    receipt = {
        "schema": "techrote.tts-qpc-paired-block-analysis/v1",
        "status": "HOST_ONLY_DESCRIPTIVE",
        "method": {
            "unit": "one paired case/engine/round block; each pair has equal call counts",
            "within_block_percentiles": "nearest-rank: ceil(p*n)-1",
            "paired_ratio": "float_reference block percentile divided by Q1.15 block percentile",
            "summary_quantiles": "nearest-rank on paired block ratios; IQR is p25..p75",
            "correlated_call_warning": "calls within a block are not independent experimental units",
            "order_check": "observed CSV block order must match report metadata",
        },
        "limitations": [
            "Windows host timings include renderer-call and QPC timer overhead.",
            "These distributions do not establish ESP32-S3 speed, deadline capacity, or USB continuity.",
            "The raw downloadable CI artifacts have finite retention; archive hashes identify the analyzed inputs.",
        ],
        "runs": runs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "runs": len(runs),
                      "paired_blocks": [run["paired_block_count"] for run in runs]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
