"""Offline tests for the TOP-01 pre-build transport budget gate."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS_DIR))

from check_transport_budget import calculate_budget


def config(slot_bytes: int, sequence: bool = False) -> dict[str, int | bool]:
    result: dict[str, int | bool] = {
        "CONFIG_UAC_SAMPLE_RATE": 48000,
        "CONFIG_UAC_SPEAKER_CHANNEL_NUM": 2,
        "CONFIG_UAC_MIC_CHANNEL_NUM": 2,
        "CONFIG_UAC_BYTES_PER_SAMPLE": slot_bytes,
        "CONFIG_UAC_BIT_RESOLUTION": 24,
        "CONFIG_UAC_SPK_INTERVAL_MS": 10,
        "CONFIG_UAC_MIC_INTERVAL_MS": 10,
        "CONFIG_TOP01_CAPTURE_SEQUENCE": sequence,
    }
    return result


class TransportBudgetTests(unittest.TestCase):
    def test_packed24_budgets_endpoint_and_fifo_worst_cases(self) -> None:
        report = calculate_budget("packed24", config(3))
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(
            report["endpoint_packet_bytes"],
            {"playback_out": 294, "capture_in": 294, "explicit_feedback": 4, "aggregate_iso_payload": 592},
        )
        self.assertEqual(
            report["known_audio_fifo_bytes"]["aggregate"], 15846
        )

    def test_padded24_budgets_endpoint_and_fifo_worst_cases(self) -> None:
        report = calculate_budget("padded24", config(4))
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(
            report["endpoint_packet_bytes"],
            {"playback_out": 392, "capture_in": 392, "explicit_feedback": 4, "aggregate_iso_payload": 788},
        )
        self.assertEqual(
            report["known_audio_fifo_bytes"]["aggregate"], 21128
        )

    def test_sequence_setting_must_match_profile(self) -> None:
        with self.assertRaisesRegex(ValueError, "does not match"):
            calculate_budget("packed24-sequence", config(3, sequence=False))

    def test_padded_sequence_profile_is_budgeted(self) -> None:
        report = calculate_budget("padded24-sequence", config(4, sequence=True))
        self.assertEqual(report["verdict"], "PASS")
        self.assertTrue(report["checks"]["aggregate_iso_payload_within_project_limit"])

    def test_impossible_endpoint_packet_is_rejected(self) -> None:
        oversized = config(4)
        oversized["CONFIG_UAC_SAMPLE_RATE"] = 96000
        oversized["CONFIG_UAC_SPEAKER_CHANNEL_NUM"] = 8
        oversized["CONFIG_UAC_MIC_CHANNEL_NUM"] = 8
        report = calculate_budget("padded24", oversized)
        self.assertEqual(report["checks"]["out_endpoint_within_fs_limit"], False)
        self.assertEqual(report["verdict"], "FAIL")

    def test_project_aggregate_packet_guard_rejects_otherwise_valid_endpoints(self) -> None:
        wide = config(4)
        wide["CONFIG_UAC_SPEAKER_CHANNEL_NUM"] = 4
        wide["CONFIG_UAC_MIC_CHANNEL_NUM"] = 4
        report = calculate_budget("padded24", wide)
        self.assertTrue(report["checks"]["out_endpoint_within_fs_limit"])
        self.assertFalse(report["checks"]["aggregate_iso_payload_within_project_limit"])
        self.assertEqual(report["verdict"], "FAIL")

    def test_audio_storage_guard_rejects_long_software_intervals(self) -> None:
        large = config(4)
        large["CONFIG_UAC_SPK_INTERVAL_MS"] = 100
        large["CONFIG_UAC_MIC_INTERVAL_MS"] = 100
        report = calculate_budget("padded24", large)
        self.assertFalse(report["checks"]["known_audio_storage_within_project_limit"])
        self.assertEqual(report["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
