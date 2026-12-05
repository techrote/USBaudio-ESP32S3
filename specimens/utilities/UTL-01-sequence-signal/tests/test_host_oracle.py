import struct
import tempfile
import unittest
import wave
import json
import io
import contextlib
import time
import hashlib
from pathlib import Path
from unittest.mock import patch

from host import utl01
from host.utl01 import (
    SequenceAnalyzer,
    analyze_wave,
    encode_frame,
    encode_pcm,
    _open_wasapi_stream,
    parse_hid_playback_status,
    qualify_playback_callback_receipt,
    enumerate_diagnostic_devices,
    _safe_audio_device_info,
    _safe_hid_device_info,
    write_sequence_wave,
)


def pcm_for(sequences):
    return b"".join(encode_pcm(value) for value in sequences)


def write_wave(path, pcm, *, rate=48000, channels=2, width=2):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(width)
        output.setframerate(rate)
        output.writeframes(pcm)


def write_riff_wave(path, fmt, pcm, extra_chunks=()):
    def chunk(name, payload):
        pad = b"\0" if len(payload) & 1 else b""
        return name + struct.pack("<I", len(payload)) + payload + pad

    body = b"WAVE" + chunk(b"fmt ", fmt)
    body += b"".join(chunk(name, payload) for name, payload in extra_chunks)
    body += chunk(b"data", pcm)
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)


class SequenceCodecTests(unittest.TestCase):
    def test_record_cli_requires_explicit_firmware_provenance(self):
        arguments = [
            "record", "--input-device", "1", "--output", "capture.wav", "--duration", "1",
        ]
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            utl01.parser().parse_args(arguments)
        self.assertEqual(raised.exception.code, 2)

        parsed = utl01.parser().parse_args(arguments + [
            "--firmware-profile", "utl01-test-profile", "--firmware-sha256", "a" * 64,
        ])
        self.assertEqual(parsed.firmware_profile, "utl01-test-profile")
        self.assertEqual(parsed.firmware_sha256, "a" * 64)

    def test_record_rejects_invalid_firmware_provenance_before_loading_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = record_args(Path(tmp) / "capture.wav")
            with patch.object(utl01, "_load_sounddevice", side_effect=AssertionError("audio must not load")):
                args.firmware_profile = "invalid profile"
                with self.assertRaisesRegex(ValueError, "firmware-profile"):
                    utl01.record(args)
                args.firmware_profile = "utl01-test-profile"
                args.firmware_sha256 = "not-a-sha256"
                with self.assertRaisesRegex(ValueError, "firmware-sha256"):
                    utl01.record(args)

    def test_codec_round_trip_across_wrap_and_large_sample(self):
        for value in (0, 1, 0x123456, 0x07FFFFF, 0x0800000, 0x0FFFFFFE, 0x0FFFFFFF, 0x10000000):
            frame = encode_frame(value)
            decoded = SequenceAnalyzer()
            decoded.update(struct.pack("<hh", *frame))
            report = decoded.result(1)
            self.assertEqual(report["verdict"], "PASS")
            self.assertEqual(report["first_sequence"], value & 0x0FFFFFFF)

    def test_clean_sequence_and_incremental_chunking(self):
        raw = pcm_for(range(1200))
        analyzer = SequenceAnalyzer()
        analyzer.update(raw[: 137 * 4])
        analyzer.update(raw[137 * 4 : 823 * 4])
        analyzer.update(raw[823 * 4 :])
        report = analyzer.result(1200)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["frames"], 1200)
        self.assertEqual(report["sequence_mismatch_frames"], 0)
        self.assertEqual(report["peak_pcm16"], 8192)

    def test_modular_counter_wrap_is_not_a_gap(self):
        analyzer = SequenceAnalyzer()
        analyzer.update(pcm_for((0x0FFFFFFE, 0x0FFFFFFF, 0, 1, 2)))
        report = analyzer.result(5)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["sequence_wraps"], 1)
        self.assertEqual(report["missing_frames"], 0)

    def test_missing_duplicate_and_reordered_frames_are_separate(self):
        missing = SequenceAnalyzer()
        missing.update(pcm_for((10, 11, 13)))
        self.assertEqual(missing.result(3)["missing_frames"], 1)

        duplicated = SequenceAnalyzer()
        duplicated.update(pcm_for((10, 11, 11, 12)))
        self.assertEqual(duplicated.result(4)["duplicated_frames"], 1)
        self.assertEqual(duplicated.result(4)["missing_frames"], 0)

        reordered = SequenceAnalyzer()
        reordered.update(pcm_for((10, 12, 11, 13)))
        result = reordered.result(4)
        self.assertEqual(result["forward_gap_frames"], 1)
        self.assertEqual(result["missing_frames"], 0)
        self.assertEqual(result["late_arrival_frames"], 1)
        self.assertEqual(result["reordered_frames"], 1)

    def test_out_of_window_reorder_cannot_evict_a_recent_duplicate(self):
        analyzer = SequenceAnalyzer()
        analyzer.update(pcm_for((0, *range(2, 302), 1, 257)))
        result = analyzer.result(303)
        self.assertEqual(result["missing_frames"], 1)
        self.assertEqual(result["late_arrival_frames"], 0)
        self.assertEqual(result["duplicated_frames"], 1)
        self.assertEqual(result["reordered_frames"], 1)

    def test_sequence_detects_corruption_and_silence(self):
        valid = bytearray(encode_pcm(44))
        valid[0] ^= 0x01
        analyzer = SequenceAnalyzer()
        analyzer.update(encode_pcm(43) + valid + encode_pcm(45))
        result = analyzer.result(3)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertGreater(result["sequence_mismatch_frames"], 0)

        silence = SequenceAnalyzer()
        silence.update(bytes(4 * 100))
        self.assertEqual(silence.result(1)["verdict"], "FAIL")

    def test_exact_startup_silence_is_bounded_and_reported(self):
        analyzer = SequenceAnalyzer()
        analyzer.update(bytes(4 * 12) + pcm_for(range(20, 120)))
        result = analyzer.result(100)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["startup_silence_frames"], 12)
        self.assertEqual(result["indexed_sequence_frames"], 100)

        too_long = SequenceAnalyzer()
        too_long.update(bytes(4 * (48_000 + 1)) + pcm_for(range(2)))
        result = too_long.result(2)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(result["startup_prefill_exceeded_frames"], 1)

    def test_noncanonical_pcm_prefix_and_post_sync_silence_fail(self):
        noncanonical = SequenceAnalyzer()
        noncanonical.update(struct.pack("<hh", 12345, 0) + pcm_for(range(4)))
        self.assertEqual(noncanonical.result(4)["verdict"], "FAIL")
        self.assertEqual(noncanonical.result(4)["invalid_codeword_frames"], 1)

        after_lock = SequenceAnalyzer()
        after_lock.update(pcm_for((10, 11)) + bytes(4) + pcm_for((13,)))
        result = after_lock.result(3)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(result["invalid_codeword_frames"], 1)

    def test_pcm_high_bits_are_rejected_instead_of_masked(self):
        analyzer = SequenceAnalyzer()
        analyzer.update(struct.pack("<hh", 24542, -1))
        result = analyzer.result(1)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(result["invalid_codeword_frames"], 1)

    def test_channel_swap_is_rejected(self):
        swapped = bytearray()
        for value in range(1000, 1100):
            left, right = encode_frame(value)
            swapped.extend(struct.pack("<hh", right, left))
        analyzer = SequenceAnalyzer()
        analyzer.update(swapped)
        result = analyzer.result(100)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertGreater(result["sequence_mismatch_frames"] + result["missing_frames"] +
                           result["duplicated_frames"] + result["reordered_frames"], 0)

    def test_partial_frame_and_insufficient_capture_are_not_pass(self):
        analyzer = SequenceAnalyzer()
        with self.assertRaises(ValueError):
            analyzer.update(b"\x00")
        short = SequenceAnalyzer()
        short.update(pcm_for(range(10)))
        self.assertEqual(short.result(100)["verdict"], "INCONCLUSIVE")

    def test_expected_sequence_boundaries_reject_missing_prefix_and_suffix(self):
        missing_prefix = SequenceAnalyzer()
        missing_prefix.update(pcm_for(range(5, 10)))
        prefix_result = missing_prefix.result(
            1, expected_first_sequence=0, expected_sequence_frames=10
        )
        self.assertEqual(prefix_result["verdict"], "FAIL")
        self.assertEqual(
            prefix_result["sequence_boundary_check"]["missing_prefix_frames"], 5
        )
        self.assertEqual(
            prefix_result["sequence_boundary_check"]["missing_suffix_frames"], 0
        )

        missing_suffix = SequenceAnalyzer()
        missing_suffix.update(pcm_for(range(10)))
        suffix_result = missing_suffix.result(
            1, expected_first_sequence=0, expected_sequence_frames=12
        )
        self.assertEqual(suffix_result["verdict"], "FAIL")
        self.assertEqual(
            suffix_result["sequence_boundary_check"]["missing_suffix_frames"], 2
        )

    def test_expected_sequence_boundaries_support_modular_wrap(self):
        start = 0x0FFFFFFC
        analyzer = SequenceAnalyzer()
        analyzer.update(pcm_for(range(start, start + 8)))
        result = analyzer.result(
            8, expected_first_sequence=start, expected_sequence_frames=8
        )
        self.assertEqual(result["verdict"], "PASS", result)
        self.assertTrue(result["sequence_boundary_check"]["matches"])

    def test_declared_stop_boundary_tolerance_is_bounded_and_reported(self):
        within = SequenceAnalyzer()
        within.update(pcm_for(range(8)))
        result = within.result(
            1, expected_first_sequence=0, expected_sequence_frames=10,
            stop_boundary_tolerance_frames=2,
        )
        self.assertEqual(result["verdict"], "PASS", result)
        self.assertFalse(result["sequence_boundary_check"]["exact_match"])
        self.assertEqual(
            result["sequence_boundary_check"]["tolerated_stop_shortfall_frames"], 2
        )

        beyond = SequenceAnalyzer()
        beyond.update(pcm_for(range(7)))
        result = beyond.result(
            1, expected_first_sequence=0, expected_sequence_frames=10,
            stop_boundary_tolerance_frames=2,
        )
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(
            result["sequence_boundary_check"]["missing_suffix_frames"], 3
        )

    def test_declared_post_window_drain_is_bounded_and_reported(self):
        within = SequenceAnalyzer()
        within.update(pcm_for(range(13)))
        result = within.result(
            1, expected_first_sequence=0, expected_sequence_frames=10,
            post_window_tolerance_frames=3,
        )
        self.assertEqual(result["verdict"], "PASS", result)
        self.assertFalse(result["sequence_boundary_check"]["exact_match"])
        self.assertEqual(
            result["sequence_boundary_check"]["tolerated_post_window_frames"], 3
        )

        beyond = SequenceAnalyzer()
        beyond.update(pcm_for(range(14)))
        result = beyond.result(
            1, expected_first_sequence=0, expected_sequence_frames=10,
            post_window_tolerance_frames=3,
        )
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual(
            result["sequence_boundary_check"]["unexpected_suffix_frames"], 4
        )

    def test_startup_silence_limit_is_enforced_separately(self):
        analyzer = SequenceAnalyzer()
        analyzer.update(bytes(4 * 3) + pcm_for(range(2)))
        result = analyzer.result(
            1, expected_first_sequence=0, expected_sequence_frames=2,
            maximum_startup_silence_frames=2,
        )
        self.assertEqual(result["verdict"], "FAIL")
        self.assertTrue(any("startup silence" in error for error in
                            result["sequence_boundary_check"]["errors"]))

    def test_expected_sequence_boundary_arguments_are_validated(self):
        with self.assertRaises(ValueError):
            SequenceAnalyzer().result(expected_first_sequence=0x10000000)
        with self.assertRaises(ValueError):
            SequenceAnalyzer().result(expected_sequence_frames=0)
        with self.assertRaises(ValueError):
            SequenceAnalyzer().result(post_window_tolerance_frames=-1)

    def test_generator_writes_reproducible_pcm_wave(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "first.wav"
            second = Path(tmp) / "second.wav"
            digest1 = write_sequence_wave(first, 4096, 0x0FFFFFF0, 257)
            digest2 = write_sequence_wave(second, 4096, 0x0FFFFFF0, 513)
            self.assertEqual(digest1, digest2)
            self.assertEqual(analyze_wave(first, 4096)["verdict"], "PASS")

    def test_wrong_format_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wrong.wav"
            write_wave(path, bytes(4 * 8), rate=44100, channels=1)
            result = analyze_wave(path, 1)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertTrue(result["structural_errors"])

    def test_pcm_header_requires_full_pcm16_format_fields(self):
        valid_pcm = pcm_for(range(8))
        cases = (
            ("12-bit", struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 12)),
            ("bad block alignment", struct.pack("<HHIIHH", 1, 2, 48000, 192000, 7, 16)),
            ("bad byte rate", struct.pack("<HHIIHH", 1, 2, 48000, 191996, 4, 16)),
        )
        with tempfile.TemporaryDirectory() as tmp:
            for label, fmt in cases:
                with self.subTest(label=label):
                    path = Path(tmp) / f"{label}.wav"
                    write_riff_wave(path, fmt, valid_pcm)
                    result = analyze_wave(path, 8)
                    self.assertEqual(result["verdict"], "FAIL")
                    self.assertTrue(result["structural_errors"])

    def test_conflicting_duplicate_fmt_chunk_is_rejected(self):
        good_fmt = struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 16)
        bad_fmt = struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 12)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate-fmt.wav"
            write_riff_wave(path, good_fmt, pcm_for(range(8)), ((b"fmt ", bad_fmt),))
            result = analyze_wave(path, 8)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertTrue(any("multiple WAV fmt" in e for e in result["structural_errors"]))

    def test_data_chunk_before_fmt_is_rejected(self):
        fmt = struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 16)
        data = pcm_for(range(8))
        body = b"WAVE" + b"data" + struct.pack("<I", len(data)) + data
        body += b"fmt " + struct.pack("<I", len(fmt)) + fmt
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data-before-fmt.wav"
            path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
            result = analyze_wave(path, 8)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertTrue(any("before its fmt" in e for e in result["structural_errors"]))

    def test_missing_odd_chunk_pad_at_riff_end_is_rejected(self):
        fmt = struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 16)
        data = pcm_for(range(8))
        body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt
        body += b"data" + struct.pack("<I", len(data)) + data
        body += b"LIST" + struct.pack("<I", 1) + b"x"  # RIFF requires one pad byte.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing-riff-pad.wav"
            path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
            result = analyze_wave(path, 8)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertTrue(any("declared boundary" in e for e in result["structural_errors"]))

    def test_valid_extensible_pcm16_stereo_is_supported(self):
        guid_pcm = bytes.fromhex("0100000000001000800000aa00389b71")
        fmt = struct.pack("<HHIIHHHHI16s", 0xFFFE, 2, 48000, 192000, 4, 16, 22, 16, 3, guid_pcm)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "extensible-pcm16.wav"
            write_riff_wave(path, fmt, pcm_for(range(8)))
            result = analyze_wave(path, 8)
            self.assertEqual(result["verdict"], "PASS", result["structural_errors"])
            self.assertEqual(result["wave_format"]["format"], "WAVE_FORMAT_EXTENSIBLE")

    def test_analyze_json_cannot_overwrite_input_or_hard_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "capture.wav"
            write_sequence_wave(path, 16)
            original = path.read_bytes()
            stderr = io.StringIO()
            args = ["analyze", "--input", str(path), "--json", str(path), "--minimum-frames", "1"]
            with contextlib.redirect_stderr(stderr):
                exit_code = utl01.main(args)
            self.assertEqual(exit_code, 2)
            self.assertEqual(path.read_bytes(), original)
            self.assertIn("must not alias", stderr.getvalue())

            linked = root / "capture-link.wav"
            linked.hardlink_to(path)
            with contextlib.redirect_stderr(io.StringIO()):
                exit_code = utl01.main(["analyze", "--input", str(path), "--json", str(linked)])
            self.assertEqual(exit_code, 2)
            self.assertEqual(path.read_bytes(), original)

    def test_truncated_data_is_rejected_against_wave_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "truncated.wav"
            write_sequence_wave(path, 1000)
            path.write_bytes(path.read_bytes()[:-16])
            result = analyze_wave(path, 1)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertTrue(any("declares" in error for error in result["structural_errors"]))

    def test_partial_final_stereo_frame_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "partial-frame.wav"
            pcm = pcm_for(range(8)) + encode_pcm(8)[:2]
            write_wave(path, pcm)
            result = analyze_wave(path, 8)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertTrue(any("partial stereo frame" in error for error in result["structural_errors"]))

    def test_duplex_stream_uses_input_then_output_portaudio_order(self):
        class FakeSoundDevice:
            def RawStream(self, **kwargs):
                self.duplex_kwargs = kwargs
                return "duplex"

            def RawInputStream(self, **kwargs):
                self.input_kwargs = kwargs
                return "input"

        fake = FakeSoundDevice()
        wasapi = object()
        result = _open_wasapi_stream(fake, 4, 9, wasapi, 480, "low")
        self.assertEqual(result, "duplex")
        self.assertEqual(fake.duplex_kwargs["device"], (4, 9))
        self.assertEqual(fake.duplex_kwargs["channels"], (2, 2))
        self.assertEqual(fake.duplex_kwargs["extra_settings"], (wasapi, wasapi))

        callback = object()
        result = _open_wasapi_stream(fake, 4, 9, wasapi, 480, "low", callback=callback)
        self.assertEqual(result, "duplex")
        self.assertIs(fake.duplex_kwargs["callback"], callback)

        result = _open_wasapi_stream(fake, 4, None, wasapi, 480, "low")
        self.assertEqual(result, "input")
        self.assertEqual(fake.input_kwargs["device"], 4)
        self.assertEqual(fake.input_kwargs["channels"], 2)
        self.assertEqual(fake.input_kwargs["extra_settings"], wasapi)

    def test_generator_rejects_nonpositive_chunk_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                write_sequence_wave(Path(tmp) / "bad.wav", 10, chunk_frames=0)

    def test_fake_wasapi_capture_exercises_writer_and_pass_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sd = FakeSoundDevice()
            args = record_args(root / "capture.wav")
            with patch.object(utl01, "_load_sounddevice", return_value=sd), \
                    patch.object(utl01.platform, "system", return_value="Windows"):
                exit_code = utl01.record(args)
            receipt = json.loads((root / "capture.json").read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 0)
            self.assertEqual(receipt["verdict"], "PASS")
            self.assertEqual(receipt["schema"], "utl01-windows-receipt-2")
            self.assertEqual(receipt["firmware_provenance"], {
                "profile": "utl01-test-profile",
                "application_sha256": "a" * 64,
            })
            host_provenance = receipt["host_source_provenance"]
            self.assertEqual(
                set(host_provenance),
                {"utl01.py", "windows_identity.py", "requirements-windows.txt"},
            )
            for item in host_provenance.values():
                self.assertEqual(len(item["sha256"]), 64)
                self.assertGreater(item["bytes"], 0)
            self.assertEqual(
                host_provenance["utl01.py"]["sha256"],
                hashlib.sha256(Path(utl01.__file__).read_bytes()).hexdigest(),
            )
            self.assertEqual(receipt["counts"]["captured_frames"], 480)
            self.assertEqual(receipt["counts"]["capture_frames_written"], 480)
            self.assertEqual(receipt["capture_sequence_oracle"]["indexed_sequence_frames"], 480)
            self.assertIsNone(receipt["counts"]["output_underflow_blocks"])
            self.assertIn("not applicable", receipt["counts"]["output_underflow_observability"])
            self.assertGreater(receipt["transport"]["audio_stream_interval_seconds_monotonic"], 0)
            self.assertIn("not a device clock measurement",
                          receipt["transport"]["host_observed_capture_rate_meaning"])
            self.assertTrue((root / "capture.wav").is_file())
            self.assertIsNone(sd.last_stream_kwargs)

    def test_fake_wasapi_duplex_order_and_sink_ack_remain_inconclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sd = FakeSoundDevice()
            args = record_args(root / "capture.wav")
            args.output_device = 2
            with patch.object(utl01, "_load_sounddevice", return_value=sd), \
                    patch.object(utl01.platform, "system", return_value="Windows"):
                exit_code = utl01.record(args)
            receipt = json.loads((root / "capture.json").read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 3)
            self.assertEqual(receipt["verdict"], "INCONCLUSIVE")
            self.assertEqual(sd.last_stream_kwargs["device"], (1, 2))
            self.assertEqual(receipt["counts"]["source_frames_written"], 480)
            self.assertEqual(receipt["counts"]["output_underflow_blocks"], 0)
            self.assertIn("underflowed status counted", receipt["counts"]["output_underflow_observability"])
            self.assertTrue((root / "capture.tx.wav").is_file())

    def test_callback_duplex_services_input_and_output_together_with_exact_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sd = FakeSoundDevice()
            args = record_args(root / "capture.wav")
            args.output_device = 2
            args.service_model = "callback"
            with patch.object(utl01, "_load_sounddevice", return_value=sd), \
                    patch.object(utl01.platform, "system", return_value="Windows"):
                exit_code = utl01.record(args)
            receipt = json.loads((root / "capture.json").read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 3)  # HID is optional but required for a duplex PASS.
            self.assertEqual(receipt["verdict"], "INCONCLUSIVE")
            self.assertEqual(receipt["transport"]["service_model"], "callback-serviced duplex")
            self.assertEqual(receipt["transport"]["callback_service"]["invocations"], 10)
            self.assertEqual(receipt["transport"]["callback_service"]["frames_min"], 48)
            self.assertEqual(receipt["transport"]["callback_service"]["frames_max"], 48)
            self.assertEqual(receipt["transport"]["callback_service"]["deadline_misses"], 0)
            self.assertIn("PortAudio callback input-overflow status", receipt["transport"]["host_continuity_source"])
            self.assertEqual(receipt["capture_sequence_oracle"]["verdict"], "PASS")
            self.assertEqual(receipt["counts"]["captured_frames"], 480)
            self.assertEqual(receipt["counts"]["source_frames_written"], 480)
            self.assertEqual(receipt["counts"]["input_overflow_blocks"], 0)
            self.assertEqual(receipt["counts"]["output_underflow_blocks"], 0)
            self.assertTrue(callable(sd.last_stream_kwargs["callback"]))
            self.assertEqual(sd.last_stream_kwargs["device"], (1, 2))
            self.assertTrue((root / "capture.wav").is_file())
            self.assertTrue((root / "capture.tx.wav").is_file())

    def test_callback_duplex_portaudio_input_overflow_and_output_underflow_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sd = FakeSoundDevice()
            sd.input_overflow = True
            sd.output_underflow = True
            args = record_args(root / "capture.wav")
            args.output_device = 2
            args.service_model = "callback"
            with patch.object(utl01, "_load_sounddevice", return_value=sd), \
                    patch.object(utl01.platform, "system", return_value="Windows"):
                exit_code = utl01.record(args)
            receipt = json.loads((root / "capture.json").read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 2)
            self.assertEqual(receipt["verdict"], "FAIL")
            self.assertEqual(receipt["counts"]["input_overflow_blocks"], 10)
            self.assertEqual(receipt["counts"]["output_underflow_blocks"], 10)
            self.assertIn("input_overflow status counted", receipt["counts"]["input_overflow_observability"])
            self.assertIn("output_underflow status counted", receipt["counts"]["output_underflow_observability"])

    def test_callback_deadline_miss_fails_strict_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sd = FakeSoundDevice()
            args = record_args(root / "capture.wav")
            args.output_device = 2
            args.service_model = "callback"
            original_pcm_block = utl01.pcm_block

            def slow_pcm_block(first_sequence, frames):
                time.sleep(0.003)  # > the 1 ms block budget in record_args
                return original_pcm_block(first_sequence, frames)

            with patch.object(utl01, "_load_sounddevice", return_value=sd), \
                    patch.object(utl01, "pcm_block", side_effect=slow_pcm_block), \
                    patch.object(utl01.platform, "system", return_value="Windows"):
                exit_code = utl01.record(args)
            receipt = json.loads((root / "capture.json").read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 2)
            self.assertEqual(receipt["transport"]["callback_service"]["deadline_misses"], 10)
            self.assertEqual(receipt["verdict"], "FAIL")
            self.assertIn("callback deadline miss", receipt["reason"])

    def test_duplex_output_underflow_fails_strict_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sd = FakeSoundDevice()
            sd.output_underflow = True
            args = record_args(root / "capture.wav")
            args.output_device = 2
            with patch.object(utl01, "_load_sounddevice", return_value=sd), \
                    patch.object(utl01.platform, "system", return_value="Windows"):
                exit_code = utl01.record(args)
            receipt = json.loads((root / "capture.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["capture_sequence_oracle"]["verdict"], "PASS")
            self.assertEqual(receipt["verdict"], "FAIL")
            self.assertEqual(receipt["counts"]["output_underflow_blocks"], 10)
            self.assertIn("output underflow", receipt["reason"])
            self.assertEqual(exit_code, 2)

    def test_diagnostic_serial_only_selects_hid_path_and_container_join_is_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sd = FakeSoundDevice()
            args = record_args(root / "capture.wav")
            args.output_device = 2
            args.diagnostic_serial = "UTL01-0123456789AB"
            candidate = {
                "serial": args.diagnostic_serial,
                "product": "UTL-01 diagnostics " + args.diagnostic_serial,
                "usage_page": 0xFF00,
                "usage": 1,
                "path": b"\\\\?\\hid#selected-interface",
            }
            with patch.object(utl01, "_load_sounddevice", return_value=sd), \
                    patch.object(utl01.platform, "system", return_value="Windows"), \
                    patch.object(utl01, "enumerate_diagnostic_devices", return_value=[candidate]), \
                    patch.object(
                        utl01.windows_identity,
                        "bind_selected_windows_devices",
                        side_effect=utl01.windows_identity.IdentityMismatch("container mismatch"),
                    ) as bind:
                exit_code = utl01.record(args)
            receipt = json.loads((root / "capture.json").read_text(encoding="utf-8"))
            bind.assert_called_once_with(1, 2, candidate["path"], sd)
            self.assertEqual(exit_code, 3)
            self.assertEqual(receipt["playback_callback_receipt"]["verdict"], "INCONCLUSIVE")
            self.assertFalse(receipt["diagnostic_hid"]["audio_endpoint_container_binding_verified"])
            self.assertEqual(receipt["diagnostic_hid"]["identity_binding"], None)


class HidStatusTests(unittest.TestCase):
    @staticmethod
    def wire_report(**overrides):
        payload = bytearray(63)
        payload[0] = 1
        payload[1] = 0x0F
        struct.pack_into("<H", payload, 2, 101)
        struct.pack_into("<I", payload, 4, 10)
        struct.pack_into("<I", payload, 8, 10)
        struct.pack_into("<I", payload, 12, 1050)
        struct.pack_into("<I", payload, 16, 1040)
        struct.pack_into("<I", payload, 20, 480)
        struct.pack_into("<I", payload, 24, 0)
        struct.pack_into("<I", payload, 28, 0)
        struct.pack_into("<I", payload, 32, 479)
        for offset in (36, 40, 44, 48, 52, 56):
            struct.pack_into("<I", payload, offset, 0)
        struct.pack_into("<H", payload, 60, 0)
        payload[62] = 0
        for name, value in overrides.items():
            if name == "report_id":
                report_id = value
            elif name == "version":
                payload[0] = value
            elif name == "flags":
                payload[1] = value
            elif name == "report_sequence":
                struct.pack_into("<H", payload, 2, value)
            elif name in ("current_generation", "snapshot_generation", "uptime_ms",
                          "last_callback_uptime_ms", "indexed_frames", "wraps",
                          "first_sequence", "last_sequence", "startup_prefill_exceeded_frames",
                          "invalid_codeword_frames", "sequence_mismatch_frames", "missing_frames",
                          "duplicated_frames", "reordered_frames"):
                offset = {
                    "current_generation": 4, "snapshot_generation": 8, "uptime_ms": 12,
                    "last_callback_uptime_ms": 16, "indexed_frames": 20, "wraps": 24,
                    "first_sequence": 28, "last_sequence": 32,
                    "startup_prefill_exceeded_frames": 36, "invalid_codeword_frames": 40,
                    "sequence_mismatch_frames": 44, "missing_frames": 48,
                    "duplicated_frames": 52, "reordered_frames": 56,
                }[name]
                struct.pack_into("<I", payload, offset, value)
            elif name == "callback_budget_overruns":
                struct.pack_into("<H", payload, 60, value)
            elif name == "invalid_bytes":
                payload[62] = value
            else:
                raise AssertionError(f"unknown status override {name}")
        return bytes([overrides.get("report_id", 2)]) + bytes(payload)

    @staticmethod
    def status(**overrides):
        defaults = {
            "version": 1, "flags": 0x0F, "report_sequence": 101,
            "current_generation": 10, "snapshot_generation": 10,
            "uptime_ms": 1050, "last_callback_uptime_ms": 1040,
            "indexed_frames": 480, "wraps": 0, "first_sequence": 0,
            "last_sequence": 479, "startup_prefill_exceeded_frames": 0,
            "invalid_codeword_frames": 0, "sequence_mismatch_frames": 0,
            "missing_frames": 0, "duplicated_frames": 0, "reordered_frames": 0,
            "callback_budget_overruns": 0, "invalid_bytes": 0,
            "playback_active": True, "tracker_synchronized": True,
            "snapshot_matches_current_generation": True, "callback_seen": True,
            "counter_saturated": False, "host_received_monotonic_ns": 2500,
        }
        defaults.update(overrides)
        if "flags" not in overrides:
            defaults["flags"] = (
                (1 if defaults["playback_active"] else 0)
                | (2 if defaults["tracker_synchronized"] else 0)
                | (4 if defaults["snapshot_matches_current_generation"] else 0)
                | (8 if defaults["callback_seen"] else 0)
                | (16 if defaults["counter_saturated"] else 0)
            )
        else:
            flags = int(defaults["flags"])
            defaults["playback_active"] = bool(flags & 1)
            defaults["tracker_synchronized"] = bool(flags & 2)
            defaults["snapshot_matches_current_generation"] = bool(flags & 4)
            defaults["callback_seen"] = bool(flags & 8)
            defaults["counter_saturated"] = bool(flags & 16)
        return defaults

    @staticmethod
    def baseline(**overrides):
        value = HidStatusTests.status(
            flags=0, report_sequence=100, current_generation=9,
            snapshot_generation=8, uptime_ms=1000, last_callback_uptime_ms=900,
            indexed_frames=0, wraps=0, first_sequence=0, last_sequence=0,
            playback_active=False, tracker_synchronized=False,
            snapshot_matches_current_generation=False, callback_seen=False,
            host_received_monotonic_ns=1500,
        )
        value.update(overrides)
        return value

    @staticmethod
    def final(**overrides):
        values = {
            "report_sequence": 102, "current_generation": 11,
            "snapshot_generation": 10, "uptime_ms": 1100,
            "last_callback_uptime_ms": 1090, "playback_active": False,
            "snapshot_matches_current_generation": False,
            "tracker_synchronized": True, "callback_seen": True,
            "counter_saturated": False,
            "host_received_monotonic_ns": 3500,
        }
        values.update(overrides)
        return HidStatusTests.status(**values)

    def qualify(self, baseline=None, reports=None, **overrides):
        args = {
            "source_start_sequence": 0,
            "source_frames": 480,
            "minimum_frames": 480,
            "stream_start_ns": 2000,
            "stream_end_ns": 3000,
            "device_serial": "UTL01-0123456789AB",
            "audio_hid_container_binding_verified": True,
        }
        args.update(overrides)
        if baseline is None:
            baseline = self.baseline()
        if reports is None:
            reports = [self.status(), self.final()]
        return qualify_playback_callback_receipt(baseline, reports, **args)

    def test_hid_status_parser_checks_report_identity_and_little_endian_fields(self):
        status = parse_hid_playback_status(self.wire_report())
        self.assertEqual(status["report_sequence"], 101)
        self.assertEqual(status["current_generation"], 10)
        self.assertEqual(status["indexed_frames"], 480)
        self.assertEqual(status["first_sequence"], 0)
        self.assertEqual(status["last_sequence"], 479)
        self.assertTrue(status["snapshot_matches_current_generation"])

    def test_hid_status_parser_rejects_wrong_id_version_length_and_reserved_flags(self):
        bad_reports = (
            self.wire_report(report_id=1),
            self.wire_report(version=2),
            self.wire_report(flags=0x80),
            self.wire_report()[:-1],
        )
        for report in bad_reports:
            with self.subTest(length=len(report), report_id=report[0]):
                with self.assertRaises(ValueError):
                    parse_hid_playback_status(report)

    def test_hid_enumeration_requires_matching_serial_interface_and_vendor_usage(self):
        serial = "UTL01-0123456789AB"
        class FakeHid:
            @staticmethod
            def enumerate(_vid, _pid):
                return [
                    {"serial_number": serial, "product_string": "UTL-01 diagnostics " + serial,
                     "usage_page": 0xFF00, "usage": 1, "path": b"good"},
                    {"serial_number": serial, "product_string": "UTL-01 Indexed Sequence " + serial,
                     "usage_page": 0xFF00, "usage": 1, "path": b"wrong-product"},
                    {"serial_number": "OTHER", "product_string": "UTL-01 diagnostics OTHER",
                     "usage_page": 0xFF00, "usage": 1, "path": b"wrong-serial"},
                    {"serial_number": serial, "product_string": "UTL-01 diagnostics " + serial,
                     "usage_page": 1, "usage": 1, "path": b"wrong-page"},
                ]

        devices = enumerate_diagnostic_devices(FakeHid)
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]["serial"], serial)
        self.assertEqual(devices[0]["path"], b"good")

    def test_receipt_metadata_redacts_mac_derived_usb_serial(self):
        serial = "UTL01-0123456789AB"
        hid = _safe_hid_device_info({
            "serial": serial, "product": "UTL-01 diagnostics " + serial,
            "usage_page": 0xFF00, "usage": 1, "path": "private-path",
        })
        audio = _safe_audio_device_info({"name": "Speakers (UTL-01 Indexed Sequence " + serial})
        self.assertNotIn(serial, str(hid))
        self.assertNotIn(serial, str(audio))
        self.assertTrue(hid["device_selected"])
        self.assertEqual(hid["device_identity"], "redacted")

    def test_fresh_matching_generation_and_exact_source_range_pass(self):
        result = self.qualify()
        self.assertEqual(result["verdict"], "PASS", result)
        self.assertEqual(result["indexed_frames"], 480)
        self.assertTrue(result["device_selected"])
        self.assertTrue(result["audio_hid_container_binding_verified"])
        self.assertEqual(result["device_identity"], "redacted")
        self.assertNotIn("0123456789AB", str(result))

    def test_parsed_wire_reports_drive_callback_receipt_verdict(self):
        baseline = parse_hid_playback_status(self.wire_report(
            flags=0, report_sequence=100, current_generation=9, snapshot_generation=8,
            uptime_ms=1000, last_callback_uptime_ms=900, indexed_frames=0,
            first_sequence=0, last_sequence=0,
        ))
        baseline["host_received_monotonic_ns"] = 1500
        active = parse_hid_playback_status(self.wire_report())
        active["host_received_monotonic_ns"] = 2500
        final = parse_hid_playback_status(self.wire_report(
            flags=0x0A, report_sequence=102, current_generation=11,
            snapshot_generation=10, uptime_ms=1100, last_callback_uptime_ms=1090,
        ))
        final["host_received_monotonic_ns"] = 3500
        result = self.qualify(baseline=baseline, reports=[active, final])
        self.assertEqual(result["verdict"], "PASS", result)
        self.assertEqual(result["indexed_frames"], 480)
        self.assertEqual(result["generation_trace"]["active_generations"], [10])
        self.assertEqual(result["generation_trace"]["baseline"]["current_generation"], 9)
        self.assertEqual(result["generation_trace"]["final"]["current_generation"], 11)

    def test_inactive_generation_notifications_may_advance_before_stable_active_generation(self):
        baseline = self.baseline(current_generation=20)
        active = self.status(current_generation=22, snapshot_generation=22)
        final = self.final(current_generation=23, snapshot_generation=22)
        result = self.qualify(baseline=baseline, reports=[active, final])
        self.assertEqual(result["verdict"], "PASS", result)
        self.assertEqual(result["generation"], 22)
        self.assertEqual(result["generation_delta_from_baseline"], 2)
        self.assertEqual(result["generation_trace"]["active_generations"], [22])
        self.assertEqual(result["generation_trace"]["generation_delta_after_stop"], 1)
        self.assertNotIn("0123456789AB", str(result["generation_trace"]))

    def test_callback_generation_must_advance_from_baseline(self):
        baseline = self.baseline(current_generation=10)
        active = self.status(current_generation=10, snapshot_generation=10)
        final = self.final(current_generation=11, snapshot_generation=10)
        result = self.qualify(baseline=baseline, reports=[active, final])
        self.assertEqual(result["verdict"], "INCONCLUSIVE")
        self.assertEqual(result["reason"], "active playback generation did not advance from the fresh baseline")

    def test_stale_report_sequence_is_inconclusive(self):
        final = self.final(report_sequence=100)
        result = self.qualify(reports=[self.status(), final])
        self.assertEqual(result["verdict"], "INCONCLUSIVE")

    def test_generation_change_during_active_window_fails(self):
        second = self.status(current_generation=12, snapshot_generation=12)
        result = self.qualify(reports=[self.status(), second, self.final()])
        self.assertEqual(result["verdict"], "FAIL")

    def test_stale_callback_during_active_stream_fails(self):
        stale = self.status(uptime_ms=1500, last_callback_uptime_ms=1000)
        result = self.qualify(reports=[stale, self.final()])
        self.assertEqual(result["verdict"], "FAIL")

    def test_malformed_hid_reports_cannot_qualify_a_callback_receipt(self):
        result = self.qualify(malformed_reports=1)
        self.assertEqual(result["verdict"], "INCONCLUSIVE")

    def test_unavailable_hid_control_cannot_qualify_duplex(self):
        result = self.qualify(reader_error="PermissionError: HID access denied")
        self.assertEqual(result["verdict"], "INCONCLUSIVE")

    def test_firmware_sequence_errors_and_source_mismatch_fail(self):
        with_error = self.final(sequence_mismatch_frames=1)
        result = self.qualify(reports=[self.status(), with_error])
        self.assertEqual(result["verdict"], "FAIL")
        wrong_end = self.final(last_sequence=478, indexed_frames=479)
        result = self.qualify(reports=[self.status(), wrong_end])
        self.assertEqual(result["verdict"], "FAIL")

    def test_missing_container_binding_or_missing_boundary_is_inconclusive(self):
        result = self.qualify(audio_hid_container_binding_verified=False)
        self.assertEqual(result["verdict"], "INCONCLUSIVE")
        self.assertFalse(result["audio_hid_container_binding_verified"])
        result = self.qualify(reports=[self.status()])
        self.assertEqual(result["verdict"], "INCONCLUSIVE")

    def test_saturated_status_is_inconclusive_and_insufficient_frames_fail(self):
        saturated = self.final(counter_saturated=True)
        result = self.qualify(reports=[self.status(), saturated])
        self.assertEqual(result["verdict"], "INCONCLUSIVE")
        short = self.final(indexed_frames=100, last_sequence=99)
        result = self.qualify(reports=[self.status(), short])
        self.assertEqual(result["verdict"], "FAIL")

    def test_baseline_must_precede_stream_and_be_inactive(self):
        late = self.baseline(host_received_monotonic_ns=2500)
        self.assertEqual(self.qualify(baseline=late)["verdict"], "INCONCLUSIVE")
        active = self.baseline(playback_active=True)
        self.assertEqual(self.qualify(baseline=active)["verdict"], "INCONCLUSIVE")


def record_args(output: Path):
    return utl01.argparse.Namespace(
        input_device=1,
        output_device=None,
        firmware_profile="utl01-test-profile",
        firmware_sha256="a" * 64,
        output=str(output),
        receipt=None,
        source_output=None,
        keep_source=True,
        duration=0.01,
        mode="exclusive",
        service_model="blocking",
        block_frames=48,
        minimum_frames=480,
        start_sequence=0,
        expected_capture_first_sequence=0,
        latency="low",
        progress=False,
        diagnostic_serial=None,
    )


class FakeStream:
    def __init__(self, kwargs, write_underflow=False, sounddevice=None):
        self.kwargs = kwargs
        self.latency = (0.01, 0.01) if isinstance(kwargs.get("device"), tuple) else 0.01
        self.next_sequence = 0
        self.write_underflow = write_underflow
        self.sounddevice = sounddevice
        self.active = False

    def __enter__(self):
        return self

    def __exit__(self, _type, _value, _traceback):
        return False

    def write(self, _data):
        return self.write_underflow

    def read(self, frames):
        pcm = pcm_for(range(self.next_sequence, self.next_sequence + frames))
        self.next_sequence += frames
        return pcm, False

    def start(self):
        callback = self.kwargs.get("callback")
        if callback is None:
            self.active = True
            return
        self.active = True
        frames = self.kwargs["blocksize"]
        while self.active:
            indata = pcm_for(range(self.next_sequence, self.next_sequence + frames))
            self.next_sequence += frames
            outdata = bytearray(frames * utl01.FRAME_BYTES)
            status = type("CallbackStatus", (), {
                "input_overflow": bool(self.sounddevice.input_overflow),
                "output_underflow": bool(self.sounddevice.output_underflow),
            })()
            try:
                callback(indata, outdata, frames, None, status)
            except self.sounddevice.CallbackStop:
                self.active = False
                break
            except self.sounddevice.CallbackAbort:
                self.active = False
                break

    def stop(self):
        self.active = False

    def abort(self):
        self.active = False

    def close(self):
        self.active = False


class FakeSoundDevice:
    class CallbackStop(Exception):
        pass

    class CallbackAbort(Exception):
        pass

    class WasapiSettings:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def __init__(self):
        self.last_stream_kwargs = None
        self.output_underflow = False
        self.input_overflow = False

    def query_hostapis(self, index=None):
        result = [{"name": "Windows WASAPI"}]
        return result if index is None else result[index]

    def query_devices(self, index=None):
        if index is None:
            return []
        return {
            "name": f"USB Audio device {index}",
            "hostapi": 0,
            "max_input_channels": 2,
            "max_output_channels": 2,
            "default_samplerate": 48000,
        }

    def check_input_settings(self, **_kwargs):
        return None

    def check_output_settings(self, **_kwargs):
        return None

    def RawInputStream(self, **kwargs):
        return FakeStream(kwargs, sounddevice=self)

    def RawStream(self, **kwargs):
        self.last_stream_kwargs = kwargs
        return FakeStream(kwargs, write_underflow=self.output_underflow, sounddevice=self)


if __name__ == "__main__":
    unittest.main()
