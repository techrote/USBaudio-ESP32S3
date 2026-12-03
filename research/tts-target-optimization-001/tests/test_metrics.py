from __future__ import annotations

import importlib.util
import math
import re
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("tts_target_opt_run", HERE / "run.py")
assert SPEC and SPEC.loader
run = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(run)


class MetricsTests(unittest.TestCase):
    def test_nearest_rank_percentiles_are_deterministic(self) -> None:
        values = [5, 1, 4, 2, 3]
        self.assertEqual(run.nearest_rank(values, 0.50), 3)
        self.assertEqual(run.nearest_rank(values, 0.95), 5)
        self.assertEqual(run.nearest_rank(values, 0.99), 5)
        self.assertEqual(run.distribution(values), {
            "samples": 5, "p50_ns": 3, "p95_ns": 5, "p99_ns": 5, "max_ns": 5,
        })

    def test_nearest_rank_rejects_empty_and_invalid_quantiles(self) -> None:
        with self.assertRaises(ValueError):
            run.nearest_rank([], 0.5)
        with self.assertRaises(ValueError):
            run.nearest_rank([1], 0.0)
        with self.assertRaises(ValueError):
            run.nearest_rank([1], 1.1)

    def test_identical_audio_has_zero_error_and_infinite_snr(self) -> None:
        metrics = run.audio_metrics([0.0, 0.5, -0.5], [0.0, 0.5, -0.5])
        self.assertEqual(metrics["max_abs_error_fs"], 0.0)
        self.assertEqual(metrics["rms_error_fs"], 0.0)
        self.assertIsNone(metrics["snr_db"])
        self.assertTrue(metrics["snr_infinite"])

    def test_nonfinite_audio_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            run.audio_metrics([0.0, 1.0], [0.0, math.nan])

    def test_deterministic_table_generator_matches_checked_in_table(self) -> None:
        import importlib.util

        generator_spec = importlib.util.spec_from_file_location(
            "tanh_q15_table_generator", HERE / "generate_tanh_q15_table.py"
        )
        self.assertIsNotNone(generator_spec)
        self.assertIsNotNone(generator_spec.loader if generator_spec else None)
        generator = importlib.util.module_from_spec(generator_spec)
        generator_spec.loader.exec_module(generator)
        self.assertEqual(generator.TABLE.read_text(encoding="utf-8"), generator.render_table())

    def test_q15_tanh_table_stays_within_dense_error_bound(self) -> None:
        table_path = HERE / "tanh_q15_table.inc"
        values = [int(token) for token in re.findall(r"-?\d+", table_path.read_text(encoding="utf-8").split("*/", 1)[1])]
        self.assertEqual(len(values), 513)
        self.assertEqual(values[0], -32767)
        self.assertEqual(values[256], 0)
        self.assertEqual(values[-1], 32767)
        self.assertEqual(values, [-value for value in reversed(values)])
        max_error = 0.0
        for sample in range(-16384, 16384):
            x = sample / 2048.0
            position = (x + 8.0) * 32.0
            index = int(position)
            fraction = position - index
            actual = (values[index] + fraction * (values[index + 1] - values[index])) / 32767.0
            max_error = max(max_error, abs(actual - math.tanh(x)))
        self.assertLess(max_error, 0.00015)


if __name__ == "__main__":
    unittest.main()
