#!/usr/bin/env python3
"""Extract and validate the exact descriptor arrays from the built ESP32-S3 ELF."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection


SPECIMEN = Path(__file__).resolve().parents[1]
DEFAULT_ELF = SPECIMEN / "firmware" / "build" / "trn01_uac.elf"
DEFAULT_OUT = SPECIMEN / "evidence" / "descriptor-evidence.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hash_normalized_config_bytes(data: bytes) -> str:
    """Hash sdkconfig bytes after normalizing platform-specific newline sequences."""
    normalized = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(normalized).hexdigest()


def sha256_normalized_config(path: Path) -> str:
    return hash_normalized_config_bytes(path.read_bytes())


def extract_symbol(elf: ELFFile, wanted: str) -> bytes:
    for section in elf.iter_sections():
        if not isinstance(section, SymbolTableSection):
            continue
        for symbol in section.iter_symbols():
            if symbol.name != wanted:
                continue
            data_section = elf.get_section(symbol["st_shndx"])
            start = symbol["st_value"] - data_section["sh_addr"]
            end = start + symbol["st_size"]
            data = data_section.data()[start:end]
            if len(data) != symbol["st_size"] or not data:
                raise ValueError(f"Could not read non-empty ELF symbol {wanted}")
            return data
    raise ValueError(f"ELF symbol not found: {wanted}")


def walk_descriptors(data: bytes) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    offset = 0
    current_interface: dict[str, int] | None = None
    while offset < len(data):
        length = data[offset]
        if length < 2 or offset + length > len(data):
            raise ValueError(f"Invalid descriptor at byte offset {offset}: length={length}")
        kind = data[offset + 1]
        entry: dict[str, object] = {"offset": offset, "length": length, "type": f"0x{kind:02X}"}
        block = data[offset : offset + length]
        if kind == 0x0B:
            entry["descriptor"] = "IAD"
            entry["firstInterface"] = block[2]
            entry["interfaceCount"] = block[3]
            entry["functionClass"] = f"0x{block[4]:02X}"
            entry["functionSubclass"] = f"0x{block[5]:02X}"
            entry["functionProtocol"] = f"0x{block[6]:02X}"
        elif kind == 0x04:
            current_interface = {
                "number": block[2], "alternate": block[3], "declaredEndpoints": block[4],
                "class": block[5], "subclass": block[6],
            }
            entry["descriptor"] = "Interface"
            entry.update(current_interface)
            entry["class"] = f"0x{block[5]:02X}"
            entry["subclass"] = f"0x{block[6]:02X}"
            entry["protocol"] = f"0x{block[7]:02X}"
        elif kind == 0x05:
            packet = int.from_bytes(block[4:6], "little") & 0x07FF
            entry["descriptor"] = "Endpoint"
            entry["interface"] = current_interface
            entry["address"] = f"0x{block[2]:02X}"
            entry["direction"] = "IN" if block[2] & 0x80 else "OUT"
            entry["attributes"] = f"0x{block[3]:02X}"
            entry["interval"] = block[6]
            entry["maxPacketBytes"] = packet
            if packet > 1023:
                raise ValueError(f"Full-speed endpoint payload exceeds 1023 bytes: {entry}")
        elif kind == 0x21:
            entry["descriptor"] = "HID"
            entry["interface"] = current_interface
            if length >= 9:
                entry["hidBcd"] = f"0x{int.from_bytes(block[2:4], 'little'):04X}"
                entry["reportDescriptorLength"] = int.from_bytes(block[7:9], "little")
        elif kind == 0x24 and length >= 4:
            subtype = block[2]
            entry["descriptor"] = "Audio class-specific interface"
            entry["subtype"] = f"0x{subtype:02X}"
            entry["interface"] = current_interface
            if (subtype == 0x01 and length >= 9 and current_interface is not None
                    and current_interface["class"] == 1 and current_interface["subclass"] == 1):
                entry["audioControlHeaderControls"] = block[8]
            elif subtype == 0x0A and length >= 8:
                entry["clockSource"] = {
                    "entityId": block[3],
                    "attributes": f"0x{block[4]:02X}",
                    "controls": f"0x{block[5]:02X}",
                    "associatedTerminal": block[6],
                }
            elif (subtype == 0x02 and length >= 6 and current_interface is not None
                  and current_interface["class"] == 1 and current_interface["subclass"] == 2):
                entry["formatTypeI"] = {
                    "formatType": block[3],
                    "subslotBytes": block[4],
                    "bitResolution": block[5],
                }
            elif subtype == 0x02 and length >= 17:
                entry["terminal"] = "Input"
                entry["entityId"] = block[3]
                entry["controls"] = int.from_bytes(block[14:16], "little")
            elif subtype == 0x03 and length >= 12:
                entry["terminal"] = "Output"
                entry["entityId"] = block[3]
                entry["controls"] = int.from_bytes(block[9:11], "little")
        found.append(entry)
        offset += length
    return found


def parse_hid_report_layout(data: bytes) -> dict[str, dict[str, int]]:
    """Return payload bit counts indexed by (report type, report ID)."""
    report_size = 0
    report_count = 0
    report_id = 0
    layouts: dict[str, dict[str, int]] = {"input": {}, "output": {}, "feature": {}}
    offset = 0
    while offset < len(data):
        prefix = data[offset]
        offset += 1
        if prefix == 0xFE:
            if offset + 2 > len(data):
                raise ValueError("Truncated HID long item")
            length = data[offset]
            offset += 2
            offset += length
            if offset > len(data):
                raise ValueError("HID long item exceeds report descriptor")
            continue
        size_code = prefix & 0x03
        size = 4 if size_code == 3 else size_code
        if offset + size > len(data):
            raise ValueError("HID short item exceeds report descriptor")
        value = int.from_bytes(data[offset : offset + size], "little")
        offset += size
        item_type = (prefix >> 2) & 0x03
        tag = (prefix >> 4) & 0x0F
        if item_type == 1:  # Global items
            if tag == 7:
                report_size = value
            elif tag == 8:
                report_id = value
            elif tag == 9:
                report_count = value
        elif item_type == 0 and tag in (8, 9, 11):  # Input / Output / Feature main items
            kind = {8: "input", 9: "output", 11: "feature"}[tag]
            key = str(report_id)
            layouts[kind][key] = layouts[kind].get(key, 0) + report_size * report_count
    return layouts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", type=Path, default=DEFAULT_ELF)
    parser.add_argument("--firmware-image", type=Path)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--source-commit")
    parser.add_argument("--profile", choices=("baseline", "mic-1ms", "phy-diag", "perf-control", "perf-report3", "perf", "perf-boundary", "syn-r1", "syn-r2", "syn-r3"), default="baseline")
    parser.add_argument("--mic-interval-ms", type=int, choices=(1, 10))
    parser.add_argument("--sdkconfig", type=Path)
    args = parser.parse_args()

    expected_interval_ms = 1 if args.profile in ("mic-1ms", "phy-diag", "perf-control", "perf-report3", "perf", "perf-boundary") else 10
    mic_interval_ms = args.mic_interval_ms if args.mic_interval_ms is not None else expected_interval_ms
    if mic_interval_ms != expected_interval_ms:
        raise ValueError(f"Profile {args.profile} requires MIC_INTERVAL_MS={expected_interval_ms}, got {mic_interval_ms}")
    sdkconfig_path = args.sdkconfig.resolve() if args.sdkconfig else None
    sdkconfig_sha256 = None
    sdkconfig_normalized_sha256 = None
    performance_profile_config_valid: bool | None = None
    interval_metrics_profile_config_valid: bool | None = None
    boundary_metrics_profile_config_valid: bool | None = None
    if sdkconfig_path is not None:
        config_text = sdkconfig_path.read_text(encoding="utf-8")
        config_lines = [line.strip() for line in config_text.splitlines()
                        if line.startswith("CONFIG_UAC_MIC_INTERVAL_MS=")]
        expected_line = f"CONFIG_UAC_MIC_INTERVAL_MS={mic_interval_ms}"
        if config_lines != [expected_line]:
            raise ValueError(f"Effective sdkconfig does not match profile: expected exactly {expected_line}, got {config_lines}")
        metrics_enabled = "CONFIG_TRN01_CALLBACK_METRICS=y" in config_text.splitlines()
        interval_metrics_enabled = "CONFIG_TRN01_CALLBACK_INTERVAL_METRICS=y" in config_text.splitlines()
        boundary_metrics_enabled = "CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS=y" in config_text.splitlines()
        performance_profiles = ("perf-control", "perf-report3", "perf", "perf-boundary")
        if args.profile in performance_profiles:
            required_lines = (
                "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y",
                "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ=240",
                "# CONFIG_PM_ENABLE is not set",
                "CONFIG_UAC_MIC_TASK_CORE=1",
            )
            missing = [line for line in required_lines if line not in config_text.splitlines()]
            if missing:
                raise ValueError(f"Performance profile sdkconfig is missing required settings: {missing}")
            expected_metrics_enabled = args.profile in ("perf-report3", "perf", "perf-boundary")
            expected_interval_metrics_enabled = args.profile in ("perf", "perf-boundary")
            expected_boundary_metrics_enabled = args.profile == "perf-boundary"
            if metrics_enabled != expected_metrics_enabled:
                raise ValueError(f"Profile {args.profile} has unexpected Report 3 callback metrics setting")
            if interval_metrics_enabled != expected_interval_metrics_enabled:
                raise ValueError(f"Profile {args.profile} has unexpected Report 4 callback interval metrics setting")
            if boundary_metrics_enabled != expected_boundary_metrics_enabled:
                raise ValueError(f"Profile {args.profile} has unexpected Report 5 callback-boundary metrics setting")
            performance_profile_config_valid = True
            interval_metrics_profile_config_valid = True
            boundary_metrics_profile_config_valid = True
        elif metrics_enabled or interval_metrics_enabled or boundary_metrics_enabled:
            raise ValueError("Callback metrics must be absent from non-performance profiles")
        sdkconfig_sha256 = sha256(sdkconfig_path)
        sdkconfig_normalized_sha256 = sha256_normalized_config(sdkconfig_path)
    elif args.profile in ("perf-control", "perf-report3", "perf", "perf-boundary"):
        raise ValueError("Performance descriptor validation requires --sdkconfig to verify the CPU clock and power settings")

    elf_path = args.elf.resolve()
    with elf_path.open("rb") as stream:
        elf = ELFFile(stream)
        device = extract_symbol(elf, "desc_device")
        configuration = extract_symbol(elf, "desc_configuration")
        hid_report = extract_symbol(elf, "hid_report_desc")

    if len(device) != 18 or device[0] != 18 or device[1] != 1:
        raise ValueError("Unexpected USB device descriptor shape")
    if len(configuration) < 9 or configuration[0] != 9 or configuration[1] != 2:
        raise ValueError("Unexpected USB configuration descriptor shape")
    if int.from_bytes(configuration[2:4], "little") != len(configuration):
        raise ValueError("USB wTotalLength does not equal the extracted configuration size")
    if configuration[4] != 4:
        raise ValueError(f"Expected 4 configured interfaces; got {configuration[4]}")

    descriptors = walk_descriptors(configuration)
    interfaces = [item for item in descriptors if item.get("descriptor") == "Interface"]
    endpoints = [item for item in descriptors if item.get("descriptor") == "Endpoint"]
    iad = [item for item in descriptors if item.get("descriptor") == "IAD"]
    if {(item["number"], item["alternate"]) for item in interfaces} != {(0, 0), (1, 0), (1, 1), (2, 0), (2, 1), (3, 0)}:
        raise ValueError("Unexpected interface/alternate-setting allocation")
    endpoint_signatures = {(item["address"], item["maxPacketBytes"], item["attributes"], item["interval"]) for item in endpoints}
    expected_endpoints = {
        ("0x01", 196, "0x05", 1),  # asynchronous isochronous stereo playback
        ("0x81", 4, "0x11", 1),    # explicit full-speed feedback endpoint
        ("0x82", 196, "0x05", 1),  # asynchronous isochronous stereo capture
        ("0x83", 64, "0x03", 10),  # interrupt HID diagnostics
    }
    if endpoint_signatures != expected_endpoints:
        raise ValueError(f"Unexpected endpoint types, intervals, allocation, or packet sizes: {endpoint_signatures}")
    if len(iad) != 1 or iad[0]["firstInterface"] != 0 or iad[0]["interfaceCount"] != 3:
        raise ValueError("Unexpected UAC IAD range")

    ac_header = next(item for item in descriptors if item.get("descriptor") == "Audio class-specific interface" and item.get("subtype") == "0x01")
    ac_boundary = next(item["offset"] for item in interfaces if item["offset"] > ac_header["offset"])
    ac_actual_length = ac_boundary - ac_header["offset"]
    ac_declared_length = int.from_bytes(configuration[ac_header["offset"] + 6 : ac_header["offset"] + 8], "little")
    if ac_actual_length != ac_declared_length:
        raise ValueError(f"UAC2 AudioControl wTotalLength mismatch: declared={ac_declared_length}, actual={ac_actual_length}")

    for interface in interfaces:
        associated = [item for item in endpoints if item["interface"]["number"] == interface["number"] and item["interface"]["alternate"] == interface["alternate"]]
        if len(associated) != interface["declaredEndpoints"]:
            raise ValueError(f"Interface endpoint-count mismatch: {interface} has {len(associated)} endpoint descriptors")

    formats = [item["formatTypeI"] for item in descriptors if "formatTypeI" in item]
    if len(formats) != 2 or any(f["formatType"] != 1 or f["subslotBytes"] != 2 or f["bitResolution"] != 16 for f in formats):
        raise ValueError(f"Unexpected Type-I PCM format descriptors: {formats}")
    terminals = [item for item in descriptors if item.get("terminal")]
    if len(terminals) != 4 or any(item["controls"] != 0 for item in terminals):
        raise ValueError(f"Unsupported terminal controls were advertised: {terminals}")
    ac_controls = [item["audioControlHeaderControls"] for item in descriptors if "audioControlHeaderControls" in item]
    clocks = [item["clockSource"] for item in descriptors if "clockSource" in item]
    if ac_controls != [0] or len(clocks) != 1 or clocks[0]["attributes"] != "0x01" or clocks[0]["controls"] != "0x05":
        raise ValueError(f"AudioControl/clock controls do not match the implemented fixed-rate clock: ac={ac_controls}, clock={clocks}")
    hid_layout = parse_hid_report_layout(hid_report)
    expected_feature = (
        {"3": 480, "4": 480, "5": 480} if args.profile == "perf-boundary" else
        {"3": 480, "4": 480} if args.profile == "perf" else
        {"3": 480} if args.profile == "perf-report3" else
        {}
    )
    expected_hid_layout = {"input": {"2": 384}, "output": {"1": 64}, "feature": expected_feature}
    if hid_layout != expected_hid_layout:
        raise ValueError(f"Unexpected HID report payload layout: {hid_layout}")
    if int.from_bytes(device[8:10], "little") != 0x303A or int.from_bytes(device[10:12], "little") != 0x8001:
        raise ValueError("Unexpected device VID:PID")

    source_commit = args.source_commit
    if source_commit is None:
        source_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=SPECIMEN, check=True, capture_output=True, text=True
        ).stdout.strip()

    firmware_image = args.firmware_image.resolve() if args.firmware_image else (
        SPECIMEN / "firmware" / "build" / "trn01_uac.bin"
    )
    if not firmware_image.exists():
        firmware_image = SPECIMEN / "evidence" / "artifacts" / "trn01-uac2-48k-stereo-pcm16.bin"
    output = {
        "schema": "trn01-usb-descriptor-evidence-v1",
        "evidenceClass": "BUILD-REPRODUCED-ELF-SYMBOLS",
        "sourceCommit": source_commit,
        "profile": args.profile,
        "micIntervalMs": mic_interval_ms,
        "sdkconfigSha256": sdkconfig_sha256,
        "sdkconfigNormalizedSha256": sdkconfig_normalized_sha256,
        "elf": {"path": elf_path.relative_to(SPECIMEN).as_posix(), "sizeBytes": elf_path.stat().st_size, "sha256": sha256(elf_path)},
        "firmwareAppImage": ({"path": firmware_image.relative_to(SPECIMEN).as_posix(), "sizeBytes": firmware_image.stat().st_size, "sha256": sha256(firmware_image)} if firmware_image.exists() else None),
        "onWireCapture": None,
        "deviceDescriptor": {
            "length": len(device), "vid": f"0x{int.from_bytes(device[8:10], 'little'):04X}",
            "pid": f"0x{int.from_bytes(device[10:12], 'little'):04X}", "hex": device.hex(" "),
        },
        "configurationDescriptor": {
            "length": len(configuration), "declaredTotalLength": int.from_bytes(configuration[2:4], "little"),
            "interfaceCount": configuration[4], "hex": configuration.hex(" "),
        },
        "audioControl": {"offset": ac_header["offset"], "declaredTotalLength": ac_declared_length, "actualTotalLength": ac_actual_length, "headerControls": ac_controls[0], "clockSources": clocks},
        "hidReportDescriptor": {"length": len(hid_report), "hex": hid_report.hex(" ")},
        "hidReportPayloadBits": hid_layout,
        "descriptors": descriptors,
        "validation": {
            "configurationLengthMatches": True,
            "interfacesAndAlternatesMatchExpected": True,
            "endpointsTypesIntervalsAndMaxPacketSizesMatchExpected": True,
            "audioControlLengthMatches": True,
            "interfaceEndpointCountsMatch": True,
            "typeIFormatIsPcm16Stereo": True,
            "terminalControlsAreUnadvertised": True,
            "fixedClockAndSupportedControlsMatchComponent": True,
            "hidReportLengthsMatchFirmware": True,
            "callbackMetricsFeatureMatchesProfile": hid_layout["feature"] == expected_feature,
            "callbackIntervalMetricsFeatureMatchesProfile": (
                hid_layout["feature"].get("4") == 480
                if args.profile in ("perf", "perf-boundary") else "4" not in hid_layout["feature"]
            ),
            "callbackBoundaryMetricsFeatureMatchesProfile": (
                hid_layout["feature"].get("5") == 480
                if args.profile == "perf-boundary" else "5" not in hid_layout["feature"]
            ),
            "performanceProfileCpuClockAndPowerSettingsMatch": performance_profile_config_valid,
            "callbackIntervalMetricsProfileConfigMatches": interval_metrics_profile_config_valid,
            "callbackBoundaryMetricsProfileConfigMatches": boundary_metrics_profile_config_valid,
            "allIsochronousPayloadsWithinFullSpeedLimit": True,
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "elfSha256": output["elf"]["sha256"], "descriptorBytes": len(configuration)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
