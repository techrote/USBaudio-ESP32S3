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
            entry["maxPacketBytes"] = packet
            entry["interval"] = block[6]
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
            if subtype == 0x0A and length >= 8:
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
        found.append(entry)
        offset += length
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", type=Path, default=DEFAULT_ELF)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--source-commit")
    args = parser.parse_args()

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
    endpoint_pairs = {(item["address"], item["maxPacketBytes"]) for item in endpoints}
    expected = {("0x01", 196), ("0x81", 4), ("0x82", 196), ("0x83", 64)}
    if endpoint_pairs != expected:
        raise ValueError(f"Unexpected endpoint allocation or maximum packet sizes: {endpoint_pairs}")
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
    if int.from_bytes(device[8:10], "little") != 0x303A or int.from_bytes(device[10:12], "little") != 0x8001:
        raise ValueError("Unexpected device VID:PID")

    source_commit = args.source_commit
    if source_commit is None:
        source_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=SPECIMEN, check=True, capture_output=True, text=True
        ).stdout.strip()

    firmware_image = SPECIMEN / "evidence" / "artifacts" / "trn01-uac2-48k-stereo-pcm16.bin"
    if not firmware_image.exists():
        firmware_image = SPECIMEN / "firmware" / "build" / "trn01_uac.bin"
    output = {
        "schema": "trn01-usb-descriptor-evidence-v1",
        "evidenceClass": "BUILD-REPRODUCED-ELF-SYMBOLS",
        "sourceCommit": source_commit,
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
        "audioControl": {"offset": ac_header["offset"], "declaredTotalLength": ac_declared_length, "actualTotalLength": ac_actual_length},
        "hidReportDescriptor": {"length": len(hid_report), "hex": hid_report.hex(" ")},
        "descriptors": descriptors,
        "validation": {
            "configurationLengthMatches": True,
            "interfacesAndAlternatesMatchExpected": True,
            "endpointsAndMaxPacketSizesMatchExpected": True,
            "audioControlLengthMatches": True,
            "interfaceEndpointCountsMatch": True,
            "typeIFormatIsPcm16Stereo": True,
            "allIsochronousPayloadsWithinFullSpeedLimit": True,
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "elfSha256": output["elf"]["sha256"], "descriptorBytes": len(configuration)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
