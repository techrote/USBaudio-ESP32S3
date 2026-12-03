#!/usr/bin/env python3
"""Reject TOP-01 endpoint, storage, and worker-cadence budgets before compilation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


FS_ISO_PACKET_LIMIT_BYTES = 1023
# Project admission guard for the sum of both data endpoints and explicit
# feedback in any one full-speed USB frame. This is deliberately below the
# per-endpoint protocol limit and is a project budget, not a USB specification.
PROJECT_ISO_PAYLOAD_LIMIT_BYTES = 900
KNOWN_AUDIO_STORAGE_LIMIT_BYTES = 40 * 1024
RING_CAPACITY_FRAMES = 1024
RING_GENERATION_BYTES = 4
FEEDBACK_PACKET_BYTES = 4
TINYUSB_AUDIO_CONTROL_BUFFER_BYTES = 64
TINYUSB_EP0_CONTROL_BUFFER_BYTES = 64
TINYUSB_DWC2_SETUP_PACKET_BYTES = 8

PROFILES = {
    "packed24": {"slot_bytes": 3, "valid_bits": 24, "sequence": False},
    "packed24-sequence": {"slot_bytes": 3, "valid_bits": 24, "sequence": True},
    "padded24": {"slot_bytes": 4, "valid_bits": 24, "sequence": False},
    "padded24-sequence": {"slot_bytes": 4, "valid_bits": 24, "sequence": True},
}

REQUIRED_CONFIG = (
    "CONFIG_UAC_SAMPLE_RATE",
    "CONFIG_UAC_SPEAKER_CHANNEL_NUM",
    "CONFIG_UAC_MIC_CHANNEL_NUM",
    "CONFIG_UAC_BYTES_PER_SAMPLE",
    "CONFIG_UAC_BIT_RESOLUTION",
    "CONFIG_UAC_SPK_INTERVAL_MS",
    "CONFIG_UAC_MIC_INTERVAL_MS",
    "CONFIG_UAC_SPK_NEW_PLAY_INTERVAL",
    "CONFIG_FREERTOS_HZ",
)


def parse_sdkconfig(path: Path) -> dict[str, int | bool]:
    values: dict[str, int | bool] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("# CONFIG_") and line.endswith(" is not set"):
            values[line[2 : -len(" is not set")]] = False
        elif line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
            try:
                values[key] = int(value, 0)
            except ValueError:
                values[key] = value.strip('"')
    missing = [key for key in REQUIRED_CONFIG if key not in values]
    if missing:
        raise ValueError(f"sdkconfig is missing required audio settings: {', '.join(missing)}")
    return values


def align4(value: int) -> int:
    """Match TinyUSB's 4-byte aligned endpoint-buffer unions on ESP32-S3."""
    return (value + 3) & ~3


def calculate_endpoint_payload(
    sample_rate: int, speaker_channels: int, mic_channels: int, slot_bytes: int
) -> dict[str, int]:
    """Calculate conservative full-speed packet payloads for a profile shape."""
    max_frames_per_interval = sample_rate // 1000 + 1
    out_frame_bytes = speaker_channels * slot_bytes
    in_frame_bytes = mic_channels * slot_bytes
    out_packet_bytes = max_frames_per_interval * out_frame_bytes
    in_packet_bytes = max_frames_per_interval * in_frame_bytes
    return {
        "playback_out": out_packet_bytes,
        "capture_in": in_packet_bytes,
        "explicit_feedback": FEEDBACK_PACKET_BYTES,
        "aggregate_iso_payload": out_packet_bytes + in_packet_bytes + FEEDBACK_PACKET_BYTES,
    }


def endpoint_payload_checks(payload: dict[str, int]) -> dict[str, bool]:
    return {
        "out_endpoint_within_fs_limit": payload["playback_out"] <= FS_ISO_PACKET_LIMIT_BYTES,
        "in_endpoint_within_fs_limit": payload["capture_in"] <= FS_ISO_PACKET_LIMIT_BYTES,
        "aggregate_iso_payload_within_project_limit": payload["aggregate_iso_payload"] <= PROJECT_ISO_PAYLOAD_LIMIT_BYTES,
    }


def calculate_budget(profile: str, config: dict[str, int | bool]) -> dict[str, object]:
    if profile not in PROFILES:
        raise ValueError(f"unknown profile: {profile}")
    expected = PROFILES[profile]
    integer_keys = [key for key in REQUIRED_CONFIG if key != "CONFIG_TOP01_CAPTURE_SEQUENCE"]
    for key in integer_keys:
        if not isinstance(config.get(key), int) or isinstance(config.get(key), bool):
            raise ValueError(f"{key} must be an integer")

    sample_rate = int(config["CONFIG_UAC_SAMPLE_RATE"])
    speaker_channels = int(config["CONFIG_UAC_SPEAKER_CHANNEL_NUM"])
    mic_channels = int(config["CONFIG_UAC_MIC_CHANNEL_NUM"])
    slot_bytes = int(config["CONFIG_UAC_BYTES_PER_SAMPLE"])
    valid_bits = int(config["CONFIG_UAC_BIT_RESOLUTION"])
    speaker_interval_ms = int(config["CONFIG_UAC_SPK_INTERVAL_MS"])
    mic_interval_ms = int(config["CONFIG_UAC_MIC_INTERVAL_MS"])
    sequence_value = config.get("CONFIG_TOP01_CAPTURE_SEQUENCE", False)
    sequence_enabled = sequence_value is True or sequence_value in (1, "y", "Y")

    if (slot_bytes, valid_bits, sequence_enabled) != (
        expected["slot_bytes"], expected["valid_bits"], expected["sequence"]
    ):
        raise ValueError(
            f"sdkconfig does not match {profile}: expected {expected['slot_bytes']}-byte "
            f"slots/{expected['valid_bits']} valid bits/sequence={expected['sequence']}, got "
            f"{slot_bytes}-byte slots/{valid_bits} valid bits/sequence={sequence_enabled}"
        )
    if sample_rate != 48000:
        raise ValueError("TOP-01 currently supports only its qualified 48 kHz profile")
    if speaker_channels != 2 or mic_channels != 2:
        raise ValueError("TOP-01 currently supports stereo playback and capture only")
    if slot_bytes not in (2, 3, 4) or not (1 <= valid_bits <= slot_bytes * 8):
        raise ValueError("sample width and slot width are inconsistent")
    if speaker_interval_ms < 1 or mic_interval_ms < 1:
        raise ValueError("worker intervals must be at least 1 ms")
    freertos_hz = int(config["CONFIG_FREERTOS_HZ"])
    if freertos_hz <= 0:
        raise ValueError("CONFIG_FREERTOS_HZ must be positive")
    playback_restart_ms = int(config["CONFIG_UAC_SPK_NEW_PLAY_INTERVAL"])
    if playback_restart_ms <= 0:
        raise ValueError("CONFIG_UAC_SPK_NEW_PLAY_INTERVAL must be positive")

    # TinyUSB's configured endpoint maximum is floor(rate/1000) sample frames
    # plus one complete frame, allowing the largest full-speed cadence packet.
    max_frames_per_interval = sample_rate // 1000 + 1
    out_frame_bytes = speaker_channels * slot_bytes
    in_frame_bytes = mic_channels * slot_bytes
    endpoint_payload = calculate_endpoint_payload(sample_rate, speaker_channels, mic_channels, slot_bytes)
    out_packet_bytes = endpoint_payload["playback_out"]
    in_packet_bytes = endpoint_payload["capture_in"]
    aggregate_packet_bytes = endpoint_payload["aggregate_iso_payload"]

    out_fifo_bytes = align4(out_packet_bytes * (speaker_interval_ms + 1))
    in_fifo_packets = (2 * mic_interval_ms) + 2
    in_fifo_bytes = align4(in_packet_bytes * in_fifo_packets)
    ring_frame_bytes = out_frame_bytes
    ring_pcm_bytes = RING_CAPACITY_FRAMES * ring_frame_bytes
    ring_generation_bytes = RING_CAPACITY_FRAMES * RING_GENERATION_BYTES

    # The pinned UAC component invokes the application with one capture block of
    # MIC_INTERVAL_MS and one playback block of max(1 ms, SPK_INTERVAL_MS / 2).
    # Keep its double-buffered capture staging and playback scratch sized to those
    # actual callback maxima, separately from the larger TinyUSB endpoint FIFOs.
    out_bytes_per_ms = (sample_rate // 1000) * out_frame_bytes
    in_bytes_per_ms = (sample_rate // 1000) * in_frame_bytes
    playback_stage_bytes = max(out_bytes_per_ms, speaker_interval_ms * out_bytes_per_ms // 2)
    capture_stage_bytes_each = mic_interval_ms * in_bytes_per_ms
    capture_stage_bytes = 2 * capture_stage_bytes_each

    # ESP32-S3 uses TinyUSB's DWC2 linear transfer buffers: one maximum packet
    # per data endpoint. The component also declares a 64-byte audio control
    # buffer and a 4-byte explicit-feedback buffer.
    tinyusb_linear_packet_bytes = align4(out_packet_bytes) + align4(in_packet_bytes)
    tinyusb_control_feedback_bytes = TINYUSB_AUDIO_CONTROL_BUFFER_BYTES + FEEDBACK_PACKET_BYTES
    tinyusb_shared_control_bytes = align4(TINYUSB_EP0_CONTROL_BUFFER_BYTES) + align4(TINYUSB_DWC2_SETUP_PACKET_BYTES)
    known_audio_storage_bytes = (
        out_fifo_bytes
        + in_fifo_bytes
        + playback_stage_bytes
        + capture_stage_bytes
        + ring_pcm_bytes
        + ring_generation_bytes
        + tinyusb_linear_packet_bytes
        + tinyusb_control_feedback_bytes
        + tinyusb_shared_control_bytes
    )
    mic_interval_ticks = (mic_interval_ms * freertos_hz) // 1000
    mic_interval_matches_tick_cadence = mic_interval_ticks * 1000 == mic_interval_ms * freertos_hz

    checks = endpoint_payload_checks(endpoint_payload)
    checks.update({
        "known_audio_storage_within_project_limit": known_audio_storage_bytes <= KNOWN_AUDIO_STORAGE_LIMIT_BYTES,
        "capture_interval_has_nonzero_freertos_delay": mic_interval_ticks >= 1,
        "capture_interval_matches_freertos_tick_cadence": mic_interval_matches_tick_cadence,
    })
    report: dict[str, object] = {
        "schema": "techrote.usbaudio.top01.transport-budget.v2",
        "profile": profile,
        "sample_rate_hz": sample_rate,
        "channels": {"playback": speaker_channels, "capture": mic_channels},
        "format": {"valid_bits": valid_bits, "subslot_bytes": slot_bytes},
        "service_interval_ms": 1,
        "max_sample_frames_per_interval": max_frames_per_interval,
        "endpoint_packet_bytes": {
            **endpoint_payload,
        },
        "known_audio_storage_bytes": {
            "tinyusb_playback_out_fifo": out_fifo_bytes,
            "tinyusb_capture_in_fifo": in_fifo_bytes,
            "capture_in_fifo_packets": in_fifo_packets,
            "uac_component_playback_staging": playback_stage_bytes,
            "uac_component_capture_staging_each": capture_stage_bytes_each,
            "uac_component_capture_staging_total": capture_stage_bytes,
            "application_frame_ring_pcm": ring_pcm_bytes,
            "application_frame_ring_generation_tags": ring_generation_bytes,
            "tinyusb_dwc2_linear_packet_buffers": tinyusb_linear_packet_bytes,
            "tinyusb_audio_control_and_feedback": tinyusb_control_feedback_bytes,
            "tinyusb_ep0_control_and_dwc2_setup": tinyusb_shared_control_bytes,
            "aggregate": known_audio_storage_bytes,
            "scope": "Explicit TOP-01/TinyUSB USB audio transport arrays for pinned usb_device_uac 1.3.2 and TinyUSB 0.19.0~3, including component staging, application ring metadata, aligned DWC2 linear packet buffers, audio control/feedback, shared EP0 control and DWC2 setup buffers; excludes task stacks, allocator metadata, UAC structure fields, and unrelated firmware allocations.",
        },
        "capture_worker_timing": {
            "freertos_tick_rate_hz": freertos_hz,
            "mic_interval_ms": mic_interval_ms,
            "mic_interval_ticks": mic_interval_ticks,
            "mic_interval_matches_tick_cadence": mic_interval_matches_tick_cadence,
            "playback_restart_interval_ms": playback_restart_ms,
            "playback_restart_threshold_us": playback_restart_ms * 1000,
        },
        "limits": {
            "per_endpoint_fs_iso_bytes": FS_ISO_PACKET_LIMIT_BYTES,
            "project_aggregate_iso_payload_bytes_per_frame": PROJECT_ISO_PAYLOAD_LIMIT_BYTES,
            "project_known_audio_storage_bytes": KNOWN_AUDIO_STORAGE_LIMIT_BYTES,
            "minimum_capture_interval_ms_for_nonzero_delay": (1000 + freertos_hz - 1) // freertos_hz,
        },
        "checks": checks,
        "verdict": "PASS" if all(checks.values()) else "FAIL",
    }
    return report


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=sorted(PROFILES))
    parser.add_argument("sdkconfig", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = calculate_budget(args.profile, parse_sdkconfig(args.sdkconfig))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"transport budget rejected: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"verdict": report["verdict"], "report": str(args.output)}))
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(_main())
