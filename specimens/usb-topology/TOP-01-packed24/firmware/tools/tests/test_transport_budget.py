"""Offline tests for the TOP-01 pre-build transport budget gate."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS_DIR))

from check_transport_budget import calculate_budget, calculate_endpoint_payload, endpoint_payload_checks


def config(slot_bytes: int, sequence: bool = False) -> dict[str, int | bool]:
    result: dict[str, int | bool] = {
        "CONFIG_UAC_SAMPLE_RATE": 48000,
        "CONFIG_UAC_SPEAKER_CHANNEL_NUM": 2,
        "CONFIG_UAC_MIC_CHANNEL_NUM": 2,
        "CONFIG_UAC_BYTES_PER_SAMPLE": slot_bytes,
        "CONFIG_UAC_BIT_RESOLUTION": 24,
        "CONFIG_UAC_SPK_INTERVAL_MS": 10,
        "CONFIG_UAC_MIC_INTERVAL_MS": 10,
        "CONFIG_UAC_SPK_NEW_PLAY_INTERVAL": 100,
        "CONFIG_FREERTOS_HZ": 100,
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
            report["known_audio_storage_bytes"]["aggregate"], 27876
        )
        self.assertEqual(report["known_audio_storage_bytes"]["uac_component_playback_staging"], 1440)
        self.assertEqual(report["known_audio_storage_bytes"]["uac_component_capture_staging_total"], 5760)
        self.assertEqual(report["known_audio_storage_bytes"]["application_frame_ring_generation_tags"], 4096)
        self.assertEqual(report["known_audio_storage_bytes"]["tinyusb_dwc2_linear_packet_buffers"], 592)
        self.assertEqual(report["known_audio_storage_bytes"]["tinyusb_ep0_control_and_dwc2_setup"], 72)

    def test_padded24_budgets_endpoint_and_fifo_worst_cases(self) -> None:
        report = calculate_budget("padded24", config(4))
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(
            report["endpoint_packet_bytes"],
            {"playback_out": 392, "capture_in": 392, "explicit_feedback": 4, "aggregate_iso_payload": 788},
        )
        self.assertEqual(
            report["known_audio_storage_bytes"]["aggregate"], 35748
        )
        self.assertEqual(report["known_audio_storage_bytes"]["uac_component_playback_staging"], 1920)
        self.assertEqual(report["known_audio_storage_bytes"]["uac_component_capture_staging_total"], 7680)
        self.assertEqual(report["known_audio_storage_bytes"]["tinyusb_dwc2_linear_packet_buffers"], 784)

    def test_sequence_setting_must_match_profile(self) -> None:
        with self.assertRaisesRegex(ValueError, "does not match"):
            calculate_budget("packed24-sequence", config(3, sequence=False))

    def test_padded_sequence_profile_is_budgeted(self) -> None:
        report = calculate_budget("padded24-sequence", config(4, sequence=True))
        self.assertEqual(report["verdict"], "PASS")
        self.assertTrue(report["checks"]["aggregate_iso_payload_within_project_limit"])

    def test_impossible_endpoint_packet_is_rejected(self) -> None:
        payload = calculate_endpoint_payload(48000, 8, 8, 4)
        checks = endpoint_payload_checks(payload)
        self.assertFalse(checks["out_endpoint_within_fs_limit"])
        self.assertFalse(checks["in_endpoint_within_fs_limit"])

    def test_project_aggregate_packet_guard_rejects_otherwise_valid_endpoints(self) -> None:
        payload = calculate_endpoint_payload(48000, 4, 4, 4)
        checks = endpoint_payload_checks(payload)
        self.assertTrue(checks["out_endpoint_within_fs_limit"])
        self.assertTrue(checks["in_endpoint_within_fs_limit"])
        self.assertFalse(checks["aggregate_iso_payload_within_project_limit"])

    def test_audio_storage_guard_rejects_long_software_intervals(self) -> None:
        large = config(4)
        large["CONFIG_UAC_SPK_INTERVAL_MS"] = 100
        large["CONFIG_UAC_MIC_INTERVAL_MS"] = 100
        report = calculate_budget("padded24", large)
        self.assertFalse(report["checks"]["known_audio_storage_within_project_limit"])
        self.assertEqual(report["verdict"], "FAIL")

    def test_mic_interval_below_one_rtos_tick_is_rejected(self) -> None:
        too_short = config(3)
        too_short["CONFIG_UAC_MIC_INTERVAL_MS"] = 9
        report = calculate_budget("packed24", too_short)
        self.assertFalse(report["checks"]["capture_interval_has_nonzero_freertos_delay"])
        self.assertEqual(report["capture_worker_timing"]["mic_interval_ticks"], 0)
        self.assertEqual(report["verdict"], "FAIL")

    def test_mic_interval_that_truncates_to_a_different_cadence_is_rejected(self) -> None:
        misaligned = config(3)
        misaligned["CONFIG_UAC_MIC_INTERVAL_MS"] = 11
        report = calculate_budget("packed24", misaligned)
        self.assertEqual(report["capture_worker_timing"]["mic_interval_ticks"], 1)
        self.assertFalse(report["checks"]["capture_interval_matches_freertos_tick_cadence"])
        self.assertEqual(report["verdict"], "FAIL")

    def test_capture_interval_matching_freertos_ticks_passes(self) -> None:
        exact = config(3)
        exact["CONFIG_UAC_MIC_INTERVAL_MS"] = 20
        report = calculate_budget("packed24", exact)
        self.assertTrue(report["capture_worker_timing"]["mic_interval_matches_tick_cadence"])
        self.assertEqual(report["capture_worker_timing"]["mic_interval_ticks"], 2)
        self.assertEqual(report["verdict"], "PASS")

    def test_only_the_48khz_profile_is_admitted(self) -> None:
        unsupported = config(3)
        unsupported["CONFIG_UAC_SAMPLE_RATE"] = 44100
        with self.assertRaisesRegex(ValueError, "only its qualified 48 kHz profile"):
            calculate_budget("packed24", unsupported)

    def test_staging_budget_matches_odd_and_minimum_playback_intervals(self) -> None:
        odd = config(3)
        odd["CONFIG_UAC_SPK_INTERVAL_MS"] = 3
        report = calculate_budget("packed24", odd)
        self.assertEqual(report["known_audio_storage_bytes"]["uac_component_playback_staging"], 432)

        minimum = config(3)
        minimum["CONFIG_UAC_SPK_INTERVAL_MS"] = 1
        report = calculate_budget("packed24", minimum)
        self.assertEqual(report["known_audio_storage_bytes"]["uac_component_playback_staging"], 288)

    def test_non_stereo_channels_are_not_admitted(self) -> None:
        mono = config(3)
        mono["CONFIG_UAC_MIC_CHANNEL_NUM"] = 1
        with self.assertRaisesRegex(ValueError, "stereo playback and capture only"):
            calculate_budget("packed24", mono)


if __name__ == "__main__":
    unittest.main()
