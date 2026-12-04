#!/usr/bin/env python3
"""Small offline regression for HID input/output/feature payload parsing."""

from __future__ import annotations

import importlib.util
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("extract-descriptors.py")
SPEC = importlib.util.spec_from_file_location("trn01_extract_descriptors", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load descriptor extractor at {MODULE_PATH}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def main() -> int:
    crlf_config = b"CONFIG_TARGET=y\r\n# CONFIG_OPTION is not set\r\n"
    lf_config = b"CONFIG_TARGET=y\n# CONFIG_OPTION is not set\n"
    if MODULE.hash_normalized_config_bytes(crlf_config) != MODULE.hash_normalized_config_bytes(lf_config):
        raise AssertionError("sdkconfig newline normalization is not stable across platforms")

    report = bytes((
        0x85, 0x02, 0x75, 0x08, 0x96, 0x30, 0x00, 0x81, 0x02,
        0x85, 0x01, 0x95, 0x08, 0x91, 0x02,
        0x85, 0x03, 0x95, 0x3C, 0xB1, 0x02,
        0x85, 0x04, 0x95, 0x3C, 0xB1, 0x02,
        0x85, 0x05, 0x95, 0x3C, 0xB1, 0x02,
    ))
    expected = {
        "input": {"2": 384},
        "output": {"1": 64},
        "feature": {"3": 480, "4": 480, "5": 480},
    }
    actual = MODULE.parse_hid_report_layout(report)
    if actual != expected:
        raise AssertionError(f"Unexpected HID payload layout: {actual!r}")

    report3_only = bytes((
        0x85, 0x02, 0x75, 0x08, 0x96, 0x30, 0x00, 0x81, 0x02,
        0x85, 0x01, 0x95, 0x08, 0x91, 0x02,
        0x85, 0x03, 0x95, 0x3C, 0xB1, 0x02,
    ))
    report3_expected = {
        "input": {"2": 384},
        "output": {"1": 64},
        "feature": {"3": 480},
    }
    report3_actual = MODULE.parse_hid_report_layout(report3_only)
    if report3_actual != report3_expected:
        raise AssertionError(f"Unexpected Report 3-only HID payload layout: {report3_actual!r}")

    report3_report4 = report[:-6]
    report3_report4_expected = {
        "input": {"2": 384},
        "output": {"1": 64},
        "feature": {"3": 480, "4": 480},
    }
    if MODULE.parse_hid_report_layout(report3_report4) != report3_report4_expected:
        raise AssertionError("Unexpected matched Reports 3 and 4 HID payload layout")

    malformed = report[:-1]
    try:
        MODULE.parse_hid_report_layout(malformed)
    except ValueError:
        pass
    else:
        raise AssertionError("Truncated HID descriptor main item was accepted")

    print("HID descriptor and normalized sdkconfig tests: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
