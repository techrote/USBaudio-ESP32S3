#!/usr/bin/env python3
"""Verify the compiled TTS USB device and configuration descriptors."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ENGINE_PIDS = {
    "microvox": 0x80C1,
    "lpc-speak": 0x80C2,
}
USB_VENDOR_ID = 0x303A
DEVICE_DESCRIPTOR_LENGTH = 18
DEVICE_DESCRIPTOR_FIXED_PREFIX = bytes.fromhex("12010002ef020140")
DEVICE_DESCRIPTOR_FIXED_SUFFIX = bytes.fromhex("000101020301")
CONFIGURATION_DESCRIPTOR_HEADER_LENGTH = 9
CONFIGURATION_DESCRIPTOR_TYPE = 2
CONFIGURATION_DESCRIPTOR_LENGTH = 211
CONFIGURATION_DESCRIPTOR_SHA256 = (
    "918b4a7d89575c4a1673396d743c60487177a1209163377ff772e4ab17695ec0"
)


def _device_descriptor_offsets(image: bytes, expected_pid: int) -> list[int]:
    expected_descriptor = (
        DEVICE_DESCRIPTOR_FIXED_PREFIX
        + USB_VENDOR_ID.to_bytes(2, "little")
        + expected_pid.to_bytes(2, "little")
        + DEVICE_DESCRIPTOR_FIXED_SUFFIX
    )
    return [
        offset
        for offset in range(max(0, len(image) - len(expected_descriptor) + 1))
        if image.startswith(expected_descriptor, offset)
    ]


def _configuration_descriptor_offsets(image: bytes) -> list[int]:
    offsets = []
    final_header_offset = len(image) - CONFIGURATION_DESCRIPTOR_HEADER_LENGTH
    for offset in range(max(0, final_header_offset + 1)):
        if (
            image[offset] != CONFIGURATION_DESCRIPTOR_HEADER_LENGTH
            or image[offset + 1] != CONFIGURATION_DESCRIPTOR_TYPE
        ):
            continue
        total_length = int.from_bytes(image[offset + 2 : offset + 4], "little")
        if total_length == CONFIGURATION_DESCRIPTOR_LENGTH:
            offsets.append(offset)
    return offsets


def validate_image(image: bytes, engine: str) -> dict[str, int | str]:
    """Validate exactly one expected device descriptor and configuration."""
    if not isinstance(image, bytes):
        raise TypeError("application image must be bytes")

    normalized_engine = engine.strip().lower()
    if normalized_engine not in ENGINE_PIDS:
        raise ValueError(f"unsupported TTS engine: {engine!r}")
    expected_pid = ENGINE_PIDS[normalized_engine]

    device_offsets = _device_descriptor_offsets(image, expected_pid)
    if len(device_offsets) != 1:
        raise ValueError(
            "expected exactly one complete 18-byte USB device descriptor "
            f"{USB_VENDOR_ID:04X}:{expected_pid:04X}; "
            f"found {len(device_offsets)}"
        )
    device_offset = device_offsets[0]
    vendor_id = USB_VENDOR_ID
    product_id = expected_pid

    configuration_offsets = _configuration_descriptor_offsets(image)
    if len(configuration_offsets) != 1:
        raise ValueError(
            "expected exactly one 211-byte USB configuration descriptor; "
            f"found {len(configuration_offsets)}"
        )
    configuration_offset = configuration_offsets[0]
    configuration = image[
        configuration_offset : configuration_offset + CONFIGURATION_DESCRIPTOR_LENGTH
    ]
    if len(configuration) != CONFIGURATION_DESCRIPTOR_LENGTH:
        raise ValueError("USB configuration descriptor is truncated")
    configuration_sha256 = hashlib.sha256(configuration).hexdigest()
    if configuration_sha256 != CONFIGURATION_DESCRIPTOR_SHA256:
        raise ValueError(
            "USB configuration descriptor SHA-256 mismatch: "
            f"expected {CONFIGURATION_DESCRIPTOR_SHA256}, found {configuration_sha256}"
        )

    return {
        "status": "PASS",
        "engine": normalized_engine,
        "vid": f"{vendor_id:04X}",
        "pid": f"{product_id:04X}",
        "deviceDescriptorOffset": device_offset,
        "deviceDescriptorBytes": DEVICE_DESCRIPTOR_LENGTH,
        "configurationDescriptorOffset": configuration_offset,
        "configurationDescriptorBytes": len(configuration),
        "configurationDescriptorSha256": configuration_sha256,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", dest="application_bin", type=Path, required=True)
    parser.add_argument("--engine", choices=sorted(ENGINE_PIDS), required=True)
    parser.add_argument("--json-output", type=Path)
    args = parser.parse_args()

    try:
        proof = validate_image(args.application_bin.read_bytes(), args.engine)
        rendered = json.dumps(proof, indent=2, sort_keys=True) + "\n"
        if args.json_output:
            args.json_output.parent.mkdir(parents=True, exist_ok=True)
            args.json_output.write_text(rendered, encoding="utf-8")
        print(
            f"PASS_USB_DESCRIPTORS {proof['engine']} "
            f"{proof['vid']}:{proof['pid']} "
            f"config_sha256={proof['configurationDescriptorSha256']}"
        )
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
