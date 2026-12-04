#!/usr/bin/env python3
"""Verify that ESP-IDF compiled the selected TRN-01 profile settings."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


PROFILES: dict[str, dict[str, object]] = {
    "baseline": {"mic_ms": 10, "cpu_mhz": 160, "mic_core": -1, "pm_enabled": False, "metrics": (False, False, False), "render": (False, False, False)},
    "mic-1ms": {"mic_ms": 1, "cpu_mhz": 160, "mic_core": -1, "pm_enabled": False, "metrics": (False, False, False), "render": (False, False, False)},
    "phy-diag": {"mic_ms": 1, "cpu_mhz": 160, "mic_core": -1, "pm_enabled": False, "metrics": (False, False, False), "render": (False, False, False)},
    "perf-control": {"mic_ms": 1, "cpu_mhz": 240, "mic_core": 1, "pm_enabled": False, "metrics": (False, False, False), "render": (False, False, False)},
    "perf-report3": {"mic_ms": 1, "cpu_mhz": 240, "mic_core": 1, "pm_enabled": False, "metrics": (True, False, False), "render": (False, False, False)},
    "perf": {"mic_ms": 1, "cpu_mhz": 240, "mic_core": 1, "pm_enabled": False, "metrics": (True, True, False), "render": (False, False, False)},
    "perf-boundary": {"mic_ms": 1, "cpu_mhz": 240, "mic_core": 1, "pm_enabled": False, "metrics": (True, True, True), "render": (False, False, False)},
    "syn-r1": {"mic_ms": 10, "cpu_mhz": 160, "mic_core": -1, "pm_enabled": False, "metrics": (False, False, False), "render": (True, False, False)},
    "syn-r2": {"mic_ms": 10, "cpu_mhz": 160, "mic_core": -1, "pm_enabled": False, "metrics": (False, False, False), "render": (False, True, False)},
    "syn-r3": {"mic_ms": 10, "cpu_mhz": 160, "mic_core": -1, "pm_enabled": False, "metrics": (False, False, False), "render": (False, False, True)},
}

METRIC_MACROS = (
    "CONFIG_TRN01_CALLBACK_METRICS",
    "CONFIG_TRN01_CALLBACK_INTERVAL_METRICS",
    "CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS",
)
RENDER_MACROS = (
    "CONFIG_TRN01_RENDER_SYN_R1",
    "CONFIG_TRN01_RENDER_SYN_R2",
    "CONFIG_TRN01_RENDER_SYN_R3",
)


def parse_macros(header: str) -> dict[str, str]:
    return dict(re.findall(r"^#define\s+(CONFIG_[A-Z0-9_]+)\s+([^\s]+)", header, re.MULTILINE))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--header", required=True, type=Path)
    parser.add_argument("--profile", required=True, choices=PROFILES)
    parser.add_argument("--mic-interval-ms", required=True, type=int, choices=(1, 10))
    args = parser.parse_args()

    if not args.header.is_file():
        parser.error(f"compiled sdkconfig header does not exist: {args.header}")

    macros = parse_macros(args.header.read_text(encoding="utf-8"))
    profile = PROFILES[args.profile]
    expected_mic_ms = int(profile["mic_ms"])
    expected = {"CONFIG_UAC_MIC_INTERVAL_MS": str(expected_mic_ms)}
    if args.mic_interval_ms != expected_mic_ms:
        mismatches = [f"{args.profile} requires --mic-interval-ms {expected_mic_ms}, got {args.mic_interval_ms}"]
    else:
        mismatches = []
    expected["CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ"] = str(profile["cpu_mhz"])
    expected["CONFIG_UAC_MIC_TASK_CORE"] = str(profile["mic_core"])

    for name, value in expected.items():
        actual = macros.get(name)
        if actual != value:
            mismatches.append(f"{name}: expected {value}, got {actual!r}")

    for name, enabled in zip(METRIC_MACROS, profile["metrics"], strict=True):
        actual = macros.get(name)
        if enabled and actual != "1":
            mismatches.append(f"{name}: expected enabled, got {actual!r}")
        if not enabled and actual is not None:
            mismatches.append(f"{name}: expected disabled, got {actual!r}")

    for name, enabled in zip(RENDER_MACROS, profile["render"], strict=True):
        actual = macros.get(name)
        if enabled and actual != "1":
            mismatches.append(f"{name}: expected enabled, got {actual!r}")
        if not enabled and actual is not None:
            mismatches.append(f"{name}: expected disabled, got {actual!r}")

    power_management = macros.get("CONFIG_PM_ENABLE") == "1"
    if power_management != profile["pm_enabled"]:
        mismatches.append(f"CONFIG_PM_ENABLE: expected {profile['pm_enabled']}, got {power_management}")

    if mismatches:
        print(json.dumps({"outcome": "FAIL", "profile": args.profile, "mismatches": mismatches}, indent=2))
        return 1

    print(json.dumps({
        "outcome": "PASS",
        "profile": args.profile,
        "micIntervalMs": args.mic_interval_ms,
        "cpuMHz": profile["cpu_mhz"],
        "micTaskCore": profile["mic_core"],
        "powerManagementEnabled": profile["pm_enabled"],
        "metrics": dict(zip(METRIC_MACROS, profile["metrics"], strict=True)),
        "renderers": dict(zip(RENDER_MACROS, profile["render"], strict=True)),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
