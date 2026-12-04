#!/usr/bin/env python3
"""Compare matched hosted Report 3/4/5 firmware build footprints."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


PROFILES = ("perf-control", "perf-report3", "perf", "perf-boundary")
EXPECTED_IDF_VERSION = "ESP-IDF v5.5.6"
EXPECTED_IDF_COMMIT = "880a203ae603d08a94d06aa01e0d6761958e5e9e"
TELEMETRY_CONFIG_KEYS = (
    "CONFIG_TRN01_CALLBACK_METRICS",
    "CONFIG_TRN01_CALLBACK_INTERVAL_METRICS",
    "CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS",
)
SIZE_FIELDS = (
    "dram_data", "dram_bss", "used_dram",
    "iram_text", "iram_vectors", "used_iram",
    "diram_data", "diram_bss", "diram_text", "diram_vectors",
    "diram_rodata", "diram_other", "used_diram",
    "flash_code", "flash_rodata", "flash_other", "used_flash_non_ram",
    "total_size",
)
EXPECTED_FEATURES = {
    "perf-control": {},
    "perf-report3": {"3": 480},
    "perf": {"3": 480, "4": 480},
    "perf-boundary": {"3": 480, "4": 480, "5": 480},
}
EXPECTED_HID_DESCRIPTOR_LENGTHS = {
    "perf-control": 31,
    "perf-report3": 39,
    "perf": 47,
    "perf-boundary": 55,
}
EXPECTED_CONFIG_FLAGS = {
    "perf-control": (False, False, False),
    "perf-report3": (True, False, False),
    "perf": (True, True, False),
    "perf-boundary": (True, True, True),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized_newlines(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def comparable_config(data: bytes) -> bytes:
    normalized = normalized_newlines(data)
    kept = []
    for raw_line in normalized.splitlines():
        line = raw_line.decode("utf-8")
        if any(
            line.startswith(f"{key}=") or line == f"# {key} is not set"
            for key in TELEMETRY_CONFIG_KEYS
        ):
            continue
        kept.append(raw_line)
    return b"\n".join(kept) + b"\n"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def load_profile(artifact_dir: Path, profile: str) -> dict[str, Any]:
    receipt_path = artifact_dir / "build-receipt.json"
    descriptor_path = artifact_dir / "descriptor-evidence.json"
    size_path = artifact_dir / "size.json"
    firmware_dir = artifact_dir / "firmware"
    for path in (receipt_path, descriptor_path, size_path, firmware_dir / "sdkconfig"):
        _require(path.is_file(), f"{profile}: missing required hosted artifact {path}")

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    descriptor = json.loads(descriptor_path.read_text(encoding="utf-8"))
    size_report = json.loads(size_path.read_text(encoding="utf-8"))
    size_bytes = size_path.read_bytes()
    sdkconfig_path = firmware_dir / "sdkconfig"
    sdkconfig_bytes = sdkconfig_path.read_bytes()
    sdkconfig_text = sdkconfig_bytes.decode("utf-8")
    sdkconfig_hash = hashlib.sha256(sdkconfig_bytes).hexdigest()
    normalized_hash = hashlib.sha256(normalized_newlines(sdkconfig_bytes)).hexdigest()

    _require(receipt.get("schema") == "trn01-hosted-build-receipt-v1", f"{profile}: unexpected build receipt schema")
    _require(receipt.get("evidenceClass") == "HOSTED-SOFTWARE-BUILD", f"{profile}: receipt is not hosted build evidence")
    _require(receipt.get("physicalQualification") == "NOT_RUN", f"{profile}: build receipt misstates physical qualification")
    _require(receipt.get("buildStatus") == "PASS", f"{profile}: build did not pass")
    _require(receipt.get("profile") == profile, f"{profile}: build receipt profile mismatch")
    _require(receipt.get("target") == "esp32s3", f"{profile}: unexpected target")
    _require(receipt.get("espIdfVersion") == EXPECTED_IDF_VERSION, f"{profile}: unexpected ESP-IDF version")
    _require(receipt.get("espIdfCommit") == EXPECTED_IDF_COMMIT, f"{profile}: unexpected ESP-IDF commit")
    _require(isinstance(receipt.get("xtensaToolchainVersion"), str) and receipt["xtensaToolchainVersion"].strip(),
             f"{profile}: Xtensa toolchain version is missing")
    _require(isinstance(receipt.get("esptoolVersion"), str) and receipt["esptoolVersion"].strip(),
             f"{profile}: esptool version is missing")
    _require(receipt.get("micIntervalMs") == 1, f"{profile}: expected 1 ms callback interval")
    _require(receipt.get("sdkconfigSha256") == sdkconfig_hash, f"{profile}: sdkconfig hash mismatch")
    _require(receipt.get("sdkconfigNormalizedSha256") == normalized_hash, f"{profile}: normalized sdkconfig hash mismatch")
    static_size_report = receipt.get("staticSizeReport", {})
    _require(static_size_report.get("format") == "idf.py size --format json", f"{profile}: size-report format is not recorded")
    _require(static_size_report.get("sizeBytes") == len(size_bytes), f"{profile}: size-report byte length mismatch")
    _require(static_size_report.get("sha256") == hashlib.sha256(size_bytes).hexdigest(), f"{profile}: size-report SHA-256 mismatch")
    _require(descriptor.get("schema") == "trn01-usb-descriptor-evidence-v1", f"{profile}: unexpected descriptor evidence schema")
    _require(descriptor.get("evidenceClass") == "BUILD-REPRODUCED-ELF-SYMBOLS",
             f"{profile}: descriptor is not compiled ELF evidence")
    _require(descriptor.get("profile") == profile, f"{profile}: descriptor evidence profile mismatch")
    _require(descriptor.get("sourceCommit") == receipt.get("sourceCommit"), f"{profile}: descriptor/build source commits differ")
    _require(descriptor.get("sdkconfigSha256") == sdkconfig_hash, f"{profile}: descriptor sdkconfig hash mismatch")
    _require(descriptor.get("sdkconfigNormalizedSha256") == normalized_hash, f"{profile}: descriptor normalized sdkconfig hash mismatch")
    _require(descriptor.get("validation", {}).get("performanceProfileCpuClockAndPowerSettingsMatch") is True,
             f"{profile}: matched performance CPU/power settings were not validated")

    actual_flags = tuple(f"{key}=y" in sdkconfig_text.splitlines() for key in TELEMETRY_CONFIG_KEYS)
    _require(actual_flags == EXPECTED_CONFIG_FLAGS[profile], f"{profile}: unexpected telemetry sdkconfig flags {actual_flags}")

    artifacts = receipt.get("artifacts")
    _require(isinstance(artifacts, dict), f"{profile}: artifact hashes are missing")
    for name, identity in artifacts.items():
        path = firmware_dir / name
        _require(path.is_file(), f"{profile}: receipt artifact is missing: {name}")
        _require(path.stat().st_size == identity.get("sizeBytes"), f"{profile}: artifact length mismatch: {name}")
        _require(sha256(path) == identity.get("sha256"), f"{profile}: artifact SHA-256 mismatch: {name}")

    app_name = f"trn01_uac-{profile}.bin"
    elf_name = f"trn01_uac-{profile}.elf"
    _require(app_name in artifacts and elf_name in artifacts, f"{profile}: application BIN/ELF identities missing")
    app_identity = artifacts[app_name]
    elf_identity = artifacts[elf_name]
    descriptor_app = descriptor.get("firmwareAppImage")
    descriptor_elf = descriptor.get("elf")
    _require(isinstance(descriptor_app, dict) and descriptor_app.get("sha256") == app_identity.get("sha256")
             and descriptor_app.get("sizeBytes") == app_identity.get("sizeBytes"),
             f"{profile}: descriptor extractor app-image identity differs from hashed firmware artifact")
    _require(isinstance(descriptor_elf, dict) and descriptor_elf.get("sha256") == elf_identity.get("sha256")
             and descriptor_elf.get("sizeBytes") == elf_identity.get("sizeBytes"),
             f"{profile}: descriptor extractor ELF identity differs from hashed firmware artifact")

    features = descriptor.get("hidReportPayloadBits", {}).get("feature")
    _require(features == EXPECTED_FEATURES[profile], f"{profile}: HID Feature reports do not match profile: {features}")
    _require(descriptor.get("validation", {}).get("callbackMetricsFeatureMatchesProfile") is True,
             f"{profile}: Report 3 descriptor/profile validation failed")
    _require(descriptor.get("validation", {}).get("callbackIntervalMetricsFeatureMatchesProfile") is True,
             f"{profile}: Report 4 descriptor/profile validation failed")
    _require(descriptor.get("validation", {}).get("callbackBoundaryMetricsFeatureMatchesProfile") is True,
             f"{profile}: Report 5 descriptor/profile validation failed")
    config_length = descriptor.get("configurationDescriptor", {}).get("length")
    _require(isinstance(config_length, int), f"{profile}: configuration descriptor length is missing")
    hid_descriptor_length = descriptor.get("hidReportDescriptor", {}).get("length")
    _require(hid_descriptor_length == EXPECTED_HID_DESCRIPTOR_LENGTHS[profile],
             f"{profile}: unexpected compiled HID report descriptor length {hid_descriptor_length}")
    _require(descriptor.get("micIntervalMs") == 1, f"{profile}: descriptor does not record a 1 ms callback interval")
    _require(isinstance(size_report, dict), f"{profile}: IDF size report must be a JSON object")
    missing_size_fields = [key for key in SIZE_FIELDS if not isinstance(size_report.get(key), int)]
    _require(not missing_size_fields, f"{profile}: IDF size JSON is missing integer fields: {missing_size_fields}")

    return {
        "profile": profile,
        "hostedArtifactName": artifact_dir.name,
        "receipt": receipt,
        "descriptor": descriptor,
        "sdkconfigText": sdkconfig_text,
        "sdkconfigComparable": comparable_config(sdkconfig_bytes).decode("utf-8"),
        "sdkconfigSha256": sdkconfig_hash,
        "sdkconfigNormalizedSha256": normalized_hash,
        "applicationImageBytes": app_identity["sizeBytes"],
        "applicationImageSha256": app_identity["sha256"],
        "elfBytes": elf_identity["sizeBytes"],
        "elfSha256": elf_identity["sha256"],
        "configurationDescriptorBytes": config_length,
        "hidReportDescriptorBytes": hid_descriptor_length,
        "hidReportFeatures": features,
        "sizeReportSha256": hashlib.sha256(size_bytes).hexdigest(),
        "sizeReport": {key: size_report[key] for key in SIZE_FIELDS},
    }


def compare_profiles(profiles: dict[str, dict[str, Any]]) -> dict[str, Any]:
    _require(set(profiles) == set(PROFILES), f"Expected exactly these profiles: {PROFILES}")
    reference = profiles["perf-control"]
    reference_receipt = reference["receipt"]
    reference_config = reference["sdkconfigComparable"]
    reference_descriptor_bytes = reference["configurationDescriptorBytes"]
    identity_keys = ("sourceCommit", "target", "espIdfVersion", "espIdfCommit", "xtensaToolchainVersion", "esptoolVersion")
    for profile_name in PROFILES:
        current = profiles[profile_name]
        receipt = current["receipt"]
        _require(current["sdkconfigComparable"] == reference_config,
                 f"{profile_name}: non-telemetry sdkconfig differs from perf-control")
        _require(current["configurationDescriptorBytes"] == reference_descriptor_bytes,
                 f"{profile_name}: configuration descriptor length differs")
        _require(current["hidReportDescriptorBytes"] == EXPECTED_HID_DESCRIPTOR_LENGTHS[profile_name],
                 f"{profile_name}: unexpected HID report descriptor length")
        _require(current["hidReportFeatures"] == EXPECTED_FEATURES[profile_name],
                 f"{profile_name}: unexpected HID Feature layout")
        actual_flags = tuple(
            f"{key}=y" in current["sdkconfigText"].splitlines()
            for key in TELEMETRY_CONFIG_KEYS
        )
        _require(actual_flags == EXPECTED_CONFIG_FLAGS[profile_name],
                 f"{profile_name}: unexpected telemetry sdkconfig flags {actual_flags}")
        for key in identity_keys:
            _require(receipt.get(key) == reference_receipt.get(key),
                     f"{profile_name}: hosted build identity differs for {key}")
        source_commit = receipt.get("sourceCommit")
        _require(isinstance(source_commit, str) and len(source_commit) == 40,
                 f"{profile_name}: source commit is missing or malformed")

    def delta(reference_name: str, current_name: str) -> dict[str, Any]:
        baseline = profiles[reference_name]
        current = profiles[current_name]
        return {
            "fromProfile": reference_name,
            "toProfile": current_name,
            "applicationImageBytes": current["applicationImageBytes"] - baseline["applicationImageBytes"],
            "elfFileBytes": current["elfBytes"] - baseline["elfBytes"],
            "idfSizeSummaryBytes": {
                key: current["sizeReport"][key] - baseline["sizeReport"][key]
                for key in SIZE_FIELDS
            },
        }

    return {
        "schema": "trn01-callback-reports-static-footprint-v2",
        "evidenceClass": "HOSTED-SOFTWARE-STATIC-COMPARISON",
        "physicalQualification": "NOT_RUN",
        "sourceCommit": reference_receipt.get("sourceCommit"),
        "target": "esp32s3",
        "espIdfVersion": reference_receipt.get("espIdfVersion"),
        "espIdfCommit": reference_receipt.get("espIdfCommit"),
        "profiles": {
            name: {
                "hostedArtifactName": profiles[name]["hostedArtifactName"],
                "sdkconfigSha256": profiles[name]["sdkconfigSha256"],
                "sdkconfigNormalizedSha256": profiles[name]["sdkconfigNormalizedSha256"],
                "applicationImageBytes": profiles[name]["applicationImageBytes"],
                "applicationImageSha256": profiles[name]["applicationImageSha256"],
                "elfBytes": profiles[name]["elfBytes"],
                "elfSha256": profiles[name]["elfSha256"],
                "configurationDescriptorBytes": profiles[name]["configurationDescriptorBytes"],
                "hidReportDescriptorBytes": profiles[name]["hidReportDescriptorBytes"],
                "hidReportFeatures": profiles[name]["hidReportFeatures"],
                "sizeReportSha256": profiles[name]["sizeReportSha256"],
                "idfSizeSummaryBytes": profiles[name]["sizeReport"],
            }
            for name in PROFILES
        },
        "matchedProfileChecks": {
            "sameSourceAndToolchain": True,
            "sdkconfigMatchesExceptReport3Report4AndReport5Options": True,
            "sameConfigurationDescriptorLength": True,
            "featureReportsAreControlThenReport3ThenReports3And4ThenReport5": True,
            "firmwareArtifactHashesVerified": True,
        },
        "staticDeltas": {
            "report3VsControl": delta("perf-control", "perf-report3"),
            "report4VsReport3": delta("perf-report3", "perf"),
            "report5VsReports3And4": delta("perf", "perf-boundary"),
        },
        "interpretation": (
            "Static link-map size and file-size differences from four hosted builds. "
            "These comparisons attribute linked image and statically allocated memory "
            "to each descriptor/profile step; they do not measure runtime CPU cost, "
            "callback overhead, USB delivery, or streaming continuity."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    profiles = {}
    for profile in PROFILES:
        name = f"trn01-hosted-firmware-{profile}-{args.run_id}"
        profiles[profile] = load_profile(args.artifact_root / name, profile)
    result = compare_profiles(profiles)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(args.out),
        "sourceCommit": result["sourceCommit"],
        "report3ApplicationDeltaBytes": result["staticDeltas"]["report3VsControl"]["applicationImageBytes"],
        "report4ApplicationDeltaBytes": result["staticDeltas"]["report4VsReport3"]["applicationImageBytes"],
        "report5ApplicationDeltaBytes": result["staticDeltas"]["report5VsReports3And4"]["applicationImageBytes"],
        "outcome": "PASS",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
