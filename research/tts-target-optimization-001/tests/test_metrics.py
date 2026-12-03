from __future__ import annotations

import importlib.util
import math
import re
import unittest
from pathlib import Path
from unittest.mock import patch


HERE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("tts_target_opt_run", HERE / "run.py")
assert SPEC and SPEC.loader
run = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(run)


class MetricsTests(unittest.TestCase):
    def test_host_executable_path_uses_windows_exe_suffix(self) -> None:
        out_dir = Path("build")
        self.assertEqual(
            run.host_executable_path(out_dir, "render", windows=True),
            out_dir / "render.exe",
        )
        self.assertEqual(
            run.host_executable_path(out_dir, "render", windows=False),
            out_dir / "render",
        )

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

    def test_paired_measurement_order_alternates_and_balances_even_rounds(self) -> None:
        order = run.paired_measurement_order(4, "float_reference")
        self.assertEqual(order, [
            ("float_reference", "q15_tanh_lut"),
            ("q15_tanh_lut", "float_reference"),
            ("float_reference", "q15_tanh_lut"),
            ("q15_tanh_lut", "float_reference"),
        ])
        self.assertEqual(
            sum(pair[0] == "float_reference" for pair in order),
            sum(pair[0] == "q15_tanh_lut" for pair in order),
        )

    def test_paired_measurement_order_is_reproducible_for_odd_rounds(self) -> None:
        expected = [
            ("q15_tanh_lut", "float_reference"),
            ("float_reference", "q15_tanh_lut"),
            ("q15_tanh_lut", "float_reference"),
        ]
        self.assertEqual(run.paired_measurement_order(3, "q15_tanh_lut"), expected)
        self.assertEqual(run.paired_measurement_order(3, "q15_tanh_lut"), expected)

    def test_paired_measurement_order_rejects_invalid_schedule(self) -> None:
        with self.assertRaises(ValueError):
            run.paired_measurement_order(0, "float_reference")
        with self.assertRaises(ValueError):
            run.paired_measurement_order(1, "unknown")

    def test_paired_renderer_retains_alternating_block_order(self) -> None:
        call_order: list[str] = []

        def fake_renderer(exe, case, engine, rounds, warmups, work, expected_variant=None):
            variant = "float_reference" if exe.name == "reference" else "q15_tanh_lut"
            call_order.append(variant)
            value = 10 if variant == "float_reference" else 20
            return {
                "frame_count": 48,
                "variant": variant,
                "float_samples": (0.25,),
                "pcm_samples": (8192,),
                "timings_ns": [value],
                "timing_rows": [{"round": 0, "packet": 0, "render_ns": value}],
                "wav_bytes": b"\x00\x20",
            }

        with patch.object(run, "run_renderer", side_effect=fake_renderer):
            paired = run.run_renderer_pair(
                Path("reference"), Path("candidate"), {"id": "fixture"}, "microvox",
                rounds=4, warmups=1, work=Path("."), first_variant="float_reference",
            )

        self.assertEqual(call_order, [
            "float_reference", "q15_tanh_lut",
            "q15_tanh_lut", "float_reference",
            "float_reference", "q15_tanh_lut",
            "q15_tanh_lut", "float_reference",
        ])
        self.assertEqual(paired["float_reference"]["timings_ns"], [10, 10, 10, 10])
        self.assertEqual(paired["q15_tanh_lut"]["timings_ns"], [20, 20, 20, 20])
        self.assertEqual(
            [block["variant"] for block in paired["execution_blocks"]], call_order
        )
        self.assertEqual(
            [len(block["timing_rows"]) for block in paired["execution_blocks"]],
            [1] * 8,
        )
        self.assertEqual(
            [block["timing_rows"][0]["round"] for block in paired["execution_blocks"]],
            [0, 0, 1, 1, 2, 2, 3, 3],
        )
        self.assertEqual(len(paired["float_reference"]["timing_rows"]), 4)
        self.assertEqual(len(paired["q15_tanh_lut"]["timing_rows"]), 4)
        self.assertEqual(
            [row["round"] for row in paired["float_reference"]["timing_rows"]],
            [0, 1, 2, 3],
        )

    def test_paired_renderer_rejects_nondeterministic_audio_between_blocks(self) -> None:
        calls = {"float_reference": 0, "q15_tanh_lut": 0}

        def changing_renderer(exe, case, engine, rounds, warmups, work, expected_variant=None):
            variant = "float_reference" if exe.name == "reference" else "q15_tanh_lut"
            calls[variant] += 1
            value = calls[variant]
            return {
                "frame_count": 48,
                "variant": variant,
                "float_samples": (float(value),),
                "pcm_samples": (value,),
                "timings_ns": [1],
                "timing_rows": [{"round": 0, "packet": 0, "render_ns": 1}],
                "wav_bytes": bytes([value]),
            }

        with patch.object(run, "run_renderer", side_effect=changing_renderer):
            with self.assertRaisesRegex(ValueError, "non-deterministic float_samples"):
                run.run_renderer_pair(
                    Path("reference"), Path("candidate"), {"id": "fixture"}, "microvox",
                    rounds=2, warmups=1, work=Path("."), first_variant="float_reference",
                )

    def test_identical_audio_has_zero_error_and_infinite_snr(self) -> None:
        metrics = run.audio_metrics([0.0, 0.5, -0.5], [0.0, 0.5, -0.5])
        self.assertEqual(metrics["max_abs_error_fs"], 0.0)
        self.assertEqual(metrics["rms_error_fs"], 0.0)
        self.assertIsNone(metrics["snr_db"])
        self.assertTrue(metrics["snr_infinite"])

    def test_nonfinite_audio_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            run.audio_metrics([0.0, 1.0], [0.0, math.nan])

    def test_timing_trace_rejects_missing_or_reordered_packets(self) -> None:
        rows = [
            {"variant": "float_reference", "round": "0", "packet": "0", "render_ns": "12"},
            {"variant": "float_reference", "round": "0", "packet": "0", "render_ns": "13"},
        ]
        with self.assertRaisesRegex(ValueError, "unexpected packet"):
            run.validate_timing_rows(
                rows, expected_variant="float_reference", expected_rounds=1, packets_per_round=2
            )

    def test_timing_trace_rejects_mislabeled_variant(self) -> None:
        rows = [
            {"variant": "q15_tanh_lut", "round": "0", "packet": "0", "render_ns": "12"},
        ]
        with self.assertRaisesRegex(ValueError, "timing variant mismatch"):
            run.validate_timing_rows(
                rows, expected_variant="float_reference", expected_rounds=1, packets_per_round=1
            )

    def test_timing_trace_rejects_mixed_variants_and_malformed_duration(self) -> None:
        mixed_variants = [
            {"variant": "float_reference", "round": "0", "packet": "0", "render_ns": "12"},
            {"variant": "q15_tanh_lut", "round": "0", "packet": "1", "render_ns": "13"},
        ]
        with self.assertRaisesRegex(ValueError, "mixed timing variants"):
            run.validate_timing_rows(
                mixed_variants, expected_variant=None, expected_rounds=1, packets_per_round=2
            )

        malformed_duration = [
            {"variant": "float_reference", "round": "0", "packet": "0", "render_ns": "-1"},
        ]
        with self.assertRaisesRegex(ValueError, "invalid packet timing"):
            run.validate_timing_rows(
                malformed_duration, expected_variant="float_reference",
                expected_rounds=1, packets_per_round=1,
            )

    def test_timing_trace_accepts_complete_rounds_and_preserves_raw_durations(self) -> None:
        rows = [
            # Equal clock readings are retained as zero-duration samples; the
            # renderer now distinguishes those from an actual clock API error.
            {"variant": "q15_tanh_lut", "round": "0", "packet": "0", "render_ns": "0"},
            {"variant": "q15_tanh_lut", "round": "0", "packet": "1", "render_ns": "14"},
            {"variant": "q15_tanh_lut", "round": "1", "packet": "0", "render_ns": "15"},
            {"variant": "q15_tanh_lut", "round": "1", "packet": "1", "render_ns": "16"},
        ]
        self.assertEqual(
            run.validate_timing_rows(
                rows, expected_variant="q15_tanh_lut", expected_rounds=2, packets_per_round=2
            ),
            ("q15_tanh_lut", [0, 14, 15, 16]),
        )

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
