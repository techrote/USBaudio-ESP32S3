import struct
import tempfile
import unittest
import wave
import json
import io
import contextlib
from pathlib import Path
from unittest.mock import patch

from host import utl01
from host.utl01 import (
    SequenceAnalyzer,
    analyze_wave,
    encode_frame,
    encode_pcm,
    _open_wasapi_stream,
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
            self.assertEqual(receipt["counts"]["captured_frames"], 480)
            self.assertEqual(receipt["counts"]["capture_frames_written"], 480)
            self.assertEqual(receipt["capture_sequence_oracle"]["indexed_sequence_frames"], 480)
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
            self.assertTrue((root / "capture.tx.wav").is_file())


def record_args(output: Path):
    return utl01.argparse.Namespace(
        input_device=1,
        output_device=None,
        output=str(output),
        receipt=None,
        source_output=None,
        keep_source=True,
        duration=0.01,
        mode="exclusive",
        block_frames=48,
        minimum_frames=480,
        start_sequence=0,
        latency="low",
        progress=False,
    )


class FakeStream:
    def __init__(self, kwargs):
        self.kwargs = kwargs
        self.latency = (0.01, 0.01) if isinstance(kwargs.get("device"), tuple) else 0.01
        self.next_sequence = 0

    def __enter__(self):
        return self

    def __exit__(self, _type, _value, _traceback):
        return False

    def write(self, _data):
        return False

    def read(self, frames):
        pcm = pcm_for(range(self.next_sequence, self.next_sequence + frames))
        self.next_sequence += frames
        return pcm, False


class FakeSoundDevice:
    class WasapiSettings:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def __init__(self):
        self.last_stream_kwargs = None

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
        return FakeStream(kwargs)

    def RawStream(self, **kwargs):
        self.last_stream_kwargs = kwargs
        return FakeStream(kwargs)


if __name__ == "__main__":
    unittest.main()
