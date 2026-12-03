"""Offline contract tests for extract_descriptors.py."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS_DIR))

import extract_descriptors as extractor  # noqa: E402


def _input_terminal(terminal_id: int, terminal_type: int, associated: int = 0,
                    channel_config: int = 0x00000003) -> bytes:
    return bytes((
        17, 0x24, 0x02, terminal_id,
        terminal_type & 0xFF, terminal_type >> 8,
        associated, 4, 2,
        channel_config & 0xFF,
        (channel_config >> 8) & 0xFF,
        (channel_config >> 16) & 0xFF,
        (channel_config >> 24) & 0xFF,
        0,
        0, 0,
        0,
    ))


def _output_terminal(terminal_id: int, terminal_type: int,
                     source_id: int, associated: int = 0) -> bytes:
    return bytes((
        12, 0x24, 0x03, terminal_id,
        terminal_type & 0xFF, terminal_type >> 8,
        associated, source_id, 4,
        0, 0,
        0,
    ))


def _as_general(terminal_link: int, channels: int = 2,
                channel_config: int = 0x00000003) -> bytes:
    return bytes((
        16, 0x24, 0x01, terminal_link, 0, 1,
        1, 0, 0, 0,
        channels,
        channel_config & 0xFF,
        (channel_config >> 8) & 0xFF,
        (channel_config >> 16) & 0xFF,
        (channel_config >> 24) & 0xFF,
        0,
    ))


def _interface(number: int, alternate: int, endpoint_count: int,
               subclass: int) -> bytes:
    return bytes((9, 0x04, number, alternate, endpoint_count,
                  0x01, subclass, 0x20, 0))


def _endpoint(address: int, attributes: int, packet_bytes: int) -> bytes:
    return bytes((7, 0x05, address, attributes,
                  packet_bytes & 0xFF, packet_bytes >> 8, 1))


def make_descriptor_pair(slot_bytes: int = 3, packet_bytes: int | None = None,
                         capture_channel_config: int = 0x00000003,
                         mic_terminal_channel_config: int = 0x00000003,
                         feedback_attributes: int = 0x11) -> tuple[bytes, bytes]:
    if packet_bytes is None:
        packet_bytes = 294 if slot_bytes == 3 else 392

    device = bytes((
        18, 0x01, 0x00, 0x02,
        0xEF, 0x02, 0x01, 64,
        0x3A, 0x30, 0xA1, 0x80,
        0x00, 0x01, 1, 2, 0, 1,
    ))

    ac_entities = b"".join((
        bytes((8, 0x24, 0x0A, 4, 1, 0x03, 0, 0)),
        _input_terminal(1, 0x0101),
        bytes((18, 0x24, 0x06, 2, 1)) + bytes(13),
        _output_terminal(3, 0x0301, 2),
        _input_terminal(0x11, 0x0201, 0x13, mic_terminal_channel_config),
        _output_terminal(0x13, 0x0101, 0x11),
    ))
    ac_header = bytes((9, 0x24, 0x01, 0x00, 0x02, 0x01,
                       (9 + len(ac_entities)) & 0xFF,
                       (9 + len(ac_entities)) >> 8, 0))

    descriptors = b"".join((
        bytes((8, 0x0B, 0, 3, 1, 0, 0x20, 0)),
        _interface(0, 0, 0, 1),
        ac_header,
        ac_entities,
        _interface(1, 0, 0, 2),
        _interface(1, 1, 2, 2),
        _as_general(1),
        bytes((6, 0x24, 0x02, 0x01, slot_bytes, 24)),
        _endpoint(0x01, 0x05, packet_bytes),
        bytes((8, 0x25, 0x01, 0x01, 0, 1, 0, 0)),
        _endpoint(0x81, feedback_attributes, 4),
        _interface(2, 0, 0, 2),
        _interface(2, 1, 1, 2),
        _as_general(0x13, channel_config=capture_channel_config),
        bytes((6, 0x24, 0x02, 0x01, slot_bytes, 24)),
        _endpoint(0x82, 0x05, packet_bytes),
        bytes((8, 0x25, 0x01, 0x01, 0, 0, 0, 0)),
    ))
    total_length = len(descriptors) + 9
    configuration = bytes((9, 0x02, total_length & 0xFF,
                           total_length >> 8, 3, 1, 0, 0x80, 50)) + descriptors
    return device, configuration


class ExtractDescriptorsTests(unittest.TestCase):
    def test_accepts_packed_and_sequence_profiles(self) -> None:
        device, configuration = make_descriptor_pair()
        for profile in ("packed24", "packed24-sequence"):
            with self.subTest(profile=profile):
                extracted_device, extracted_config, report = extractor.validate_descriptors(
                    device, configuration, profile
                )
                self.assertEqual(extracted_device, device)
                self.assertEqual(extracted_config, configuration)
                self.assertEqual(report["configuration"]["clock_source"]["packet_budget_implied_design_rate_hz"], 48000)
                self.assertIsNone(report["configuration"]["clock_source"]["nominal_rate_hz_in_descriptor"])
                self.assertEqual(report["configuration"]["audio_control"]["class_specific_total_length"], 93)
                self.assertEqual(report["configuration"]["streams"]["playback"]["subslot_bytes"], 3)
                self.assertEqual(report["configuration"]["endpoints"]["playback_explicit_feedback"]["max_packet_bytes"], 4)

    def test_accepts_padded24_profile(self) -> None:
        device, configuration = make_descriptor_pair(slot_bytes=4)
        _, _, report = extractor.validate_descriptors(device, configuration, "padded24")
        self.assertEqual(report["configuration"]["packet_budget"]["max_packet_bytes_per_direction"], 392)
        self.assertEqual(report["configuration"]["streams"]["capture"]["subslot_bytes"], 4)
        _, _, sequence_report = extractor.validate_descriptors(
            device, configuration, "padded24-sequence"
        )
        self.assertEqual(sequence_report["configuration"]["streams"]["capture"]["subslot_bytes"], 4)

    def test_rejects_wrong_vid_or_pid(self) -> None:
        device, configuration = make_descriptor_pair()
        wrong_vid = bytearray(device)
        wrong_vid[8:10] = (0x1234).to_bytes(2, "little")
        with self.assertRaisesRegex(extractor.DescriptorError, "VID"):
            extractor.validate_descriptors(bytes(wrong_vid), configuration, "packed24")

        wrong_pid = bytearray(device)
        wrong_pid[10:12] = (0x1234).to_bytes(2, "little")
        with self.assertRaisesRegex(extractor.DescriptorError, "PID"):
            extractor.validate_descriptors(bytes(wrong_pid), configuration, "packed24")

    def test_rejects_profile_format_and_budget_mismatch(self) -> None:
        device, packed = make_descriptor_pair()
        with self.assertRaisesRegex(extractor.DescriptorError, "subslot"):
            extractor.validate_descriptors(device, packed, "padded24")

        _, wrong_packet = make_descriptor_pair(packet_bytes=288)
        with self.assertRaisesRegex(extractor.DescriptorError, "max packet"):
            extractor.validate_descriptors(device, wrong_packet, "packed24")

    def test_requires_explicit_front_left_front_right_map(self) -> None:
        device, configuration = make_descriptor_pair(capture_channel_config=0)
        with self.assertRaisesRegex(extractor.DescriptorError, r"capture AS General.*FL\+FR"):
            extractor.validate_descriptors(device, configuration, "packed24")

        device, configuration = make_descriptor_pair(mic_terminal_channel_config=0)
        with self.assertRaisesRegex(extractor.DescriptorError, r"capture microphone.*FL\+FR"):
            extractor.validate_descriptors(device, configuration, "packed24")

    def test_requires_explicit_four_byte_feedback_endpoint(self) -> None:
        device, configuration = make_descriptor_pair(feedback_attributes=0x05)
        with self.assertRaisesRegex(extractor.DescriptorError, "explicit isochronous feedback"):
            extractor.validate_descriptors(device, configuration, "packed24")

    def test_rejects_truncated_descriptor(self) -> None:
        device, configuration = make_descriptor_pair()
        with self.assertRaisesRegex(extractor.DescriptorError, "wTotalLength is .* but ELF symbol has only"):
            extractor.validate_descriptors(device, configuration[:-1], "packed24")

    def test_rejects_ac_total_length_that_omits_or_miscounts_header(self) -> None:
        device, configuration = make_descriptor_pair()
        malformed = bytearray(configuration)
        ac_header_offset = 9 + 8 + 9
        malformed[ac_header_offset + 6:ac_header_offset + 8] = (92).to_bytes(2, "little")
        with self.assertRaisesRegex(extractor.DescriptorError, r"AC header wTotalLength is 92.*93 total"):
            extractor.validate_descriptors(device, bytes(malformed), "packed24")

    def test_writes_raw_blobs_and_hash_bound_json(self) -> None:
        device, configuration = make_descriptor_pair()
        _, _, details = extractor.validate_descriptors(device, configuration, "packed24")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            report_path = extractor.write_report(
                device, configuration, details, "packed24", "build/top01.elf", output
            )
            self.assertEqual((output / "device_descriptor.bin").read_bytes(), device)
            self.assertEqual((output / "configuration_descriptor.bin").read_bytes(), configuration)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["elf"], "top01.elf")
            self.assertEqual(report["artifacts"]["device"]["sha256"], hashlib.sha256(device).hexdigest())
            self.assertEqual(report["artifacts"]["configuration"]["sha256"], hashlib.sha256(configuration).hexdigest())


if __name__ == "__main__":
    unittest.main()
