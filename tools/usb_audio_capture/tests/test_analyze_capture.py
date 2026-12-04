from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analyze_capture


ANALYZER = Path(analyze_capture.__file__)


def chunk(chunk_id: bytes, payload: bytes) -> bytes:
    return chunk_id + struct.pack("<I", len(payload)) + payload + (b"\0" if len(payload) & 1 else b"")


def make_wave(
    frames: int = 4,
    *,
    rate: int = 48_000,
    payload: bytes | None = None,
    block_align: int = 4,
    byte_rate: int | None = None,
    wave_format_tag: int = 1,
    fmt_payload: bytes | None = None,
) -> bytes:
    if payload is None:
        payload = b"\x01\x00\xff\xff" * frames
    if byte_rate is None:
        byte_rate = rate * block_align
    if fmt_payload is None:
        fmt_payload = struct.pack("<HHIIHH", wave_format_tag, 2, rate, byte_rate, block_align, 16)
    body = b"WAVE" + chunk(b"fmt ", fmt_payload) + chunk(b"data", payload)
    return b"RIFF" + struct.pack("<I", len(body)) + body


class AnalyzeCaptureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write(self, name: str, raw: bytes) -> Path:
        path = self.root / name
        path.write_bytes(raw)
        return path

    def run_analyzer(self, raw: bytes, *arguments: str) -> tuple[subprocess.CompletedProcess[str], dict]:
        wav = self.write("input.wav", raw)
        output = self.root / "analysis.json"
        process = subprocess.run(
            [sys.executable, str(ANALYZER), str(wav), "--output", str(output), *arguments],
            text=True,
            capture_output=True,
            check=False,
        )
        document = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
        return process, document

    def test_valid_pcm16_stereo_is_parsed(self) -> None:
        fmt, frames = analyze_capture.read_riff(self.write("valid.wav", make_wave()))
        self.assertEqual((fmt["channels"], fmt["sampleRate"], fmt["bitsPerSample"], fmt["frameCount"]), (2, 48_000, 16, 4))
        self.assertEqual(frames.shape, (4, 2))
        process, report = self.run_analyzer(make_wave())
        self.assertEqual(process.returncode, 0)
        self.assertEqual(report["outcome"], "INCONCLUSIVE")

    def test_truncated_riff_and_chunk_boundaries_are_rejected(self) -> None:
        valid = make_wave()
        declared_long = bytearray(valid)
        struct.pack_into("<I", declared_long, 4, len(valid) + 4 - 8)
        bad_chunk = bytearray(valid)
        data_header = valid.index(b"data")
        struct.pack_into("<I", bad_chunk, data_header + 4, 8_000)
        trailing_header = bytearray(valid + b"x")
        struct.pack_into("<I", trailing_header, 4, len(trailing_header) - 8)
        for raw in (bytes(declared_long), bytes(bad_chunk), bytes(trailing_header)):
            with self.subTest(raw=raw[-16:]):
                with self.assertRaises(ValueError):
                    analyze_capture.read_riff(self.write("malformed.wav", raw))

    def test_odd_chunk_without_padding_is_rejected(self) -> None:
        fmt = chunk(b"fmt ", struct.pack("<HHIIHH", 1, 2, 48_000, 192_000, 4, 16))
        data = chunk(b"data", b"\x01\x00\xff\xff")
        odd_chunk_without_pad = b"JUNK" + struct.pack("<I", 1) + b"x"
        body = b"WAVE" + fmt + data + odd_chunk_without_pad
        path = self.write("odd-no-pad.wav", b"RIFF" + struct.pack("<I", len(body)) + body)
        with self.assertRaisesRegex(ValueError, "pad byte"):
            analyze_capture.read_riff(path)

    def test_empty_and_inconsistent_pcm_data_are_rejected(self) -> None:
        cases = (
            make_wave(payload=b""),
            make_wave(block_align=8),
            make_wave(byte_rate=192_001),
        )
        for raw in cases:
            with self.subTest(raw=raw[:48]):
                with self.assertRaises(ValueError):
                    analyze_capture.read_riff(self.write("invalid-format.wav", raw))

    def test_extensible_format_rejects_truncated_extension(self) -> None:
        fmt = bytearray(40)
        struct.pack_into("<HHIIHHH", fmt, 0, 0xFFFE, 2, 48_000, 192_000, 4, 16, 30)
        struct.pack_into("<HI", fmt, 18, 16, 3)
        fmt[24:40] = bytes.fromhex("0100000000001000800000aa00389b71")
        with self.assertRaisesRegex(ValueError, "extension size"):
            analyze_capture.read_riff(self.write("bad-extensible.wav", make_wave(fmt_payload=bytes(fmt))))

    def test_malformed_capture_returns_structured_fail_and_nonzero_exit(self) -> None:
        raw = make_wave()
        raw = raw[:4] + struct.pack("<I", len(raw) + 4 - 8) + raw[8:]
        for malformed in (raw, make_wave(payload=b"")):
            with self.subTest(size=len(malformed)):
                process, report = self.run_analyzer(malformed)
                self.assertEqual(process.returncode, 2)
                self.assertEqual(report["outcome"], "FAIL")
                self.assertFalse(report["qualification"]["fileIntegrity"])

    def test_expected_duration_controls_exit_status_with_ten_ms_tolerance(self) -> None:
        for offset, expected_exit, expected_qualification in (
            (-481, 1, False),
            (-480, 0, True),
            (480, 0, True),
            (481, 1, False),
        ):
            with self.subTest(frame_offset=offset):
                raw = make_wave(frames=48_000 + offset)
                process, report = self.run_analyzer(raw, "--expected-seconds", "1")
                self.assertEqual(process.returncode, expected_exit)
                self.assertEqual(report["qualification"]["expectedDurationWithinTolerance"], expected_qualification)
                self.assertEqual(report["outcome"], "INCONCLUSIVE" if expected_qualification else "FAIL")

    def test_one_frame_cannot_qualify_as_ten_seconds(self) -> None:
        process, report = self.run_analyzer(make_wave(frames=1), "--expected-seconds", "10")
        self.assertEqual(process.returncode, 1)
        self.assertEqual(report["outcome"], "FAIL")
        self.assertFalse(report["qualification"]["expectedDurationWithinTolerance"])

    def test_unrepresentably_long_expected_duration_is_rejected_cleanly(self) -> None:
        process, _ = self.run_analyzer(make_wave(), "--expected-seconds", "1e308")
        self.assertEqual(process.returncode, 2)
        self.assertIn("frame-count range", process.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
