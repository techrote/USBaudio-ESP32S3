#!/usr/bin/env python3
"""Negative and positive checks for compiled TRN-01 profile admission."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


VERIFIER = Path(__file__).resolve().parents[2] / "evidence" / "verify-profile-config.py"


PERF_BOUNDARY_HEADER = """\
#define CONFIG_UAC_MIC_INTERVAL_MS 1
#define CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ 240
#define CONFIG_UAC_MIC_TASK_CORE 1
#define CONFIG_TRN01_CALLBACK_METRICS 1
#define CONFIG_TRN01_CALLBACK_INTERVAL_METRICS 1
#define CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS 1
"""


class ProfileConfigTests(unittest.TestCase):
    def run_verifier(self, header_text: str, profile: str, interval: int) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory(prefix="trn01-profile-config-") as temporary:
            header = Path(temporary) / "sdkconfig.h"
            header.write_text(header_text, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(VERIFIER), "--header", str(header), "--profile", profile,
                 "--mic-interval-ms", str(interval)],
                capture_output=True, text=True, check=False,
            )

    def test_accepts_exact_perf_boundary_profile(self) -> None:
        result = self.run_verifier(PERF_BOUNDARY_HEADER, "perf-boundary", 1)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["outcome"], "PASS")

    def test_rejects_wrong_compiled_interval(self) -> None:
        wrong_header = PERF_BOUNDARY_HEADER.replace("CONFIG_UAC_MIC_INTERVAL_MS 1", "CONFIG_UAC_MIC_INTERVAL_MS 10", 1)
        result = self.run_verifier(wrong_header, "perf-boundary", 1)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["outcome"], "FAIL")

    def test_profile_cannot_be_overridden_by_wrong_interval_argument(self) -> None:
        baseline_header = "#define CONFIG_UAC_MIC_INTERVAL_MS 1\n"
        result = self.run_verifier(baseline_header, "baseline", 1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("requires --mic-interval-ms 10", json.loads(result.stdout)["mismatches"][0])

    def test_rejects_performance_settings_in_baseline(self) -> None:
        perf_baseline = """\
#define CONFIG_UAC_MIC_INTERVAL_MS 10
#define CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ 240
#define CONFIG_UAC_MIC_TASK_CORE 1
#define CONFIG_PM_ENABLE 1
"""
        result = self.run_verifier(perf_baseline, "baseline", 10)
        self.assertEqual(result.returncode, 1)
        mismatches = json.loads(result.stdout)["mismatches"]
        self.assertTrue(any("CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ" in item for item in mismatches))
        self.assertTrue(any("CONFIG_UAC_MIC_TASK_CORE" in item for item in mismatches))
        self.assertTrue(any("CONFIG_PM_ENABLE" in item for item in mismatches))

    def test_rejects_missing_enabled_metric(self) -> None:
        header = PERF_BOUNDARY_HEADER.replace("#define CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS 1\n", "")
        result = self.run_verifier(header, "perf-boundary", 1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS", json.loads(result.stdout)["mismatches"][0])

    def test_rejects_metrics_leaking_into_baseline(self) -> None:
        header = """\
#define CONFIG_UAC_MIC_INTERVAL_MS 10
#define CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ 160
#define CONFIG_UAC_MIC_TASK_CORE -1
#define CONFIG_TRN01_CALLBACK_METRICS 1
"""
        result = self.run_verifier(header, "baseline", 10)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("expected disabled" in item for item in json.loads(result.stdout)["mismatches"]))

    def test_checks_compiled_instrument_selection(self) -> None:
        selected = """\
#define CONFIG_UAC_MIC_INTERVAL_MS 10
#define CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ 160
#define CONFIG_UAC_MIC_TASK_CORE -1
#define CONFIG_TRN01_RENDER_SYN_R2 1
"""
        accepted = self.run_verifier(selected, "syn-r2", 10)
        rejected = self.run_verifier(selected, "syn-r1", 10)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("CONFIG_TRN01_RENDER_SYN_R1", json.loads(rejected.stdout)["mismatches"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
