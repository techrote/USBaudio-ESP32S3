from __future__ import annotations

import importlib.util
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("status_telemetry", ROOT / "status_telemetry.py")
status = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = status
SPEC.loader.exec_module(status)


def status_line(*, command_id: int = 1, host_ms: str = "", session: int = 1,
                engine: str = "MICROVOX", active: int = 1, generation: int = 3,
                rate: int = 100, pitch: int = -100, stress: int = 100, voice: int = 1,
                render_calls: int = 10,
                render_total_us: int = 3500, r100: int = 2, r250: int = 4,
                r500: int = 2, r750: int = 1, r1000: int = 1,
                render_over_1ms: int = 0, underflows: int = 0,
                render_max_us: int = 800, heap_free: int = 100000,
                heap_largest: int = 90000, stack_synth: int = 2000,
                stack_usb: int = 1000, state_bytes: int = 512,
                status_version: int | None = None,
                app_queue_depth_approx: int = 0,
                app_queue_high_water_bound: int = 0,
                packet_build_calls: int = 0, packet_build_total_us: int = 0,
                packet_build_max_us: int = 0, packet_build_over_1ms: int = 0,
                first_packet_calls: int = 0, first_packet_total_us: int = 0,
                first_packet_max_us: int = 0, first_packet_pending: int = 0) -> str:
    fields = {
        "engine": engine, "session": session, "generation": generation, "active": active,
        "rate": rate, "pitch": pitch, "stress": stress, "voice": voice,
        "packets": 10, "underflows": underflows, "stale_audio": 0, "busy": 0,
        "line_long": 0, "stale_cmd": 0, "stale_resp": 0, "stale_tx": 0,
        "tx_partial": 0, "tx_block": 0, "parse_err": 0, "completion_fail": 0,
        "audio_push_fail": 0, "render_calls": render_calls,
        "render_total_us": render_total_us, "render_max_us": render_max_us,
        "render_over_1ms": render_over_1ms, "r100": r100, "r250": r250,
        "r500": r500, "r750": r750, "r1000": r1000, "clips": 0,
        "fifo_short": 0, "cancel": 0, "cancel_app_max_packets": 0,
        "heap_free": heap_free, "heap_largest": heap_largest, "stack_synth": stack_synth,
        "stack_usb": stack_usb, "state_bytes": state_bytes,
    }
    if status_version is not None:
        fields.update({
            "status_version": status_version,
            "app_queue_depth_approx": app_queue_depth_approx,
            "app_queue_high_water_bound": app_queue_high_water_bound,
            "packet_build_calls": packet_build_calls,
            "packet_build_total_us": packet_build_total_us,
            "packet_build_max_us": packet_build_max_us,
            "packet_build_over_1ms": packet_build_over_1ms,
            "say_phon_cmd_deq_to_first_app_packet_enq_calls": first_packet_calls,
            "say_phon_cmd_deq_to_first_app_packet_enq_total_us": first_packet_total_us,
            "say_phon_cmd_deq_to_first_app_packet_enq_max_us": first_packet_max_us,
            "say_phon_first_packet_pending": first_packet_pending,
        })
    prefix = f"{host_ms}ms " if host_ms else ""
    payload = " ".join(f"{key}={value}" for key, value in fields.items())
    return f"{prefix}OK id={command_id} STATUS {payload}\r\n"


class StatusTelemetryTests(unittest.TestCase):
    def test_parse_status_line_with_host_timestamp_and_signed_pitch(self) -> None:
        parsed = status.parse_status_line(status_line(host_ms="1234.500"))
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.command_id, 1)
        self.assertEqual(parsed.host_ms, 1234.5)
        self.assertEqual(parsed.fields["pitch"], -100)
        self.assertEqual(parsed.fields["engine"], "MICROVOX")

    def test_non_status_transcript_line_is_ignored(self) -> None:
        self.assertIsNone(status.parse_status_line("123.4ms SEND STATUS\r\n"))

    def test_status_v2_requires_all_fields_and_valid_queue_bounds(self) -> None:
        valid = status_line(status_version=2).strip()
        parsed = status.parse_status_line(valid)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.fields["status_version"], 2)

        with self.assertRaisesRegex(status.StatusParseError, "missing STATUS v2 fields"):
            status.parse_status_line(valid.replace("app_queue_depth_approx=0 ", ""))
        with self.assertRaisesRegex(status.StatusParseError, "status_version must be"):
            status.parse_status_line(valid.replace("status_version=2", "status_version=3"))
        with self.assertRaisesRegex(status.StatusParseError, "app_queue_depth_approx must be"):
            status.parse_status_line(valid.replace("app_queue_depth_approx=0", "app_queue_depth_approx=9"))
        with self.assertRaisesRegex(status.StatusParseError, "app_queue_high_water_bound must be"):
            status.parse_status_line(valid.replace("app_queue_high_water_bound=0", "app_queue_high_water_bound=9"))
        with self.assertRaisesRegex(status.StatusParseError, "say_phon_first_packet_pending must be"):
            status.parse_status_line(valid.replace("say_phon_first_packet_pending=0", "say_phon_first_packet_pending=2"))

    def test_status_v2_reports_target_local_packet_and_queue_deltas(self) -> None:
        before = status.parse_status_line(status_line(
            status_version=2, host_ms="0", render_calls=0, render_total_us=0,
            r100=0, r250=0, r500=0, r750=0, r1000=0, render_max_us=0,
        ))
        after = status.parse_status_line(status_line(
            status_version=2, command_id=2, host_ms="20", render_calls=1,
            render_total_us=80, render_max_us=80, r100=1, r250=0, r500=0,
            r750=0, r1000=0, packet_build_calls=1, packet_build_total_us=120,
            packet_build_max_us=120, packet_build_over_1ms=0,
            first_packet_calls=1, first_packet_total_us=250,
            first_packet_max_us=250, app_queue_depth_approx=4,
            app_queue_high_water_bound=6,
        ))
        assert before is not None and after is not None
        result = status.compare_status(before, after)
        self.assertEqual(result["status"], "DELTA_VALID")
        self.assertEqual(result["status_version"], 2)
        self.assertEqual(result["packet_pipeline_deltas"], {
            "calls": 1, "total_us": 120, "mean_us": 120,
            "max_us_after": 120, "over_1ms": 0,
            "consistent_with_render_calls": True,
            "total_consistent_with_maximum": True,
            "total_bounds_us": [120, 120],
        })
        self.assertEqual(result["first_app_packet_deltas"]["calls"], 1)
        self.assertEqual(result["first_app_packet_deltas"]["total_us"], 250)
        self.assertEqual(result["first_app_packet_deltas"]["total_bounds_us"], [250, 250])
        self.assertTrue(result["first_app_packet_deltas"]["calls_within_packet_build_calls"])
        self.assertEqual(result["app_queue"]["depth_approx_after"], 4)
        self.assertEqual(result["app_queue"]["high_water_bound"], 6)

    def test_status_v2_rejects_impossible_packet_build_counts(self) -> None:
        before = status.parse_status_line(status_line(
            status_version=2, host_ms="0", render_calls=0, render_total_us=0,
            r100=0, r250=0, r500=0, r750=0, r1000=0, render_max_us=0,
        ))
        impossible = status.parse_status_line(status_line(
            status_version=2, command_id=2, render_calls=1, render_total_us=80,
            render_max_us=80, r100=1, r250=0, r500=0, r750=0, r1000=0,
            packet_build_calls=2,
        ))
        assert before is not None and impossible is not None
        result = status.compare_status(before, impossible)
        self.assertEqual(result["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        self.assertFalse(result["packet_pipeline_deltas"]["consistent_with_render_calls"])

    def test_status_v2_rejects_packet_totals_that_omit_new_maximum(self) -> None:
        before = status.parse_status_line(status_line(
            status_version=2, host_ms="0", render_calls=0, render_total_us=0,
            r100=0, r250=0, r500=0, r750=0, r1000=0, render_max_us=0,
        ))
        short_packet_total = status.parse_status_line(status_line(
            status_version=2, command_id=2, render_calls=1, render_total_us=80,
            render_max_us=80, r100=1, r250=0, r500=0, r750=0, r1000=0,
            packet_build_calls=1, packet_build_total_us=19,
            packet_build_max_us=20,
        ))
        missing_over_deadline = status.parse_status_line(status_line(
            status_version=2, command_id=2, render_calls=1, render_total_us=80,
            render_max_us=80, r100=1, r250=0, r500=0, r750=0, r1000=0,
            packet_build_calls=1, packet_build_total_us=1200,
            packet_build_max_us=1200, packet_build_over_1ms=0,
        ))
        short_first_total = status.parse_status_line(status_line(
            status_version=2, command_id=2, render_calls=1, render_total_us=80,
            render_max_us=80, r100=1, r250=0, r500=0, r750=0, r1000=0,
            packet_build_calls=1, packet_build_total_us=120,
            packet_build_max_us=120, first_packet_calls=1,
            first_packet_total_us=199, first_packet_max_us=200,
        ))
        assert before and short_packet_total and missing_over_deadline and short_first_total
        for invalid in (short_packet_total, missing_over_deadline, short_first_total):
            result = status.compare_status(before, invalid)
            self.assertEqual(result["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")

    def test_status_v2_rejects_impossible_packet_timing_intervals(self) -> None:
        def snapshot(command_id: int, *, render_calls: int = 0,
                     packet_calls: int = 0, packet_total_us: int = 0,
                     packet_max_us: int = 0, packet_over_1ms: int = 0,
                     first_packet_calls: int = 0, first_packet_total_us: int = 0,
                     first_packet_max_us: int = 0) -> status.StatusSnapshot:
            parsed = status.parse_status_line(status_line(
                command_id=command_id, status_version=2,
                render_calls=render_calls, render_total_us=80 * render_calls,
                render_max_us=80 if render_calls else 0,
                r100=render_calls, r250=0, r500=0, r750=0, r1000=0,
                render_over_1ms=0,
                packet_build_calls=packet_calls,
                packet_build_total_us=packet_total_us,
                packet_build_max_us=packet_max_us,
                packet_build_over_1ms=packet_over_1ms,
                first_packet_calls=first_packet_calls,
                first_packet_total_us=first_packet_total_us,
                first_packet_max_us=first_packet_max_us,
            ))
            assert parsed is not None
            return parsed

        invalid_intervals = (
            # One 121-us packet cannot exceed the cumulative 120-us maximum.
            (snapshot(1), snapshot(2, render_calls=1, packet_calls=1,
                                  packet_total_us=121, packet_max_us=120)),
            # Two >1-ms calls plus the newly observed 1200-us maximum require
            # at least 2201 us, not 2200 us.
            (snapshot(1, render_calls=1, packet_calls=1,
                      packet_total_us=1000, packet_max_us=1000),
             snapshot(2, render_calls=3, packet_calls=3,
                      packet_total_us=3200, packet_max_us=1200,
                      packet_over_1ms=2)),
            # A >1-ms observation cannot coexist with an unchanged 1000-us max.
            (snapshot(1, render_calls=1, packet_calls=1,
                      packet_total_us=1000, packet_max_us=1000),
             snapshot(2, render_calls=2, packet_calls=2,
                      packet_total_us=2001, packet_max_us=1000,
                      packet_over_1ms=1)),
            # The over-1ms bucket cannot contain more samples than calls.
            (snapshot(1), snapshot(2, render_calls=1, packet_calls=1,
                                  packet_total_us=2400, packet_max_us=1200,
                                  packet_over_1ms=2)),
            # The first-packet total cannot exceed calls multiplied by max.
            (snapshot(1), snapshot(2, render_calls=1, packet_calls=1,
                                  packet_total_us=120, packet_max_us=120,
                                  first_packet_calls=1, first_packet_total_us=251,
                                  first_packet_max_us=250)),
            # Each first-app-packet event follows a completed packet build.
            (snapshot(1), snapshot(2, render_calls=1, packet_calls=1,
                                  packet_total_us=120, packet_max_us=120,
                                  first_packet_calls=2, first_packet_total_us=500,
                                  first_packet_max_us=250)),
        )
        for before, after in invalid_intervals:
            with self.subTest(before=before.raw_line, after=after.raw_line):
                result = status.compare_status(before, after)
                self.assertEqual(result["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
                self.assertFalse(result["render_timing_summary_v2_counter_gate_pass"])
                self.assertFalse(result["render_timing_summary_available"])

    def test_status_v2_accepts_historical_maxima_and_zero_duration_samples(self) -> None:
        before = status.parse_status_line(status_line(
            status_version=2, render_calls=1, render_total_us=80,
            render_max_us=80, r100=1, r250=0, r500=0, r750=0, r1000=0,
            packet_build_calls=1, packet_build_total_us=1200,
            packet_build_max_us=1200, packet_build_over_1ms=1,
            first_packet_calls=1, first_packet_total_us=250,
            first_packet_max_us=250,
        ))
        after = status.parse_status_line(status_line(
            command_id=2, status_version=2, render_calls=2,
            render_total_us=160, render_max_us=80,
            r100=2, r250=0, r500=0, r750=0, r1000=0,
            packet_build_calls=2, packet_build_total_us=2201,
            packet_build_max_us=1200, packet_build_over_1ms=2,
            first_packet_calls=2, first_packet_total_us=350,
            first_packet_max_us=250,
        ))
        assert before is not None and after is not None
        result = status.compare_status(before, after)
        self.assertEqual(result["status"], "DELTA_VALID")
        self.assertEqual(result["packet_pipeline_deltas"]["total_bounds_us"], [1001, 1200])
        self.assertEqual(result["first_app_packet_deltas"]["total_bounds_us"], [0, 250])

        zero_before = status.parse_status_line(status_line(
            status_version=2, host_ms="0", render_calls=0,
            render_total_us=0, render_max_us=0,
            r100=0, r250=0, r500=0, r750=0, r1000=0,
        ))
        zero_after = status.parse_status_line(status_line(
            status_version=2, command_id=2, host_ms="20", render_calls=1,
            render_total_us=80, render_max_us=80,
            r100=1, r250=0, r500=0, r750=0, r1000=0,
            packet_build_calls=1, packet_build_total_us=0,
            packet_build_max_us=0,
            first_packet_calls=1, first_packet_total_us=0,
            first_packet_max_us=0,
        ))
        assert zero_before is not None and zero_after is not None
        zero_result = status.compare_status(zero_before, zero_after)
        self.assertEqual(zero_result["status"], "DELTA_VALID")
        self.assertEqual(zero_result["packet_pipeline_deltas"]["total_bounds_us"], [0, 0])
        self.assertEqual(zero_result["first_app_packet_deltas"]["total_bounds_us"], [0, 0])

    def test_missing_duplicate_and_invalid_fields_are_rejected(self) -> None:
        valid = status_line().strip()
        with self.assertRaisesRegex(status.StatusParseError, "missing STATUS fields"):
            status.parse_status_line(" ".join(valid.split()[:-1]))
        with self.assertRaisesRegex(status.StatusParseError, "duplicate STATUS field"):
            status.parse_status_line(valid + " session=1")
        with self.assertRaisesRegex(status.StatusParseError, "not an integer"):
            status.parse_status_line(valid.replace("underflows=0", "underflows=zero"))
        with self.assertRaisesRegex(status.StatusParseError, "non-zero uint32"):
            status.parse_status_line(valid.replace("id=1", "id=0", 1))
        with self.assertRaisesRegex(status.StatusParseError, "engine must be"):
            status.parse_status_line(valid.replace("engine=MICROVOX", "engine=microvox"))
        with self.assertRaisesRegex(status.StatusParseError, "rate must be"):
            status.parse_status_line(valid.replace("rate=100", "rate=201"))
        with self.assertRaisesRegex(status.StatusParseError, "not finite"):
            status.parse_status_line(("9" * 400) + "ms " + valid)

    def test_coarse_histogram_produces_bucket_bounds_not_exact_percentiles(self) -> None:
        before = status.parse_status_line(status_line(host_ms="0", render_calls=0, render_total_us=0,
                                                       r100=0, r250=0, r500=0, r750=0,
                                                       r1000=0, render_max_us=0))
        after = status.parse_status_line(status_line(command_id=2, host_ms="20", render_max_us=800))
        assert before is not None and after is not None
        result = status.compare_status(before, after)
        self.assertEqual(result["status"], "DELTA_VALID")
        self.assertEqual(result["render_mean_us"], 350)
        self.assertEqual(result["render_percentile_bucket_bounds_us"]["p50"], {
            "rank": 5, "bucket": "r250", "lower_us": 101, "upper_us": 250,
        })
        self.assertEqual(result["host_status_query_interval_ms"], 20.0)

    def test_counter_mismatch_is_inconclusive_and_does_not_report_percentiles(self) -> None:
        before = status.parse_status_line(status_line(render_calls=0, render_total_us=0,
                                                       r100=0, r250=0, r500=0, r750=0,
                                                       r1000=0, render_max_us=0))
        after = status.parse_status_line(status_line(command_id=2, render_calls=11))
        assert before is not None and after is not None
        result = status.compare_status(before, after)
        self.assertEqual(result["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        self.assertIsNone(result["render_percentile_bucket_bounds_us"])

    def test_workload_change_is_inconclusive(self) -> None:
        before = status.parse_status_line(status_line(host_ms="0"))
        changed_generation = status.parse_status_line(
            status_line(command_id=2, host_ms="20", generation=4)
        )
        changed_settings = status.parse_status_line(
            status_line(command_id=2, host_ms="20", rate=120)
        )
        assert before is not None and changed_generation is not None and changed_settings is not None
        for after in (changed_generation, changed_settings):
            result = status.compare_status(before, after)
            self.assertEqual(result["status"], "INCONCLUSIVE_WORKLOAD_CHANGE")
            self.assertEqual(result["workload_state"], "CHANGED")
            self.assertFalse(result["render_timing_summary_available"])

    def test_stable_idle_interval_does_not_report_speech_render_timing(self) -> None:
        before = status.parse_status_line(status_line(host_ms="0", active=0))
        after = status.parse_status_line(status_line(command_id=2, host_ms="20", active=0))
        assert before is not None and after is not None
        result = status.compare_status(before, after)
        self.assertEqual(result["status"], "DELTA_VALID")
        self.assertEqual(result["workload_state"], "STABLE_ENGINE_IDLE")
        self.assertFalse(result["render_timing_summary_available"])
        self.assertIsNone(result["render_mean_us"])
        self.assertIsNone(result["render_percentile_bucket_bounds_us"])

    def test_impossible_histogram_total_or_max_is_inconclusive(self) -> None:
        before = status.parse_status_line(status_line(host_ms="0", render_calls=0,
                                                       render_total_us=0, r100=0, r250=0,
                                                       r500=0, r750=0, r1000=0,
                                                       render_max_us=0))
        low_total = status.parse_status_line(status_line(command_id=2, render_total_us=100))
        low_max = status.parse_status_line(status_line(command_id=2, render_max_us=100))
        assert before is not None and low_total is not None and low_max is not None
        self.assertEqual(status.compare_status(before, low_total)["status"],
                         "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        self.assertEqual(status.compare_status(before, low_max)["status"],
                         "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        one_call_before = status.parse_status_line(status_line(
            host_ms="0", render_calls=0, render_total_us=0, r100=0, r250=0,
            r500=0, r750=0, r1000=0, render_over_1ms=0, render_max_us=0,
        ))
        impossible_upper_bound = status.parse_status_line(status_line(
            command_id=2, render_calls=1, render_total_us=2001, r100=0, r250=0,
            r500=0, r750=0, r1000=1, render_over_1ms=0, render_max_us=2000,
        ))
        assert one_call_before is not None and impossible_upper_bound is not None
        result = status.compare_status(one_call_before, impossible_upper_bound)
        self.assertEqual(result["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        self.assertFalse(result["render_total_within_histogram_and_max_bounds"])

    def test_total_must_fit_each_histogram_bucket_upper_bound(self) -> None:
        before = status.parse_status_line(status_line(
            host_ms="0", render_calls=0, render_total_us=0, r100=0, r250=0,
            r500=0, r750=0, r1000=0, render_over_1ms=0, render_max_us=0,
        ))
        impossible = status.parse_status_line(status_line(
            command_id=2, render_total_us=4000, render_max_us=800,
        ))
        at_bound = status.parse_status_line(status_line(
            command_id=2, render_total_us=3750, render_max_us=800,
        ))
        assert before is not None and impossible is not None and at_bound is not None

        rejected = status.compare_status(before, impossible)
        self.assertEqual(rejected["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        self.assertEqual(rejected["render_histogram_maximum_total_us"], 3750)
        self.assertFalse(rejected["render_total_within_bucket_upper_bound"])

        accepted = status.compare_status(before, at_bound)
        self.assertEqual(accepted["status"], "DELTA_VALID")
        self.assertEqual(accepted["render_mean_us"], 375)

    def test_open_histogram_bucket_uses_cumulative_maximum_as_upper_bound(self) -> None:
        before = status.parse_status_line(status_line(
            host_ms="0", render_calls=0, render_total_us=0, r100=0, r250=0,
            r500=0, r750=0, r1000=0, render_over_1ms=0, render_max_us=0,
        ))
        valid = status.parse_status_line(status_line(
            command_id=2, render_calls=1, render_total_us=1200, r100=0,
            r250=0, r500=0, r750=0, r1000=0, render_over_1ms=1,
            render_max_us=1200,
        ))
        impossible = status.parse_status_line(status_line(
            command_id=2, render_calls=1, render_total_us=1201, r100=0,
            r250=0, r500=0, r750=0, r1000=0, render_over_1ms=1,
            render_max_us=1200,
        ))
        too_short = status.parse_status_line(status_line(
            command_id=2, render_calls=1, render_total_us=1199, r100=0,
            r250=0, r500=0, r750=0, r1000=0, render_over_1ms=1,
            render_max_us=1200,
        ))
        assert (
            before is not None and valid is not None
            and impossible is not None and too_short is not None
        )

        accepted = status.compare_status(before, valid)
        self.assertEqual(accepted["status"], "DELTA_VALID")
        self.assertEqual(accepted["render_histogram_maximum_total_us"], 1200)
        rejected = status.compare_status(before, impossible)
        self.assertEqual(rejected["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        rejected = status.compare_status(before, too_short)
        self.assertEqual(rejected["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        self.assertEqual(rejected["render_histogram_minimum_total_us"], 1200)

    def test_new_cumulative_maximum_must_be_present_in_its_bucket(self) -> None:
        before = status.parse_status_line(status_line(
            host_ms="0", render_calls=0, render_total_us=0, r100=0, r250=0,
            r500=0, r750=0, r1000=0, render_over_1ms=0, render_max_us=0,
        ))
        inconsistent = status.parse_status_line(status_line(
            command_id=2, render_calls=1, render_total_us=100, r100=1,
            r250=0, r500=0, r750=0, r1000=0, render_over_1ms=0,
            render_max_us=150,
        ))
        assert before is not None and inconsistent is not None
        result = status.compare_status(before, inconsistent)
        self.assertEqual(result["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        self.assertFalse(result["render_max_consistent_with_histogram"])

    def test_new_maximum_sample_is_included_in_interval_total_lower_bound(self) -> None:
        before = status.parse_status_line(status_line(
            host_ms="0", render_calls=0, render_total_us=0, r100=0, r250=0,
            r500=0, r750=0, r1000=0, render_over_1ms=0, render_max_us=0,
        ))
        too_short = status.parse_status_line(status_line(
            command_id=2, render_calls=1, render_total_us=0, r100=1,
            r250=0, r500=0, r750=0, r1000=0, render_over_1ms=0,
            render_max_us=100,
        ))
        at_bound = status.parse_status_line(status_line(
            command_id=2, render_calls=1, render_total_us=100, r100=1,
            r250=0, r500=0, r750=0, r1000=0, render_over_1ms=0,
            render_max_us=100,
        ))
        assert before is not None and too_short is not None and at_bound is not None

        rejected = status.compare_status(before, too_short)
        self.assertEqual(rejected["status"], "INCONCLUSIVE_COUNTER_INCONSISTENCY")
        self.assertEqual(rejected["render_histogram_minimum_total_us"], 100)
        self.assertEqual(status.compare_status(before, at_bound)["status"], "DELTA_VALID")

    def test_intervening_control_command_invalidates_endpoint_match(self) -> None:
        report = status.analyze_lines([
            status_line(command_id=1, host_ms="1.000"),
            "2.000ms SEND RATE 120\n",
            status_line(command_id=2, host_ms="21.000", rate=100),
        ])
        self.assertEqual(report["status"], "INCONCLUSIVE")
        comparison = report["comparisons"][0]
        self.assertEqual(comparison["status"], "INCONCLUSIVE_WORKLOAD_CHANGE")
        self.assertEqual(comparison["workload_control_events_after"] -
                         comparison["workload_control_events_before"], 1)

    def test_unanswered_status_request_makes_transcript_inconclusive(self) -> None:
        report = status.analyze_lines([
            "SEND STATUS\n",
            status_line(command_id=1, host_ms="1.000"),
            "SEND STATUS\n",
            status_line(command_id=2, host_ms="21.000"),
            "SEND STATUS\n",
            "ERR HOST_TIMEOUT no CDC response\n",
        ])
        self.assertEqual(report["status"], "INCONCLUSIVE")
        self.assertEqual(report["unanswered_status_request_count"], 1)

    def test_changed_engine_session_or_counter_reset_is_rejected(self) -> None:
        before = status.parse_status_line(status_line())
        assert before is not None
        changed_session = status.parse_status_line(status_line(command_id=2, session=2))
        changed_engine = status.parse_status_line(status_line(command_id=2, engine="LPC-SPEAK"))
        reset_counter = status.parse_status_line(status_line(command_id=2, underflows=0))
        assert changed_session is not None and changed_engine is not None and reset_counter is not None
        with self.assertRaisesRegex(ValueError, "session changed"):
            status.compare_status(before, changed_session)
        with self.assertRaisesRegex(ValueError, "engine changed"):
            status.compare_status(before, changed_engine)
        before_with_fault = status.parse_status_line(status_line(underflows=3))
        assert before_with_fault is not None
        with self.assertRaisesRegex(ValueError, "underflows decreased"):
            status.compare_status(before_with_fault, reset_counter)
        reset_max = status.parse_status_line(status_line(command_id=2, render_max_us=100))
        assert reset_max is not None
        with self.assertRaisesRegex(ValueError, "cumulative maximum render_max_us decreased"):
            status.compare_status(before, reset_max)

    def test_transcript_verdict_never_claims_physical_qualification(self) -> None:
        transcript = [
            "001.000ms SEND STATUS\n",
            status_line(command_id=1, host_ms="1.200", render_calls=0, render_total_us=0,
                        r100=0, r250=0, r500=0, r750=0, r1000=0, render_max_us=0),
            "021.000ms SEND STATUS\n",
            status_line(command_id=2, host_ms="21.200", render_max_us=800),
        ]
        report = status.analyze_lines(transcript)
        self.assertEqual(report["status"], "PASS_PARSE_ONLY")
        self.assertIn("on-wire USB delivery", report["comparisons"][0]["scope"])

    def test_resource_summary_reports_sampled_heap_minima_and_stack_bytes(self) -> None:
        report = status.analyze_lines([
            status_line(command_id=1, host_ms="1.000", render_calls=0,
                        render_total_us=0, r100=0, r250=0, r500=0, r750=0,
                        r1000=0, render_max_us=0, heap_free=100000,
                        heap_largest=90000, stack_synth=2200, stack_usb=1100),
            status_line(command_id=2, host_ms="101.000", heap_free=81000,
                        heap_largest=70000, stack_synth=1700, stack_usb=800),
            status_line(command_id=3, host_ms="201.000", heap_free=86000,
                        heap_largest=74000, stack_synth=1800, stack_usb=850),
        ])
        self.assertEqual(report["status"], "PASS_PARSE_ONLY")
        resource = report["resource_samples"][0]
        self.assertEqual(resource["snapshot_count"], 3)
        self.assertEqual(resource["host_status_span_ms"], 200.0)
        self.assertEqual(resource["heap_free_min_observed_bytes"], 81000)
        self.assertEqual(resource["heap_largest_min_observed_bytes"], 70000)
        self.assertEqual(resource["synth_stack_min_remaining_bytes"], 1700)
        self.assertEqual(resource["usb_stack_min_remaining_bytes"], 800)
        self.assertIn("returns bytes", resource["stack_unit_basis"])
        self.assertIn("high-water values in bytes", resource["scope"])
        self.assertIn("transient heap minimum can be missed", resource["scope"])
        self.assertIn("without a visible counter/session reset", resource["scope"])

    def test_resource_summary_splits_at_control_session_change(self) -> None:
        report = status.analyze_lines([
            status_line(command_id=1, session=1, heap_free=90000),
            status_line(command_id=2, session=2, heap_free=70000),
        ])
        self.assertEqual(report["status"], "INCONCLUSIVE")
        resources = report["resource_samples"]
        self.assertEqual([item["session"] for item in resources], [1, 2])
        self.assertEqual([item["heap_free_min_observed_bytes"] for item in resources],
                         [90000, 70000])

    def test_resource_summary_splits_detectable_reboot_with_reused_session(self) -> None:
        report = status.analyze_lines([
            status_line(command_id=12, session=1, heap_free=90000),
            status_line(command_id=1, session=1, heap_free=70000),
            status_line(command_id=2, session=1, heap_free=72000),
        ])
        self.assertEqual(report["status"], "INCONCLUSIVE")
        resources = report["resource_samples"]
        self.assertEqual([item["segment_boundary_before"] for item in resources], [
            "start_of_transcript", "status_command_id_nonincreasing",
        ])
        self.assertEqual([item["snapshot_count"] for item in resources], [1, 2])
        self.assertEqual([item["heap_free_min_observed_bytes"] for item in resources],
                         [90000, 70000])

    def test_resource_summary_splits_at_all_other_detectable_boundaries(self) -> None:
        cases = [
            ("engine_changed", status_line(command_id=1),
             status_line(command_id=2, engine="LPC-SPEAK")),
            ("utterance_generation_decreased", status_line(command_id=1, generation=3),
             status_line(command_id=2, generation=2)),
            ("counter_decreased", status_line(command_id=1, underflows=1),
             status_line(command_id=2, underflows=0)),
            ("cumulative_maximum_decreased", status_line(command_id=1, render_max_us=800),
             status_line(command_id=2, render_max_us=780)),
            ("host_timestamp_moved_backwards", status_line(command_id=1, host_ms="100.0"),
             status_line(command_id=2, host_ms="99.0")),
        ]
        for reason, first, second in cases:
            with self.subTest(reason=reason):
                report = status.analyze_lines([first, second])
                resources = report["resource_samples"]
                self.assertEqual(len(resources), 2)
                self.assertEqual(resources[1]["segment_boundary_before"], reason)

    def test_unobservable_reboot_remains_one_resource_segment(self) -> None:
        report = status.analyze_lines([
            status_line(command_id=1, generation=3, underflows=0, heap_free=90000),
            status_line(command_id=2, generation=3, underflows=0, heap_free=70000),
        ])
        self.assertEqual(len(report["resource_samples"]), 1)
        self.assertEqual(report["resource_samples"][0]["snapshot_count"], 2)
        self.assertIn("without a visible counter/session reset",
                      report["resource_samples"][0]["scope"])

    def test_cli_writes_a_hash_bound_parse_only_receipt(self) -> None:
        first = status_line(command_id=1, host_ms="1.000", render_calls=0,
                            render_total_us=0, r100=0, r250=0, r500=0,
                            r750=0, r1000=0, render_max_us=0)
        second = status_line(command_id=2, host_ms="21.000")
        with tempfile.TemporaryDirectory(prefix="tts-status-test-") as temp_name:
            folder = Path(temp_name)
            transcript = folder / "status.log"
            output = folder / "receipt.json"
            raw = ("SEND STATUS\n" + first + "SEND STATUS\n" + second).encode("utf-8")
            transcript.write_bytes(raw)
            result = subprocess.run(
                [sys.executable, str(ROOT / "analyze_status_log.py"), str(transcript),
                 "--json-out", str(output)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            receipt = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(receipt["status"], "PASS_PARSE_ONLY")
            self.assertEqual(receipt["source"]["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(receipt["snapshot_count"], 2)

    def test_cli_returns_failure_for_malformed_status_line(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tts-status-test-") as temp_name:
            transcript = Path(temp_name) / "malformed.log"
            transcript.write_text("OK id=1 STATUS engine=MICROVOX\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(ROOT / "analyze_status_log.py"), str(transcript)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["status"], "FAIL")

    def test_damaged_timestamped_status_record_cannot_be_ignored(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tts-status-test-") as temp_name:
            transcript = Path(temp_name) / "damaged.log"
            first = status_line(command_id=1, host_ms="1.000", render_calls=0,
                                render_total_us=0, r100=0, r250=0, r500=0,
                                r750=0, r1000=0, render_max_us=0)
            second = status_line(command_id=2, host_ms="21.000")
            transcript.write_text(
                first + "bad-time@ms OK id=2 STATUS broken=1\\n" + second,
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, str(ROOT / "analyze_status_log.py"), str(transcript)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["status"], "FAIL")

    def test_inconclusive_cli_result_has_nonzero_exit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tts-status-test-") as temp_name:
            transcript = Path(temp_name) / "one-snapshot.log"
            transcript.write_text(status_line(), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(ROOT / "analyze_status_log.py"), str(transcript)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 3)
            self.assertEqual(json.loads(result.stdout)["status"], "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
