#!/usr/bin/env python3
"""Reject TOP-01 endpoint and known audio-FIFO budgets before compilation."""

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
KNOWN_AUDIO_STORAGE_LIMIT_BYTES = 32 * 1024
RING_CAPACITY_FRAMES = 1024
FEEDBACK_PACKET_BYTES = 4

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
    if not 8000 <= sample_rate <= 96000:
        raise ValueError("sample rate must be in the supported 8-96 kHz range")
    if not (1 <= speaker_channels <= 8 and 1 <= mic_channels <= 8):
        raise ValueError("channel counts must be between one and eight")
    if slot_bytes not in (2, 3, 4) or not (1 <= valid_bits <= slot_bytes * 8):
        raise ValueError("sample width and slot width are inconsistent")
    if speaker_interval_ms < 1 or mic_interval_ms < 1:
        raise ValueError("worker intervals must be at least 1 ms")

    # TinyUSB's configured endpoint maximum is floor(rate/1000) sample frames
    # plus one complete frame, allowing the largest full-speed cadence packet.
    max_frames_per_interval = sample_rate // 1000 + 1
    out_frame_bytes = speaker_channels * slot_bytes
    in_frame_bytes = mic_channels * slot_bytes
    out_packet_bytes = max_frames_per_interval * out_frame_bytes
    in_packet_bytes = max_frames_per_interval * in_frame_bytes
    aggregate_packet_bytes = out_packet_bytes + in_packet_bytes + FEEDBACK_PACKET_BYTES

    out_fifo_bytes = out_packet_bytes * (speaker_interval_ms + 1)
    in_fifo_packets = (2 * mic_interval_ms) + 2
    in_fifo_bytes = in_packet_bytes * in_fifo_packets
    ring_frame_bytes = out_frame_bytes
    ring_bytes = RING_CAPACITY_FRAMES * ring_frame_bytes
    known_audio_storage_bytes = out_fifo_bytes + in_fifo_bytes + ring_bytes

    checks = {
        "out_endpoint_within_fs_limit": out_packet_bytes <= FS_ISO_PACKET_LIMIT_BYTES,
        "in_endpoint_within_fs_limit": in_packet_bytes <= FS_ISO_PACKET_LIMIT_BYTES,
        "aggregate_iso_payload_within_project_limit": aggregate_packet_bytes <= PROJECT_ISO_PAYLOAD_LIMIT_BYTES,
        "known_audio_storage_within_project_limit": known_audio_storage_bytes <= KNOWN_AUDIO_STORAGE_LIMIT_BYTES,
    }
    report: dict[str, object] = {
        "schema": "techrote.usbaudio.top01.transport-budget.v1",
        "profile": profile,
        "sample_rate_hz": sample_rate,
        "channels": {"playback": speaker_channels, "capture": mic_channels},
        "format": {"valid_bits": valid_bits, "subslot_bytes": slot_bytes},
        "service_interval_ms": 1,
        "max_sample_frames_per_interval": max_frames_per_interval,
        "endpoint_packet_bytes": {
            "playback_out": out_packet_bytes,
            "capture_in": in_packet_bytes,
            "explicit_feedback": FEEDBACK_PACKET_BYTES,
            "aggregate_iso_payload": aggregate_packet_bytes,
        },
        "known_audio_fifo_bytes": {
            "playback_out": out_fifo_bytes,
            "capture_in": in_fifo_bytes,
            "capture_in_fifo_packets": in_fifo_packets,
            "application_frame_ring": ring_bytes,
            "aggregate": known_audio_storage_bytes,
            "scope": "Pinned TinyUSB audio FIFOs plus TOP-01 application ring; excludes stacks and unrelated firmware allocations.",
        },
        "limits": {
            "per_endpoint_fs_iso_bytes": FS_ISO_PACKET_LIMIT_BYTES,
            "project_aggregate_iso_payload_bytes_per_frame": PROJECT_ISO_PAYLOAD_LIMIT_BYTES,
            "project_known_audio_storage_bytes": KNOWN_AUDIO_STORAGE_LIMIT_BYTES,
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
