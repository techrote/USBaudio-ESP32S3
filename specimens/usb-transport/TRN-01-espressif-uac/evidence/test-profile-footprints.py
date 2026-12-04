#!/usr/bin/env python3
"""Offline acceptance and negative tests for the matched profile comparator."""

from __future__ import annotations

import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any


MODULE_PATH = Path(__file__).with_name("compare-profile-footprints.py")
SPEC = importlib.util.spec_from_file_location("trn01_compare_profile_footprints", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load comparison module at {MODULE_PATH}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def fixture() -> dict[str, dict[str, Any]]:
    profiles: dict[str, dict[str, Any]] = {}
    flags = {
        "perf-control": (False, False, False, {}),
        "perf-report3": (True, False, False, {"3": 480}),
        "perf": (True, True, False, {"3": 480, "4": 480}),
        "perf-boundary": (True, True, True, {"3": 480, "4": 480, "5": 480}),
    }
    for index, name in enumerate(MODULE.PROFILES):
        report3, report4, report5, features = flags[name]
        sizes = {key: 1000 + index * 100 for key in MODULE.SIZE_FIELDS}
        profiles[name] = {
            "hostedArtifactName": f"trn01-hosted-firmware-{name}-123456",
            "receipt": {
                "sourceCommit": "a" * 40,
                "target": "esp32s3",
                "espIdfVersion": "ESP-IDF v5.5.6",
                "espIdfCommit": MODULE.EXPECTED_IDF_COMMIT,
                "xtensaToolchainVersion": "xtensa-esp32s3-elf-gcc (esp-14.2.0) 14.2.0",
                "esptoolVersion": "esptool v4.14.0",
            },
            "sdkconfigComparable": "CONFIG_UAC_MIC_INTERVAL_MS=1\nCONFIG_UAC_MIC_TASK_CORE=1\n",
            "sdkconfigText": (
                "CONFIG_UAC_MIC_INTERVAL_MS=1\n"
                f"CONFIG_TRN01_CALLBACK_METRICS={'y' if report3 else 'n'}\n"
                f"CONFIG_TRN01_CALLBACK_INTERVAL_METRICS={'y' if report4 else 'n'}\n"
                f"CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS={'y' if report5 else 'n'}\n"
            ),
            "configurationDescriptorBytes": 261,
            "hidReportDescriptorBytes": MODULE.EXPECTED_HID_DESCRIPTOR_LENGTHS[name],
            "hidReportFeatures": features,
            "sizeReportSha256": "e" * 64,
            "applicationImageBytes": 240000 + index * 100,
            "applicationImageSha256": str(index) * 64,
            "elfBytes": 4200000 + index * 100,
            "elfSha256": str(index + 3) * 64,
            "sdkconfigSha256": str(index + 6) * 64,
            "sdkconfigNormalizedSha256": "d" * 64,
            "sizeReport": sizes,
        }
    return profiles


def expect_rejected(label: str, mutate) -> None:
    profiles = fixture()
    mutate(profiles)
    try:
        MODULE.compare_profiles(profiles)
    except ValueError:
        return
    raise AssertionError(f"Comparator accepted invalid input: {label}")


def test_loader_checks_artifact_hash() -> None:
    profile = "perf-control"
    with tempfile.TemporaryDirectory(prefix="trn01-footprint-test-") as temp:
        root = Path(temp)
        firmware = root / "firmware"
        firmware.mkdir()
        config_path = firmware / "sdkconfig"
        config_path.write_text(
            "CONFIG_UAC_MIC_INTERVAL_MS=1\n"
            "CONFIG_UAC_MIC_TASK_CORE=1\n"
            "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y\n"
            "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ=240\n"
            "# CONFIG_PM_ENABLE is not set\n"
            "# CONFIG_TRN01_CALLBACK_METRICS is not set\n",
            encoding="utf-8",
        )
        names = (
            "trn01_uac-perf-control.bin",
            "trn01_uac-perf-control.elf",
            "bootloader-perf-control.bin",
            "partition-table-perf-control.bin",
        )
        artifacts = {}
        for index, name in enumerate(names):
            content = f"artifact-{index}".encode("ascii")
            (firmware / name).write_bytes(content)
            artifacts[name] = {"sizeBytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}

        receipt = {
            "schema": "trn01-hosted-build-receipt-v1",
            "evidenceClass": "HOSTED-SOFTWARE-BUILD",
            "physicalQualification": "NOT_RUN",
            "buildStatus": "PASS",
            "profile": profile,
            "target": "esp32s3",
            "micIntervalMs": 1,
            "sourceCommit": "a" * 40,
            "espIdfVersion": "ESP-IDF v5.5.6",
            "espIdfCommit": MODULE.EXPECTED_IDF_COMMIT,
            "xtensaToolchainVersion": "xtensa-esp32s3-elf-gcc (esp-14.2.0) 14.2.0",
            "esptoolVersion": "esptool v4.14.0",
            "staticSizeReport": {"format": "idf.py size --format json"},
            "artifacts": artifacts,
        }
        config_bytes = config_path.read_bytes()
        receipt["sdkconfigSha256"] = hashlib.sha256(config_bytes).hexdigest()
        receipt["sdkconfigNormalizedSha256"] = hashlib.sha256(MODULE.normalized_newlines(config_bytes)).hexdigest()
        (root / "build-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
        descriptor = {
            "schema": "trn01-usb-descriptor-evidence-v1",
            "evidenceClass": "BUILD-REPRODUCED-ELF-SYMBOLS",
            "sourceCommit": receipt["sourceCommit"],
            "profile": profile,
            "micIntervalMs": 1,
            "sdkconfigSha256": receipt["sdkconfigSha256"],
            "sdkconfigNormalizedSha256": receipt["sdkconfigNormalizedSha256"],
            "configurationDescriptor": {"length": 261},
            "hidReportDescriptor": {"length": 31},
            "hidReportPayloadBits": {"feature": {}},
            "firmwareAppImage": {"sizeBytes": artifacts[names[0]]["sizeBytes"], "sha256": artifacts[names[0]]["sha256"]},
            "elf": {"sizeBytes": artifacts[names[1]]["sizeBytes"], "sha256": artifacts[names[1]]["sha256"]},
            "validation": {
                "performanceProfileCpuClockAndPowerSettingsMatch": True,
                "callbackMetricsFeatureMatchesProfile": True,
                "callbackIntervalMetricsFeatureMatchesProfile": True,
                "callbackBoundaryMetricsFeatureMatchesProfile": True,
            },
        }
        (root / "descriptor-evidence.json").write_text(json.dumps(descriptor), encoding="utf-8")
        size_path = root / "size.json"
        size_bytes = json.dumps({key: 100 for key in MODULE.SIZE_FIELDS}).encode("utf-8")
        size_path.write_bytes(size_bytes)
        receipt["staticSizeReport"].update({"sizeBytes": len(size_bytes), "sha256": hashlib.sha256(size_bytes).hexdigest()})
        (root / "build-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")

        loaded = MODULE.load_profile(root, profile)
        if loaded["applicationImageBytes"] != artifacts[names[0]]["sizeBytes"]:
            raise AssertionError("Profile loader returned the wrong application image size")
        # Keep the length unchanged so this specifically exercises SHA-256 validation.
        (firmware / names[0]).write_bytes(b"tampered!!")
        try:
            MODULE.load_profile(root, profile)
        except ValueError:
            return
        raise AssertionError("Profile loader accepted a tampered application artifact")


def test_sdkconfig_hash_normalization_is_distinct_from_comparison() -> None:
    data = (
        b"CONFIG_UAC_MIC_INTERVAL_MS=1\r\n"
        b"# CONFIG_TRN01_CALLBACK_METRICS is not set\r\n"
        b"# CONFIG_TRN01_CALLBACK_INTERVAL_METRICS is not set\r\n"
    )
    expected_receipt_bytes = (
        b"CONFIG_UAC_MIC_INTERVAL_MS=1\n"
        b"# CONFIG_TRN01_CALLBACK_METRICS is not set\n"
        b"# CONFIG_TRN01_CALLBACK_INTERVAL_METRICS is not set\n"
    )
    if MODULE.normalized_newlines(data) != expected_receipt_bytes:
        raise AssertionError("Receipt newline normalization changed")
    if MODULE.comparable_config(data) != b"CONFIG_UAC_MIC_INTERVAL_MS=1\n":
        raise AssertionError("Comparison normalization failed to exclude only telemetry options")


def main() -> int:
    result = MODULE.compare_profiles(fixture())
    report3_delta = result["staticDeltas"]["report3VsControl"]
    report4_delta = result["staticDeltas"]["report4VsReport3"]
    report5_delta = result["staticDeltas"]["report5VsReports3And4"]
    if (report3_delta["applicationImageBytes"] != 100 or
            report4_delta["applicationImageBytes"] != 100 or
            report5_delta["applicationImageBytes"] != 100):
        raise AssertionError("Application-image delta attribution is incorrect")
    if report3_delta["idfSizeSummaryBytes"]["flash_code"] != 100:
        raise AssertionError("Report 3 linker-size delta is incorrect")
    if report4_delta["idfSizeSummaryBytes"]["used_diram"] != 100:
        raise AssertionError("Report 4 linker-size delta is incorrect")
    if report5_delta["idfSizeSummaryBytes"]["flash_rodata"] != 100:
        raise AssertionError("Report 5 linker-size delta is incorrect")

    expect_rejected("unexpected non-telemetry sdkconfig difference", lambda p: p["perf"].__setitem__("sdkconfigComparable", "CONFIG_UAC_MIC_INTERVAL_MS=2\nCONFIG_UAC_MIC_TASK_CORE=1\n"))
    expect_rejected("source revision mismatch", lambda p: p["perf"]["receipt"].__setitem__("sourceCommit", "c" * 40))
    expect_rejected("wrong Report 3-only descriptor", lambda p: p["perf-report3"].__setitem__("hidReportFeatures", {"3": 480, "4": 480}))
    expect_rejected("wrong Report 3-only descriptor length", lambda p: p["perf-report3"].__setitem__("hidReportDescriptorBytes", 47))
    expect_rejected("wrong Report 5 descriptor", lambda p: p["perf-boundary"].__setitem__("hidReportFeatures", {"3": 480, "4": 480}))
    expect_rejected("wrong Report 5 sdkconfig", lambda p: p["perf-boundary"].__setitem__("sdkconfigText", p["perf-boundary"]["sdkconfigText"].replace("CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS=y", "CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS=n")))
    expect_rejected("wrong Report 4 sdkconfig", lambda p: p["perf-report3"].__setitem__("sdkconfigText", "CONFIG_TRN01_CALLBACK_METRICS=y\nCONFIG_TRN01_CALLBACK_INTERVAL_METRICS=y\n"))
    expect_rejected("configuration descriptor length mismatch", lambda p: p["perf"].__setitem__("configurationDescriptorBytes", 262))
    test_loader_checks_artifact_hash()
    test_sdkconfig_hash_normalization_is_distinct_from_comparison()

    print(json.dumps({
        "schema": "trn01-callback-report-footprint-tests-v2",
        "outcome": "PASS",
        "cases": 11,
        "hardwareAccessed": False,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
