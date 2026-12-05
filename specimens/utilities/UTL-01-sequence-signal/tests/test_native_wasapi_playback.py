from __future__ import annotations

import hashlib
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from host import native_wasapi_playback as probe
from host import utl01, windows_identity


class PcmValidationTests(unittest.TestCase):
    def test_rejects_wrong_pcm_length_and_wrong_hash(self):
        pcm = utl01.pcm_block(0, 4)
        digest = hashlib.sha256(pcm).hexdigest()
        self.assertEqual(probe.validate_pcm_payload(pcm, 4, digest)["frames"], 4)
        with self.assertRaisesRegex(ValueError, "byte length"):
            probe.validate_pcm_payload(pcm[:-1], 4, digest)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            probe.validate_pcm_payload(pcm, 4, "0" * 64)

    def test_source_wav_validation_extracts_exact_deterministic_pcm(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "sequence.wav"
            raw = root / "sequence.pcm"
            digest = utl01.write_sequence_wave(source, 17, first_sequence=9, chunk_frames=5)
            receipt = probe._validate_and_extract_wav(source, raw, source_start_sequence=9)
            self.assertEqual(receipt["frames"], 17)
            self.assertEqual(receipt["pcm_sha256"], digest)
            self.assertEqual(raw.read_bytes(), utl01.pcm_block(9, 17))

    def test_source_wav_validation_rejects_nonsequence_samples(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "corrupt.wav"
            raw = root / "corrupt.pcm"
            utl01.write_sequence_wave(source, 8)
            data = bytearray(source.read_bytes())
            data[-1] ^= 0x80
            source.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "deterministic UTL sequence"):
                probe._validate_and_extract_wav(source, raw, 0)


class PnpBindingTests(unittest.TestCase):
    def test_rejects_selected_output_hid_container_mismatch(self):
        output_id = "{00000000-0000-0000-0000-000000000001}"
        hid_id = "{00000000-0000-0000-0000-000000000002}"
        with self.assertRaises(windows_identity.IdentityMismatch):
            probe.verify_output_hid_binding(
                7, b"opaque-hid-path", object(),
                audio_identity_for_index=lambda index: (f"private-endpoint-{index}", output_id),
                hid_container_for_path=lambda path: hid_id,
            )

    def test_verified_binding_returns_fingerprints_only(self):
        output_id = "{00000000-0000-0000-0000-000000000001}"
        endpoint = "private-endpoint-7"
        result = probe.verify_output_hid_binding(
            7, b"private-hid-path", object(),
            audio_identity_for_index=lambda index: (endpoint, output_id),
            hid_container_for_path=lambda path: output_id,
        )
        self.assertTrue(result["verified"])
        serialized = json.dumps(result)
        self.assertNotIn(endpoint, serialized)
        self.assertNotIn(output_id, serialized)
        self.assertNotIn("private-hid-path", serialized)

    def test_mismatched_container_stops_before_build_or_renderer(self):
        output_id = "{00000000-0000-0000-0000-000000000001}"
        hid_id = "{00000000-0000-0000-0000-000000000002}"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "sequence.wav"
            receipt = root / "receipt.json"
            utl01.write_sequence_wave(source, 8)
            fake_sd = types.SimpleNamespace(
                query_devices=lambda index: {"hostapi": 0, "max_output_channels": 2,
                                             "default_samplerate": 48_000},
                query_hostapis=lambda index: {"name": "Windows WASAPI"},
                WasapiSettings=lambda **kwargs: object(),
                check_output_settings=mock.Mock(),
            )
            args = types.SimpleNamespace(
                source_wav=str(source), source_start_sequence=0, target_frames=None,
                output_device=7, diagnostic_serial="UTL01-ABCDEF123456",
                period_hns=100_000, drain_events=2, timeout_seconds=35.0, hid_timeout=1.0,
            )
            with (
                mock.patch.object(probe.sys, "platform", "win32"),
                mock.patch.dict(sys.modules, {"sounddevice": fake_sd}),
                mock.patch.object(utl01, "enumerate_diagnostic_devices", return_value=[
                    {"serial": args.diagnostic_serial, "path": b"opaque-hid-path"}
                ]),
                mock.patch.object(windows_identity, "_portaudio_endpoint_identity",
                                  return_value=windows_identity.AudioEndpointIdentity("endpoint-id", output_id)),
                mock.patch.object(windows_identity, "_setupapi_hid_container_for_path", return_value=hid_id),
                mock.patch.object(probe, "_build_renderer") as build,
                mock.patch.object(probe, "_run_native_process") as render,
            ):
                with self.assertRaises(windows_identity.IdentityMismatch):
                    probe._run_trial(args, receipt)
            build.assert_not_called()
            render.assert_not_called()
            fake_sd.check_output_settings.assert_not_called()


class HidControlReportTests(unittest.TestCase):
    def test_status_control_get_report_is_parsed_and_timestamped(self):
        raw = bytearray(utl01.HID_STATUS_WIRE_BYTES)
        raw[0] = utl01.HID_STATUS_REPORT_ID
        raw[1] = utl01.HID_STATUS_VERSION
        fake_device = mock.Mock()
        fake_device.get_input_report.return_value = bytes(raw)
        fake_module = types.SimpleNamespace(device=lambda: fake_device)
        reader = utl01.HidStatusReader({"path": b"opaque"}, hid_module=fake_module)

        report = reader.read_status_control()

        fake_device.get_input_report.assert_called_once_with(
            utl01.HID_STATUS_REPORT_ID, utl01.HID_STATUS_WIRE_BYTES,
        )
        self.assertIs(report["playback_active"], False)
        self.assertIsInstance(report["host_received_monotonic_ns"], int)

    def test_status_control_get_report_fails_closed_when_hidapi_method_missing(self):
        fake_device = types.SimpleNamespace(open_path=lambda path: None)
        reader = utl01.HidStatusReader({"path": b"opaque"},
                                       hid_module=types.SimpleNamespace(device=lambda: fake_device))
        with self.assertRaisesRegex(RuntimeError, "control GET_REPORT"):
            reader.read_status_control()


class RendererVerdictTests(unittest.TestCase):
    def setUp(self):
        self.frames = 12
        self.digest = "a" * 64
        self.native = probe._good_renderer_receipt(self.frames, self.digest)

    def test_requires_zero_exit_and_matching_native_json(self):
        self.assertEqual(probe.strict_renderer_verdict(0, self.native, self.frames,
                                                       self.digest)["verdict"], "PASS")
        self.assertEqual(probe.strict_renderer_verdict(2, self.native, self.frames,
                                                       self.digest)["verdict"], "FAIL")
        self.assertEqual(probe.strict_renderer_verdict(0, None, self.frames,
                                                       self.digest)["verdict"], "FAIL")

    def test_endpoint_id_is_passed_in_environment_not_command_line(self):
        completed = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout=json.dumps(self.native), stderr="[wasapi-stage] stream-started\n",
        )
        with mock.patch.object(probe.subprocess, "run", return_value=completed) as run:
            code, receipt, process, stages = probe._run_native_process(
                Path("NativeWasapiRenderer.dll"), "private-endpoint-id", Path("source.pcm"),
                frames=self.frames, pcm_sha256=self.digest, period_hns=100_000,
                drain_events=12, tail_wait_ms=7, timeout_seconds=30,
            )
        command = run.call_args.args[0]
        environment = run.call_args.kwargs["env"]
        self.assertNotIn("private-endpoint-id", command)
        self.assertIn("--drain-events", command)
        self.assertEqual(command[command.index("--drain-events") + 1], "12")
        self.assertIn("--tail-wait-ms", command)
        self.assertEqual(command[command.index("--tail-wait-ms") + 1], "7")
        self.assertEqual(environment["UTL01_WASAPI_DEVICE_ID"], "private-endpoint-id")
        self.assertEqual(code, 0)
        self.assertIsNotNone(receipt)
        self.assertTrue(process["stdout_json_valid"])
        self.assertEqual(stages, ["[wasapi-stage] stream-started"])

    def test_renderer_and_hid_public_receipts_drop_private_identifiers(self):
        native = {**self.native, "endpoint_id": "private-endpoint-id",
                  "event_interarrival_us": {"observations": 4, "p50": 10,
                                            "endpoint_id": "private-nested-id"}}
        safe_native = probe._safe_renderer_json(native)
        safe_hid = probe._public_hid_report({"indexed_frames": 4, "hid_path": "private-hid-path"})
        serialized = json.dumps({"renderer": safe_native, "hid": safe_hid})
        self.assertNotIn("private-endpoint-id", serialized)
        self.assertNotIn("private-nested-id", serialized)
        self.assertNotIn("private-hid-path", serialized)
        self.assertIsNone(safe_native.get("event_interarrival_us"))

    def test_rejects_bad_frame_count_hash_and_event_accounting(self):
        cases = (
            {**self.native, "submitted_frames": self.frames - 1},
            {**self.native, "source_pcm_sha256": "b" * 64},
            {**self.native, "event_timeouts": 1},
            {**self.native, "empty_events": 1},
            {**self.native, "event_count": self.native["event_count"] - 1},
            {**self.native, "requested_drain_events": 3},
            {**self.native, "drain_events": 1},
            {**self.native, "buffer_frames": 5},
            {**self.native, "event_interarrival_total_qpc_ticks": 299},
            {**self.native, "event_interarrival_mean_us": 11.0},
        )
        for receipt in cases:
            with self.subTest(receipt=receipt):
                self.assertEqual(probe.strict_renderer_verdict(0, receipt, self.frames,
                                                               self.digest)["verdict"], "FAIL")

    def test_extended_drain_wait_count_passes_only_with_complete_matching_accounting(self):
        native = probe._good_renderer_receipt(self.frames, self.digest, drain_events=12)
        self.assertEqual(probe.strict_renderer_verdict(
            0, native, self.frames, self.digest, expected_drain_events=12)["verdict"], "PASS")
        for damaged in (
            {**native, "requested_drain_events": 2},
            {**native, "drain_events": 11},
            {**native, "event_count": native["event_count"] - 1},
            {**native, "submitted_frames": self.frames - 1},
        ):
            self.assertEqual(probe.strict_renderer_verdict(
                0, damaged, self.frames, self.digest, expected_drain_events=12)["verdict"], "FAIL")

    def test_bounded_tail_wait_passes_with_or_without_an_additional_event(self):
        for tail_events in (0, 1):
            native = probe._good_renderer_receipt(
                self.frames, self.digest, tail_wait_ms=7, tail_wait_events=tail_events,
            )
            with self.subTest(tail_events=tail_events):
                self.assertEqual(probe.strict_renderer_verdict(
                    0, native, self.frames, self.digest,
                    expected_tail_wait_ms=7,
                )["verdict"], "PASS")
                self.assertEqual(native["event_count"], self.frames // native["buffer_frames"] - 1
                                 + native["requested_drain_events"] + tail_events)
                self.assertEqual(native["event_interarrival_us"]["observations"], native["event_count"] - 1)

    def test_tail_wait_verdict_rejects_missing_mismatched_and_inconsistent_evidence(self):
        native = probe._good_renderer_receipt(
            self.frames, self.digest, tail_wait_ms=7, tail_wait_events=1,
        )
        damaged = (
            {**native, "requested_tail_wait_timeout_ms": 6},
            {**native, "tail_wait_events": 2},
            {**native, "event_count": native["event_count"] - 1},
            {**native, "tail_wait_elapsed_qpc_ticks": 1},
            {**native, "last_event_qpc_ticks": native["last_event_qpc_ticks"] - 1},
            {key: value for key, value in native.items()
             if key not in ("requested_tail_wait_timeout_ms", "tail_wait_events",
                            "tail_wait_elapsed_qpc_ticks", "last_required_drain_qpc_ticks",
                            "tail_wait_start_qpc_ticks", "tail_wait_end_qpc_ticks")},
        )
        for receipt in damaged:
            with self.subTest(receipt=receipt):
                self.assertEqual(probe.strict_renderer_verdict(
                    0, receipt, self.frames, self.digest, expected_tail_wait_ms=7,
                )["verdict"], "FAIL")

    def test_legacy_renderer_receipt_without_tail_fields_remains_valid_only_without_wait(self):
        legacy = {key: value for key, value in self.native.items() if not key.startswith("tail_wait_")
                  and key != "requested_tail_wait_timeout_ms"
                  and key != "last_required_drain_qpc_ticks"}
        self.assertEqual(probe.strict_renderer_verdict(
            0, legacy, self.frames, self.digest, expected_tail_wait_ms=0,
        )["verdict"], "PASS")
        self.assertEqual(probe.strict_renderer_verdict(
            0, legacy, self.frames, self.digest, expected_tail_wait_ms=7,
        )["verdict"], "FAIL")

    def test_drain_cli_is_bounded_and_defaults_to_two(self):
        parser = probe._parser()
        base = ["run", "--output-device", "1", "--diagnostic-serial", "x", "--source-wav", "x.wav"]
        self.assertEqual(parser.parse_args(base).drain_events, 2)
        self.assertEqual(parser.parse_args(base + ["--drain-events", "32"]).drain_events, 32)
        self.assertEqual(parser.parse_args(base).tail_wait_ms, 0)
        self.assertEqual(parser.parse_args(base + ["--tail-wait-ms", "7"]).tail_wait_ms, 7)
        for invalid in ("1", "33", "2.5"):
            with self.subTest(invalid=invalid), self.assertRaises(SystemExit), \
                 contextlib.redirect_stderr(io.StringIO()):
                parser.parse_args(base + ["--drain-events", invalid])
        for invalid in ("-1", "101", "2.5"):
            with self.subTest(tail_wait=invalid), self.assertRaises(SystemExit), \
                 contextlib.redirect_stderr(io.StringIO()):
                parser.parse_args(base + ["--tail-wait-ms", invalid])

    def test_retains_exact_qpc_event_range_sum_and_mean_without_private_ids(self):
        safe = probe._safe_renderer_json(self.native)
        self.assertEqual(safe["first_event_qpc_ticks"], 110)
        self.assertEqual(safe["last_event_qpc_ticks"], 410)
        self.assertEqual(safe["event_interarrival_total_qpc_ticks"], 300)
        self.assertEqual(safe["event_interarrival_mean_us"], 10.0)

    def test_target_prefix_can_pass_while_full_source_fails_on_guard_tail(self):
        target_frames = 10
        source_frames = 12
        final = probe._target_report(indexed=10, first=100, last=109, wraps=0)
        full = {
            "verdict": "FAIL",
            "reason": "firmware callback sequence bounds/count differ from the transmitted WAV",
            "generation": 3,
            "indexed_frames": 10,
        }
        target = probe.qualify_target_prefix(full, final, target_frames=target_frames,
                                             source_frames=source_frames, source_start_sequence=100)
        self.assertEqual(target["verdict"], "PASS")
        self.assertEqual(target["guard_tail_frames"], 2)
        self.assertEqual(probe.combine_verdict(
            {"verdict": "PASS"}, {"verdict": "FAIL"})["verdict"], "FAIL")
        self.assertEqual(probe.combine_verdict(
            {"verdict": "PASS"}, target)["verdict"], "PASS")

    def test_target_prefix_pass_does_not_promote_full_trial_to_pass(self):
        full = {"verdict": "FAIL", "reason": "tail shortfall"}
        target = {"verdict": "PASS", "reason": "prefix is contiguous"}
        full_outcome, target_outcome, overall = probe.combine_trial_verdicts(
            {"verdict": "PASS"}, full, target)
        self.assertEqual(full_outcome["verdict"], "FAIL")
        self.assertEqual(target_outcome["verdict"], "PASS")
        self.assertEqual(overall["verdict"], "FAIL")
        self.assertEqual(overall["full_stream_verdict"], "FAIL")
        self.assertEqual(overall["target_prefix_verdict"], "PASS")

    def test_target_prefix_can_pass_when_generation_matched_first_error_is_after_prefix(self):
        target_frames = 10
        source_frames = 12
        generation = 24
        final = {
            **probe._target_report(indexed=14, first=100, last=111, wraps=0),
            "snapshot_generation": generation,
            "current_generation": 25,
            "playback_active": False,
            "sequence_mismatch_frames": 2,
            "duplicated_frames": 1,
            "reordered_frames": 1,
        }
        full = {
            "verdict": "FAIL",
            "reason": "firmware playback callback reported sequence, alignment, or deadline errors",
            "generation": generation,
        }
        diagnostics = {
            "status": "AVAILABLE",
            "report": {"first_discontinuity_available": True, "counter_saturated": False},
            "callback_generation_association": {
                "status": "ASSOCIATED", "snapshot_generation": generation,
                "per_generation_callback_counters": {
                    "playback_callback_count": 10,
                    "first_discontinuity_callback": 8,
                    "first_discontinuity_expected": 112,
                    "first_discontinuity_received": 110,
                    "first_discontinuity_frame_offset": 11,
                },
            },
            "post_read_generation_bracket": {
                "status": "STABLE",
                "id3_read_completed_monotonic_ns": 200,
                "before_report": {"host_received_monotonic_ns": 190,
                                  "playback_active": False, "current_generation": 25,
                                  "snapshot_generation": generation},
                "after_report": {"host_received_monotonic_ns": 210,
                                 "playback_active": False, "current_generation": 25,
                                 "snapshot_generation": generation},
            },
        }
        target = probe.qualify_target_prefix(
            full, final, diagnostics, target_frames=target_frames,
            source_frames=source_frames, source_start_sequence=100,
        )
        self.assertEqual(target["verdict"], "PASS")
        self.assertEqual(target["first_discontinuity"]["expected_offset_from_source_start"], 12)
        self.assertEqual(target["first_discontinuity"]["received_offset_from_source_start"], 10)
        full_outcome, target_outcome, overall = probe.combine_trial_verdicts(
            {"verdict": "PASS"}, full, target,
        )
        self.assertEqual(full_outcome["verdict"], "FAIL")
        self.assertEqual(target_outcome["verdict"], "PASS")
        self.assertEqual(overall["verdict"], "FAIL")

    def test_target_prefix_rejects_unlocalized_or_pre_boundary_errors(self):
        target_frames = 10
        source_frames = 12
        generation = 24
        final = {
            **probe._target_report(indexed=14, first=100, last=111, wraps=0),
            "snapshot_generation": generation,
            "current_generation": 25,
            "playback_active": False,
            "sequence_mismatch_frames": 2,
            "duplicated_frames": 1,
            "reordered_frames": 1,
        }
        full = {
            "verdict": "FAIL",
            "reason": "firmware playback callback reported sequence, alignment, or deadline errors",
            "generation": generation,
        }
        base_diagnostics = {
            "status": "AVAILABLE",
            "report": {"first_discontinuity_available": True, "counter_saturated": False},
            "callback_generation_association": {
                "status": "ASSOCIATED", "snapshot_generation": generation,
                "per_generation_callback_counters": {
                    "playback_callback_count": 10,
                    "first_discontinuity_callback": 8,
                    "first_discontinuity_expected": 112,
                    "first_discontinuity_received": 110,
                    "first_discontinuity_frame_offset": 11,
                },
            },
            "post_read_generation_bracket": {
                "status": "STABLE",
                "id3_read_completed_monotonic_ns": 200,
                "before_report": {"host_received_monotonic_ns": 190,
                                  "playback_active": False, "current_generation": 25,
                                  "snapshot_generation": generation},
                "after_report": {"host_received_monotonic_ns": 210,
                                 "playback_active": False, "current_generation": 25,
                                 "snapshot_generation": generation},
            },
        }
        cases = (
            (None, "ID 3 diagnostics are unavailable"),
            ({**base_diagnostics,
              "callback_generation_association": {
                  **base_diagnostics["callback_generation_association"], "snapshot_generation": 23}},
             "do not match the failed callback generation"),
            ({**base_diagnostics, "report": {"first_discontinuity_available": False,
                                                "counter_saturated": False}},
             "unavailable or saturated"),
            ({**base_diagnostics, "post_read_generation_bracket": {
                **base_diagnostics["post_read_generation_bracket"], "status": "CHANGED"}},
             "stable stopped generation"),
            ({**base_diagnostics, "post_read_generation_bracket": {
                **base_diagnostics["post_read_generation_bracket"],
                "after_report": {
                    **base_diagnostics["post_read_generation_bracket"]["after_report"],
                    "current_generation": 26,
                }}},
             "Report 2 changed generation"),
            ({**base_diagnostics,
              "callback_generation_association": {
                  **base_diagnostics["callback_generation_association"],
                  "per_generation_callback_counters": {
                      "playback_callback_count": 10,
                      "first_discontinuity_callback": 8,
                      "first_discontinuity_expected": 109,
                      "first_discontinuity_received": 108,
                      "first_discontinuity_frame_offset": 11,
                  }}},
             "not wholly after the target prefix"),
            ({**base_diagnostics,
              "callback_generation_association": {
                  **base_diagnostics["callback_generation_association"],
                  "per_generation_callback_counters": {
                      "playback_callback_count": 10,
                      "first_discontinuity_callback": 8,
                      "first_discontinuity_expected": 112,
                      "first_discontinuity_received": 112,
                      "first_discontinuity_frame_offset": 11,
                  }}},
             "internally inconsistent"),
            ({**base_diagnostics,
              "callback_generation_association": {
                  **base_diagnostics["callback_generation_association"],
                  "per_generation_callback_counters": {
                      "playback_callback_count": 7,
                      "first_discontinuity_callback": 8,
                      "first_discontinuity_expected": 112,
                      "first_discontinuity_received": 110,
                      "first_discontinuity_frame_offset": 11,
                  }}},
             "internally inconsistent"),
            ({**base_diagnostics,
              "callback_generation_association": {
                  **base_diagnostics["callback_generation_association"],
                  "per_generation_callback_counters": {
                      "playback_callback_count": 10,
                      "first_discontinuity_callback": 8,
                      "first_discontinuity_expected": 112,
                      "first_discontinuity_received": 110,
                      "first_discontinuity_frame_offset": 49,
                  }}},
             "internally inconsistent"),
        )
        for diagnostics, reason in cases:
            with self.subTest(reason=reason):
                result = probe.qualify_target_prefix(
                    full, final, diagnostics, target_frames=target_frames,
                    source_frames=source_frames, source_start_sequence=100,
                )
                expected_verdict = "FAIL"
                if diagnostics is not None and reason in (
                        "do not match the failed callback generation",
                        "unavailable or saturated", "stable stopped generation",
                        "Report 2 changed generation",
                        "internally inconsistent"):
                    expected_verdict = "INCONCLUSIVE"
                self.assertEqual(result["verdict"], expected_verdict)
                self.assertIn(reason, result["reason"])

        nonlocal_error = {**final, "callback_budget_overruns": 1}
        result = probe.qualify_target_prefix(
            full, nonlocal_error, base_diagnostics, target_frames=target_frames,
            source_frames=source_frames, source_start_sequence=100,
        )
        self.assertEqual(result["verdict"], "FAIL")
        self.assertIn("non-localizable", result["reason"])

    def test_target_fails_when_prefix_has_integrity_errors(self):
        final = probe._target_report(indexed=12, first=100, last=111, wraps=0)
        final["missing_frames"] = 1
        full = {
            "verdict": "FAIL",
            "reason": "firmware callback reported sequence, alignment, or deadline errors",
        }
        target = probe.qualify_target_prefix(full, final, target_frames=10,
                                             source_frames=12, source_start_sequence=100)
        self.assertEqual(target["verdict"], "FAIL")

    def test_full_target_requires_exact_full_receipt(self):
        final = probe._target_report(indexed=12, first=100, last=111, wraps=0)
        pass_receipt = {"verdict": "PASS", "reason": "all source samples accepted"}
        self.assertEqual(probe.qualify_target_prefix(
            pass_receipt, final, target_frames=12, source_frames=12,
            source_start_sequence=100)["verdict"], "PASS")
        short_receipt = {
            "verdict": "FAIL",
            "reason": "firmware callback sequence bounds/count differ from the transmitted WAV",
        }
        self.assertEqual(probe.qualify_target_prefix(
            short_receipt, final, target_frames=12, source_frames=12,
            source_start_sequence=100)["verdict"], "FAIL")


class FirmwareQueueDiagnosticsTests(unittest.TestCase):
    @staticmethod
    def _available_result():
        return {
            "status": "AVAILABLE",
            "verdict": "OBSERVED",
            "report_id": 3,
            "transport": "HID control GET_REPORT Feature; no periodic interrupt traffic",
            "host_received_monotonic_ns": 123456789,
            "report": {
                "queue_diagnostics_available": True,
                "first_discontinuity_available": True,
                "fifo_observation_available": True,
                "counter_saturated": False,
                "queued_packets": 1,
                "queue_high_water_packets": 4,
                "full_events": 2,
                "stale_packets": 3,
                "invalid_packets": 4,
                "fifo_overflow_observations": 5,
                "fifo_high_water_bytes": 6,
                "fifo_capacity_bytes": 7,
                "enqueued_packets": 8,
                "dequeued_packets": 9,
                "enqueued_bytes": 10,
                "dequeued_bytes": 11,
                "playback_callback_count": 12,
                "playback_callback_bytes": 13,
                "first_discontinuity_callback": 14,
                "first_discontinuity_expected": 15,
                "first_discontinuity_received": 16,
                "first_discontinuity_frame_offset": 17,
                "last_callback_byte_length": 18,
            },
        }

    def test_brackets_id3_with_ordered_control_report2_reads(self):
        events = []
        snapshots = [{"reports": [{
                "host_received_monotonic_ns": 101,
                "current_generation": 49,
                "snapshot_generation": 47,
                "snapshot_matches_current_generation": False,
                "playback_active": False,
            }]}]
        controls = [
            {"host_received_monotonic_ns": 123456788, "current_generation": 49,
             "snapshot_generation": 47, "snapshot_matches_current_generation": False,
             "playback_active": False},
            {"host_received_monotonic_ns": 123456790, "current_generation": 49,
             "snapshot_generation": 47, "snapshot_matches_current_generation": False,
             "playback_active": False},
        ]

        class Reader:
            def wait_for_after(self, after_ns, timeout_seconds):
                events.append(("wait", after_ns, timeout_seconds))

            def snapshot(self):
                events.append(("snapshot",))
                return snapshots.pop(0)

            def read_queue_diagnostics(self):
                events.append(("id3",))
                return FirmwareQueueDiagnosticsTests._available_result()

            def read_status_control(self):
                events.append(("control-report2",))
                return controls.pop(0)

        snapshot, final, result = probe._read_final_status_and_queue_diagnostics(
            Reader(), after_ns=100, timeout_seconds=2.5)
        self.assertEqual([item[0] for item in events],
                         ["wait", "snapshot", "control-report2", "id3", "control-report2"])
        self.assertEqual(events[0], ("wait", 100, 2.5))
        self.assertEqual(snapshot["reports"][0], final)
        self.assertEqual(result["status"], "AVAILABLE")
        association = result["callback_generation_association"]
        self.assertEqual(association["status"], "ASSOCIATED")
        self.assertEqual(association["source"], "pre_id3_control_report_2.snapshot_generation")
        self.assertEqual(association["snapshot_generation"], 47)
        self.assertEqual(association["current_generation"], 49)
        self.assertFalse(association["snapshot_matches_current_generation"])
        self.assertEqual(association["per_generation_callback_counters"]["playback_callback_count"], 12)
        self.assertEqual(result["cumulative_since_boot"]["fields"]["full_events"], 2)
        self.assertEqual(result["cumulative_since_boot"]["generation_association"],
                         "none; cumulative queue/FIFO counters since boot")
        self.assertEqual(result["post_read_generation_bracket"]["status"], "STABLE")
        self.assertEqual(result["post_read_generation_bracket"]["before_report"]["snapshot_generation"], 47)
        self.assertEqual(result["post_read_generation_bracket"]["after_report"]["snapshot_generation"], 47)
        self.assertIn("ordered HID control GET_REPORT", result["post_read_generation_bracket"]["transport"])

    def test_interrupt_report_arrival_cannot_substitute_for_control_generation_bracket(self):
        class Reader:
            def wait_for_after(self, after_ns, timeout_seconds):
                pass

            def snapshot(self):
                return {"reports": [{
                    "host_received_monotonic_ns": 101, "current_generation": 49,
                    "snapshot_generation": 47, "snapshot_matches_current_generation": False,
                    "playback_active": False,
                }]}

            def read_queue_diagnostics(self):
                return FirmwareQueueDiagnosticsTests._available_result()

        _, _, result = probe._read_final_status_and_queue_diagnostics(
            Reader(), after_ns=100, timeout_seconds=0.1)
        self.assertEqual(result["status"], "AVAILABLE")
        self.assertEqual(result["post_read_generation_bracket"]["status"], "INCONCLUSIVE")
        self.assertIn("ordered control Report 2", result["post_read_generation_bracket"]["reason"])

    def test_unavailable_feature_report_is_inconclusive_and_nonfatal(self):
        class Reader:
            def read_queue_diagnostics(self):
                return {"status": "NOT-AVAILABLE", "verdict": "OBSERVED",
                        "reason": "firmware has no ID 3"}

        result = probe._read_queue_diagnostics(Reader(), None)
        self.assertEqual(result["status"], "NOT-AVAILABLE")
        self.assertEqual(result["verdict"], "INCONCLUSIVE")
        # Optional ID 3 is deliberately not an input to playback adjudication.
        self.assertEqual(probe.combine_verdict({"verdict": "PASS"}, {"verdict": "PASS"})["verdict"], "PASS")

    def test_missing_reader_method_and_malformed_report_are_inconclusive(self):
        missing = probe._read_queue_diagnostics(object(), None)
        self.assertEqual(missing["status"], "NOT-AVAILABLE")
        self.assertEqual(missing["verdict"], "INCONCLUSIVE")

        malformed = self._available_result()
        malformed["report"] = {"queue_diagnostics_available": True}

        class Reader:
            def read_queue_diagnostics(self):
                return malformed

        result = probe._read_queue_diagnostics(Reader(), None)
        self.assertEqual(result["status"], "NOT-AVAILABLE")
        self.assertEqual(result["verdict"], "INCONCLUSIVE")
        self.assertNotIn("callback_generation_association", result)

    def test_stale_report2_is_not_used_for_id3_generation_association(self):
        events = []

        class Reader:
            def wait_for_after(self, _after_ns, _timeout_seconds):
                events.append("wait")
                return False

            def snapshot(self):
                events.append("snapshot")
                return {"reports": [{
                    "host_received_monotonic_ns": 99,
                    "current_generation": 49,
                    "snapshot_generation": 47,
                    "snapshot_matches_current_generation": False,
                    "playback_active": False,
                }]}

            def read_queue_diagnostics(self):
                events.append("id3")
                return FirmwareQueueDiagnosticsTests._available_result()

        _snapshot, final, result = probe._read_final_status_and_queue_diagnostics(
            Reader(), after_ns=100, timeout_seconds=0)
        self.assertEqual(events, ["wait", "snapshot", "id3"])
        self.assertIsNone(final)
        self.assertEqual(result["post_read_generation_bracket"]["status"], "INCONCLUSIVE")
        association = result["callback_generation_association"]
        self.assertEqual(association["status"], "INCONCLUSIVE")
        self.assertIsNone(association["snapshot_generation"])
        self.assertIsNone(association["current_generation"])


class OfflineCliTests(unittest.TestCase):
    def test_python_self_test_requires_no_native_runtime_or_device(self):
        receipt = probe.run_self_tests()
        self.assertEqual(receipt["verdict"], "PASS")
        self.assertEqual(receipt["device_queries"], 0)
        self.assertFalse(receipt["audio_stream_opened"])

    @unittest.skipUnless(shutil.which("dotnet"), "native CLI self-test requires the .NET SDK; Python checks run separately")
    def test_self_test_is_no_device_path(self):
        script = Path(probe.__file__).resolve()
        result = subprocess.run([sys.executable, str(script), "--self-test"],
                                capture_output=True, text=True, check=False, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["verdict"], "PASS")
        self.assertEqual(receipt["device_queries"], 0)
        self.assertFalse(receipt["audio_stream_opened"])

    @unittest.skipUnless(shutil.which("dotnet"), "dotnet SDK is required for the offline build test")
    def test_build_only_compiles_without_device_enumeration(self):
        script = Path(probe.__file__).resolve()
        result = subprocess.run([sys.executable, str(script), "build-only"],
                                capture_output=True, text=True, check=False, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["verdict"], "PASS")
        self.assertEqual(receipt["device_queries"], 0)
        self.assertFalse(receipt["audio_stream_opened"])
        self.assertEqual(len(receipt["assembly_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
