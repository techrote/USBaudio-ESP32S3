from __future__ import annotations

import csv
import gzip
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "analyze_qpc_paired_blocks", ROOT / "analyze_qpc_paired_blocks.py"
)
analysis = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = analysis
SPEC.loader.exec_module(analysis)


def report(order: list[list[str]] | None = None) -> dict[str, object]:
    return {
        "reference": {"commit": analysis.REFERENCE_COMMIT},
        "host": {
            "clock_api": "QueryPerformanceCounter/QueryPerformanceFrequency",
            "clock_pair_p50_ns": 100,
        },
        "measurement": {
            "percentile_method": "nearest-rank: ceil(p*n)-1",
            "rounds": 1,
        },
        "cases": [{
            "case_id": "fixture",
            "engine": "microvox",
            "measurement_order": order or [[analysis.FLOAT, analysis.Q15]],
        }],
        "harness_source": {"commit": "a" * 40},
        "corpus": {"combined_sha256": "b" * 64, "case_count": 1},
    }


def timing_gzip(rows: list[list[str]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(analysis.HEADER)
    writer.writerows(rows)
    return gzip.compress(stream.getvalue().encode("utf-8"), mtime=0)


class PairedBlockAnalysisTests(unittest.TestCase):
    def test_nearest_rank_and_ratio_summary_use_block_units(self) -> None:
        self.assertEqual(analysis.nearest_rank([9, 1, 4, 2], 0.50), 2)
        summary = analysis.summarize_ratios([1.0, 1.25, 1.5, 2.0])
        self.assertEqual(summary["median"], 1.25)
        self.assertEqual(summary["iqr_nearest_rank"], [1.0, 1.5])
        self.assertEqual(summary["q15_lower_count"], 3)

    def test_analyze_run_pairs_equal_blocks_and_hashes_inputs(self) -> None:
        report_bytes = json.dumps(report()).encode("utf-8")
        trace = timing_gzip([
            ["fixture", "microvox", analysis.FLOAT, "0", "0", "100"],
            ["fixture", "microvox", analysis.FLOAT, "0", "1", "200"],
            ["fixture", "microvox", analysis.Q15, "0", "0", "50"],
            ["fixture", "microvox", analysis.Q15, "0", "1", "100"],
        ])
        with tempfile.TemporaryDirectory(prefix="tts-qpc-block-test-") as temp_name:
            folder = Path(temp_name)
            archive = folder / "archive.zip"
            report_file = folder / "report.json"
            trace_file = folder / "timings.csv.gz"
            archive.write_bytes(b"fixture archive")
            report_file.write_bytes(report_bytes)
            trace_file.write_bytes(trace)
            result = analysis.analyze_run(
                "123", "456", archive, report_file, trace_file
            )
        self.assertEqual(result["paired_block_count"], 1)
        self.assertEqual(result["timing_row_count"], 4)
        self.assertEqual(result["engine_summary"]["microvox"]["p50_float_over_q15"]["median"], 2.0)
        self.assertEqual(result["engine_summary"]["microvox"]["paired_call_count_range"], [2, 2])

    def test_analyze_run_rejects_raw_order_that_disagrees_with_receipt(self) -> None:
        trace = timing_gzip([
            ["fixture", "microvox", analysis.Q15, "0", "0", "50"],
            ["fixture", "microvox", analysis.FLOAT, "0", "0", "100"],
        ])
        with tempfile.TemporaryDirectory(prefix="tts-qpc-block-test-") as temp_name:
            folder = Path(temp_name)
            archive, report_file, trace_file = folder / "a.zip", folder / "r.json", folder / "t.gz"
            archive.write_bytes(b"fixture archive")
            report_file.write_text(json.dumps(report()), encoding="utf-8")
            trace_file.write_bytes(trace)
            with self.assertRaisesRegex(ValueError, "execution order disagrees"):
                analysis.analyze_run("123", "456", archive, report_file, trace_file)

    def test_analyze_run_rejects_unequal_call_counts(self) -> None:
        trace = timing_gzip([
            ["fixture", "microvox", analysis.FLOAT, "0", "0", "100"],
            ["fixture", "microvox", analysis.Q15, "0", "0", "50"],
            ["fixture", "microvox", analysis.Q15, "0", "1", "100"],
        ])
        with tempfile.TemporaryDirectory(prefix="tts-qpc-block-test-") as temp_name:
            folder = Path(temp_name)
            archive, report_file, trace_file = folder / "a.zip", folder / "r.json", folder / "t.gz"
            archive.write_bytes(b"fixture archive")
            report_file.write_text(json.dumps(report()), encoding="utf-8")
            trace_file.write_bytes(trace)
            with self.assertRaisesRegex(ValueError, "call counts differ"):
                analysis.analyze_run("123", "456", archive, report_file, trace_file)


if __name__ == "__main__":
    unittest.main()
