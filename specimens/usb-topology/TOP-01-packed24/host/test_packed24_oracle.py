"""Offline tests for the TOP-01 packed PCM24 host oracle."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from packed24_oracle import (
    FRAME_BYTES,
    ZERO_FRAME,
    encode_frame,
    generate_sequence,
    verify_identity,
    verify_sequence,
)


def frames(data: bytes, frame_bytes: int = FRAME_BYTES) -> list[bytes]:
    return [data[offset : offset + frame_bytes] for offset in range(0, len(data), frame_bytes)]


def join_frames(items: list[bytes]) -> bytes:
    return b"".join(items)


class Packed24SequenceTests(unittest.TestCase):
    def test_valid_sequence_with_leading_zero_prefill(self) -> None:
        start = 0x1234
        report = verify_sequence(
            ZERO_FRAME * 5 + generate_sequence(32, start),
            expected_start_index=start,
            expected_frames=32,
        )
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["prefill_frames_trimmed"], 5)
        self.assertEqual(report["missing_count"], 0)
        self.assertEqual(report["duplicate_count"], 0)
        self.assertEqual(report["reordered_count"], 0)
        self.assertEqual(report["corrupt_count"], 0)
        self.assertEqual(report["channel_mismatch_count"], 0)
        self.assertEqual(report["truncated_frames"], 0)
        self.assertEqual(report["truncated_bytes"], 0)

    def test_silence_is_rejected(self) -> None:
        report = verify_sequence(ZERO_FRAME * 8, expected_start_index=0, expected_frames=8)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertTrue(report["silence"])
        self.assertEqual(report["missing_count"], 8)
        self.assertIn("silence", report["failures"])

    def test_channel_swap_is_reported(self) -> None:
        original = frames(generate_sequence(64))
        swapped = [frame[3:6] + frame[0:3] for frame in original]
        report = verify_sequence(join_frames(swapped), expected_start_index=0, expected_frames=64)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["channel_orientation"], "swapped")
        self.assertEqual(report["channel_mismatch_count"], 64)

    def test_missing_tail_is_reported_as_truncated(self) -> None:
        capture = generate_sequence(10)[: 8 * FRAME_BYTES]
        report = verify_sequence(capture, expected_start_index=0, expected_frames=10)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["missing_count"], 2)
        self.assertEqual(report["truncated_frames"], 2)
        self.assertEqual(report["truncated_bytes"], 0)

    def test_partial_stereo_frame_is_reported(self) -> None:
        capture = generate_sequence(4) + b"\x17\x29\x38"
        report = verify_sequence(capture, expected_start_index=0, expected_frames=4)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["truncated_bytes"], 3)
        self.assertEqual(report["missing_count"], 0)

    def test_skipped_sample_is_reported(self) -> None:
        items = frames(generate_sequence(8))
        del items[3]
        report = verify_sequence(join_frames(items), expected_start_index=0, expected_frames=8)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["missing_count"], 1)
        self.assertEqual(report["duplicate_count"], 0)
        self.assertEqual(report["reordered_count"], 0)
        self.assertEqual(report["truncated_frames"], 0)

    def test_duplicate_sample_is_reported(self) -> None:
        items = frames(generate_sequence(8))
        items.insert(3, items[2])
        report = verify_sequence(join_frames(items), expected_start_index=0, expected_frames=8)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["duplicate_count"], 1)
        self.assertEqual(report["missing_count"], 0)
        self.assertEqual(report["reordered_count"], 0)

    def test_reordered_samples_are_reported(self) -> None:
        items = frames(generate_sequence(8))
        items[2], items[3] = items[3], items[2]
        report = verify_sequence(join_frames(items), expected_start_index=0, expected_frames=8)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["reordered_count"], 2)
        self.assertEqual(report["missing_count"], 0)
        self.assertEqual(report["duplicate_count"], 0)

    def test_nonzero_container_upper_byte_is_corrupt(self) -> None:
        items = frames(generate_sequence(8))
        broken = bytearray(items[3])
        broken[2] = 0x01
        items[3] = bytes(broken)
        report = verify_sequence(join_frames(items), expected_start_index=0, expected_frames=8)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["corrupt_count"], 1)
        self.assertEqual(report["missing_count"], 1)

    def test_wrong_expected_start_is_rejected(self) -> None:
        report = verify_sequence(
            generate_sequence(8, start_index=0),
            expected_start_index=1,
            expected_frames=8,
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertGreater(report["unexpected_count"], 0)
        self.assertGreater(report["missing_count"], 0)

    def test_wrapped_index_sequence(self) -> None:
        start = 0xFFFFFFFC
        report = verify_sequence(
            generate_sequence(8, start), expected_start_index=start, expected_frames=8
        )
        self.assertEqual(report["verdict"], "PASS")


class Packed24IdentityTests(unittest.TestCase):
    def test_identity_requires_exact_bytes(self) -> None:
        data = generate_sequence(5)
        report = verify_identity(data, data)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["mismatched_bytes"], 0)

    def test_identity_rejects_mismatch(self) -> None:
        source = bytearray(generate_sequence(5))
        capture = bytearray(source)
        capture[7] ^= 0x01
        report = verify_identity(bytes(source), bytes(capture))
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["mismatched_bytes"], 1)
        self.assertEqual(report["first_mismatch_offset"], 7)

    def test_identity_rejects_non_frame_aligned_lengths(self) -> None:
        report = verify_identity(generate_sequence(2), generate_sequence(2) + b"\x00")
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["capture_truncated_bytes"], 1)
        self.assertIn("capture_not_frame_aligned", report["failures"])


class Padded24Tests(unittest.TestCase):
    def test_padded_sequence_has_low_byte_padding_and_left_justified_samples(self) -> None:
        self.assertEqual(
            encode_frame(0, slot_bytes=4),
            b"\x00\x00\x00\x00\x00\xA5\xA5\x00",
        )
        report = verify_sequence(
            bytes(8 * 3) + generate_sequence(64, 0x1234, slot_bytes=4),
            expected_start_index=0x1234,
            expected_frames=64,
            slot_bytes=4,
        )
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["prefill_frames_trimmed"], 3)
        self.assertEqual(report["sample_slot_bytes"], 4)

    def test_padded_channel_swap_is_reported(self) -> None:
        original = frames(generate_sequence(32, slot_bytes=4), frame_bytes=8)
        swapped = [frame[4:8] + frame[0:4] for frame in original]
        report = verify_sequence(
            join_frames(swapped), expected_start_index=0, expected_frames=32, slot_bytes=4
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["channel_orientation"], "swapped")
        self.assertEqual(report["channel_mismatch_count"], 32)

    def test_padded_low_byte_padding_corruption_is_detected(self) -> None:
        items = frames(generate_sequence(8, slot_bytes=4), frame_bytes=8)
        corrupt = bytearray(items[4])
        corrupt[0] = 1
        items[4] = bytes(corrupt)
        report = verify_sequence(
            join_frames(items), expected_start_index=0, expected_frames=8, slot_bytes=4
        )
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["corrupt_count"], 1)
        self.assertEqual(report["missing_count"], 1)

    def test_padded_identity_requires_eight_byte_alignment(self) -> None:
        data = generate_sequence(12, 3, slot_bytes=4)
        self.assertEqual(verify_identity(data, data, slot_bytes=4)["verdict"], "PASS")
        report = verify_identity(data, data + b"\x00", slot_bytes=4)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(report["capture_truncated_bytes"], 1)

    def test_padded_cli_generate_and_verify(self) -> None:
        script = Path(__file__).with_name("packed24_oracle.py")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "padded-sequence.raw"
            generated = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "generate-sequence",
                    str(output),
                    "--frames",
                    "20",
                    "--start-index",
                    "0x2345",
                    "--slot-bytes",
                    "4",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(generated.returncode, 0, generated.stdout + generated.stderr)
            verified = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "verify-sequence",
                    str(output),
                    "--frames",
                    "20",
                    "--start-index",
                    "0x2345",
                    "--slot-bytes",
                    "4",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
            result = json.loads(verified.stdout)
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual(result["sample_slot_bytes"], 4)


class Packed24CliTests(unittest.TestCase):
    def test_cli_generate_and_verify_json(self) -> None:
        script = Path(__file__).with_name("packed24_oracle.py")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "sequence.raw"
            generated = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "generate-sequence",
                    str(output),
                    "--frames",
                    "12",
                    "--start-index",
                    "0x1234",
                    "--prefill-frames",
                    "2",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(generated.returncode, 0, generated.stdout + generated.stderr)
            self.assertEqual(json.loads(generated.stdout)["verdict"], "PASS")

            verified = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "verify-sequence",
                    str(output),
                    "--frames",
                    "12",
                    "--start-index",
                    "0x1234",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
            result = json.loads(verified.stdout)
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual(result["prefill_frames_trimmed"], 2)

    def test_encoder_channel_fields_and_modulo(self) -> None:
        self.assertEqual(encode_frame(0)[0:3], b"\x00\x00\x00")
        self.assertEqual(encode_frame(0)[3:6], b"\xA5\xA5\x00")
        self.assertEqual(encode_frame(0x100000000), encode_frame(0))


if __name__ == "__main__":
    unittest.main()
