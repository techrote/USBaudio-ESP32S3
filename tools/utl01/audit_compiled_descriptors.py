#!/usr/bin/env python3
"""Extract and validate the UTL-01 descriptor objects from its ESP32-S3 ELF."""

from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

HID_REPORT_DESCRIPTOR = bytes.fromhex(
    "0600ff0901a10185020911150026ff007508953f8102c0"
)
HID_REPORT_DESCRIPTOR_QUEUE_DIAG = bytes.fromhex(
    "0600ff0901a10185020911150026ff007508953f8102"
    "85030912150026ff007508953fb102c0"
)


def validate_hid_report(raw: bytes) -> None:
    if raw not in (HID_REPORT_DESCRIPTOR, HID_REPORT_DESCRIPTOR_QUEUE_DIAG):
        raise ValueError("compiled HID report must be the reviewed ID 2 input descriptor, optionally followed by ID 3 Feature")


def elf32_symbols(path: Path) -> dict[str, tuple[int, int, int]]:
    data = path.read_bytes()
    if len(data) < 52 or data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise ValueError("expected a 32-bit little-endian ESP32-S3 ELF")
    shoff = struct.unpack_from("<I", data, 32)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 46)
    if shentsize < 40 or shstrndx >= shnum:
        raise ValueError("invalid ELF section table")

    sections = []
    for index in range(shnum):
        offset = shoff + index * shentsize
        if offset + 40 > len(data):
            raise ValueError("truncated ELF section table")
        sections.append(struct.unpack_from("<IIIIIIIIII", data, offset))
    names_section = sections[shstrndx]
    names = data[names_section[4] : names_section[4] + names_section[5]]

    def c_string(blob: bytes, offset: int) -> str:
        if offset >= len(blob):
            return ""
        end = blob.find(b"\0", offset)
        if end < 0:
            end = len(blob)
        return blob[offset:end].decode("ascii", "replace")

    symbols: dict[str, tuple[int, int, int]] = {}
    for section in sections:
        _name, kind, _flags, _addr, offset, size, link, _info, _align, entsize = section
        if kind not in (2, 11) or link >= len(sections) or entsize < 16:
            continue
        string_section = sections[link]
        string_data = data[string_section[4] : string_section[4] + string_section[5]]
        end = min(offset + size, len(data))
        for item in range(offset, end - entsize + 1, entsize):
            st_name, value, symbol_size = struct.unpack_from("<III", data, item)
            st_shndx = struct.unpack_from("<H", data, item + 14)[0]
            name = c_string(string_data, st_name)
            if name and st_shndx < len(sections):
                symbols[name] = (value, symbol_size, st_shndx)
    return symbols


def extract_symbol(path: Path, name: str, symbols: dict[str, tuple[int, int, int]]) -> bytes:
    if name not in symbols:
        raise ValueError(f"ELF symbol {name!r} was not found")
    data = path.read_bytes()
    value, size, section_index = symbols[name]
    if size <= 0:
        raise ValueError(f"ELF symbol {name!r} has no recorded size")
    # Read the referenced section header directly from the ELF.
    shoff = struct.unpack_from("<I", data, 32)[0]
    shentsize = struct.unpack_from("<H", data, 46)[0]
    offset = shoff + section_index * shentsize
    section = struct.unpack_from("<IIIIIIIIII", data, offset)
    section_address, section_offset, section_size = section[3], section[4], section[5]
    relative = value - section_address
    if relative < 0 or relative + size > section_size:
        raise ValueError(f"ELF symbol {name!r} falls outside its section")
    return data[section_offset + relative : section_offset + relative + size]


def inspect_configuration(raw: bytes) -> dict[str, object]:
    if len(raw) < 9 or raw[0] != 9 or raw[1] != 2:
        raise ValueError("compiled configuration descriptor has no 9-byte configuration header")
    total_length = struct.unpack_from("<H", raw, 2)[0]
    if total_length != len(raw):
        raise ValueError(f"configuration wTotalLength={total_length}, symbol size={len(raw)}")
    if raw[4] not in (3, 4):
        raise ValueError(f"expected 3 audio interfaces with optional HID; compiled descriptor advertises {raw[4]}")

    interfaces = []
    endpoints = []
    clock_sources = []
    audio_control_entities = {}
    as_general = {}
    format_type_i = {}
    hid_descriptors = []
    iad_count = 0
    current_interface = None
    offset = 0
    while offset < len(raw):
        if offset + 2 > len(raw):
            raise ValueError("trailing byte in compiled descriptor")
        length, descriptor_type = raw[offset], raw[offset + 1]
        if length < 2 or offset + length > len(raw):
            raise ValueError(f"malformed descriptor at byte offset {offset}")
        descriptor = raw[offset : offset + length]
        if descriptor_type == 0x0B:
            iad_count += 1
            if length != 8 or descriptor[2:8] != bytes((0, 3, 1, 0, 0x20, 0)):
                raise ValueError("expected one UAC2 IAD covering AudioControl and both streams")
        elif descriptor_type == 4:
            if length < 9:
                raise ValueError("short standard interface descriptor")
            current_interface = {
                "number": descriptor[2],
                "alternate_setting": descriptor[3],
                "declared_endpoints": descriptor[4],
                "class": descriptor[5],
                "subclass": descriptor[6],
                "protocol": descriptor[7],
            }
            current_interface["key"] = (descriptor[2], descriptor[3])
            interfaces.append(current_interface)
        elif descriptor_type == 0x24 and current_interface is not None:
            if current_interface["number"] == 0 and length >= 3:
                subtype = descriptor[2]
                if subtype == 0x0A:
                    if length != 8:
                        raise ValueError("UAC2 Clock Source descriptor must be 8 bytes")
                    entity = {
                        "kind": "clock_source",
                        "clock_id": descriptor[3],
                        "attributes": descriptor[4],
                        "controls": descriptor[5],
                        "associated_terminal": descriptor[6],
                        "string_index": descriptor[7],
                    }
                    clock_sources.append(entity)
                    entity_id = descriptor[3]
                elif subtype == 0x02:
                    if length != 17:
                        raise ValueError("UAC2 Input Terminal descriptor must be 17 bytes")
                    entity = {
                        "kind": "input_terminal",
                        "terminal_type": struct.unpack_from("<H", descriptor, 4)[0],
                        "associated_terminal": descriptor[6],
                        "clock_source": descriptor[7],
                        "channels": descriptor[8],
                        "channel_config": struct.unpack_from("<I", descriptor, 9)[0],
                    }
                    entity_id = descriptor[3]
                elif subtype == 0x03:
                    if length != 12:
                        raise ValueError("UAC2 Output Terminal descriptor must be 12 bytes")
                    entity = {
                        "kind": "output_terminal",
                        "terminal_type": struct.unpack_from("<H", descriptor, 4)[0],
                        "associated_terminal": descriptor[6],
                        "source_id": descriptor[7],
                        "clock_source": descriptor[8],
                    }
                    entity_id = descriptor[3]
                elif subtype == 0x06:
                    if length < 6:
                        raise ValueError("UAC2 Feature Unit descriptor is shorter than its entity references")
                    entity = {"kind": "feature_unit", "source_id": descriptor[4]}
                    entity_id = descriptor[3]
                else:
                    entity = None
                    entity_id = None
                if entity is not None:
                    if entity_id in audio_control_entities:
                        raise ValueError(f"AudioControl entity ID {entity_id} is duplicated")
                    audio_control_entities[entity_id] = entity
            elif current_interface["subclass"] == 2 and current_interface["alternate_setting"] == 1:
                key = current_interface["key"]
                if length >= 3 and descriptor[2] == 0x01:
                    if key in as_general or length != 16:
                        raise ValueError("each active stream must have exactly one 16-byte UAC2 AS General descriptor")
                    as_general[key] = {
                        "terminal_link": descriptor[3],
                        "controls": descriptor[4],
                        "format_type": descriptor[5],
                        "formats": struct.unpack_from("<I", descriptor, 6)[0],
                        "channels": descriptor[10],
                        "channel_config": struct.unpack_from("<I", descriptor, 11)[0],
                    }
                elif length >= 3 and descriptor[2] == 0x02:
                    if key in format_type_i or length != 6:
                        raise ValueError("each active stream must have exactly one 6-byte Type I format descriptor")
                    format_type_i[key] = {
                        "format_type": descriptor[3],
                        "subslot_bytes": descriptor[4],
                        "bit_resolution": descriptor[5],
                    }
        elif descriptor_type == 5:
            if length < 7 or current_interface is None:
                raise ValueError("endpoint descriptor is short or precedes its interface")
            endpoint = {
                "interface": current_interface["number"],
                "alternate_setting": current_interface["alternate_setting"],
                "address": descriptor[2],
                "attributes": descriptor[3],
                "max_packet_bytes": struct.unpack_from("<H", descriptor, 4)[0],
                "interval": descriptor[6],
            }
            endpoints.append(endpoint)
        elif descriptor_type == 0x21:
            if current_interface is None or current_interface["class"] != 3 or length != 9:
                raise ValueError("HID descriptor must be a 9-byte child of a HID interface")
            hid_descriptors.append({
                "interface": current_interface["number"],
                "hid_version": struct.unpack_from("<H", descriptor, 2)[0],
                "country_code": descriptor[4],
                "report_descriptor_type": descriptor[6],
                "report_descriptor_length": struct.unpack_from("<H", descriptor, 7)[0],
            })
        offset += length

    expected_settings = {(0, 0), (1, 0), (1, 1), (2, 0), (2, 1)}
    if raw[4] == 4:
        expected_settings.add((3, 0))
    interface_settings = [item["key"] for item in interfaces]
    if iad_count != 1 or len(interface_settings) != len(set(interface_settings)):
        raise ValueError("compiled descriptor has a duplicate/missing IAD or interface alternate setting")
    if set(interface_settings) != expected_settings:
        raise ValueError(f"unexpected alternate interface settings: {sorted(interface_settings)}")
    audio_interfaces = [item for item in interfaces if item["number"] < 3]
    if any(item["class"] != 1
           or item["subclass"] != (1 if item["number"] == 0 else 2)
           or item["protocol"] != 0x20 for item in audio_interfaces):
        raise ValueError("every interface must use AudioControl/AudioStreaming class and UAC2 protocol 0x20")
    hid_interface = next((item for item in interfaces if item["number"] == 3), None)
    if raw[4] == 4:
        if (hid_interface is None or hid_interface["alternate_setting"] != 0
                or hid_interface["class"] != 3 or hid_interface["subclass"] != 0
                or hid_interface["protocol"] != 0 or hid_interface["declared_endpoints"] != 1):
            raise ValueError("interface 3 must be a one-endpoint HID interface with no subclass/protocol")
        if len(hid_descriptors) != 1 or hid_descriptors[0]["interface"] != 3:
            raise ValueError("HID interface must have exactly one HID descriptor")
        if (hid_descriptors[0]["hid_version"], hid_descriptors[0]["country_code"],
                hid_descriptors[0]["report_descriptor_type"]) != (0x0111, 0, 0x22):
            raise ValueError("HID interface must advertise HID 1.11 and one report descriptor")
    elif hid_descriptors or hid_interface is not None:
        raise ValueError("HID descriptors/interfaces are present but configuration interface count is 3")

    by_key = {item["key"]: item for item in interfaces}
    endpoint_counts = {}
    for endpoint in endpoints:
        key = (endpoint["interface"], endpoint["alternate_setting"])
        endpoint_counts[key] = endpoint_counts.get(key, 0) + 1
    for key, item in by_key.items():
        if endpoint_counts.get(key, 0) != item["declared_endpoints"]:
            raise ValueError(f"interface {key} declares {item['declared_endpoints']} endpoints but has {endpoint_counts.get(key, 0)}")
    if any(by_key[key]["declared_endpoints"] != 0 for key in ((0, 0), (1, 0), (2, 0))):
        raise ValueError("AudioControl and alternate setting zero must reserve no streaming endpoint")
    if by_key[(1, 1)]["declared_endpoints"] != 2 or by_key[(2, 1)]["declared_endpoints"] != 1:
        raise ValueError("playback active alt must declare data+feedback endpoints; capture active alt one endpoint")
    if raw[4] == 4 and by_key[(3, 0)]["declared_endpoints"] != 1:
        raise ValueError("UTL-01 HID interface must declare one interrupt IN endpoint")

    expected_streams = {
        (1, 1): {"terminal_link": 1, "formats": 1},
        (2, 1): {"terminal_link": 0x13, "formats": 1},
    }
    if set(as_general) != set(expected_streams) or set(format_type_i) != set(expected_streams):
        raise ValueError("active streaming interfaces are missing an AS General or Type I format descriptor")
    for key, expected in expected_streams.items():
        general = as_general[key]
        fmt = format_type_i[key]
        if general["terminal_link"] != expected["terminal_link"]:
            raise ValueError(f"stream interface {key} is linked to the wrong UAC2 terminal")
        if general["controls"] != 0 or general["format_type"] != 1 or general["formats"] != expected["formats"]:
            raise ValueError(f"stream interface {key} must advertise uncontrolled Type I PCM")
        if general["channels"] != 2 or general["channel_config"] != 3:
            raise ValueError(f"stream interface {key} must be two-channel stereo FL/FR")
        if fmt != {"format_type": 1, "subslot_bytes": 2, "bit_resolution": 16}:
            raise ValueError(f"stream interface {key} must use Type I 16-bit samples in a 2-byte subslot")

    expected_endpoints = {
        (1, 1, 0x01): {"attributes": 0x05, "max_packet_bytes": 196, "interval": 1},
        (1, 1, 0x81): {"attributes": 0x11, "max_packet_bytes": 4, "interval": 1},
        (2, 1, 0x82): {"attributes": 0x05, "max_packet_bytes": 196, "interval": 1},
    }
    if raw[4] == 4:
        expected_endpoints[(3, 0, 0x83)] = {
            "attributes": 0x03, "max_packet_bytes": 64, "interval": 10,
        }
    endpoint_keys = [(e["interface"], e["alternate_setting"], e["address"]) for e in endpoints]
    if len(endpoint_keys) != len(set(endpoint_keys)) or set(endpoint_keys) != set(expected_endpoints):
        raise ValueError("endpoint addresses are duplicated or linked to the wrong active interface")
    endpoint_summary = []
    for endpoint in endpoints:
        key = (endpoint["interface"], endpoint["alternate_setting"], endpoint["address"])
        expected = expected_endpoints[key]
        if any(endpoint[field] != expected[field] for field in expected):
            raise ValueError(f"endpoint {key} has wrong role, packet size, or interval")
        endpoint_summary.append(endpoint)

    expected_hid_lengths = {len(HID_REPORT_DESCRIPTOR), len(HID_REPORT_DESCRIPTOR_QUEUE_DIAG)}
    if raw[4] == 4 and hid_descriptors[0]["report_descriptor_length"] not in expected_hid_lengths:
        raise ValueError("HID descriptor report length does not match the UTL-01 report descriptor")

    if len(clock_sources) != 1:
        raise ValueError("expected exactly one UAC2 clock source")
    clock = clock_sources[0]
    if (clock["clock_id"], clock["attributes"], clock["controls"]) != (4, 3, 7):
        raise ValueError("expected clock ID 4, internal programmable clock, and frequency control")
    expected_entities = {
        1: {"kind": "input_terminal", "terminal_type": 0x0101, "associated_terminal": 0, "clock_source": 4, "channels": 2, "channel_config": 3},
        2: {"kind": "feature_unit", "source_id": 1},
        3: {"kind": "output_terminal", "terminal_type": 0x0301, "associated_terminal": 0, "source_id": 2, "clock_source": 4},
        4: {"kind": "clock_source", "clock_id": 4, "attributes": 3, "controls": 7, "associated_terminal": 0, "string_index": 0},
        0x11: {"kind": "input_terminal", "terminal_type": 0x0201, "associated_terminal": 0x13, "clock_source": 4, "channels": 2, "channel_config": 3},
        0x13: {"kind": "output_terminal", "terminal_type": 0x0101, "associated_terminal": 0, "source_id": 0x11, "clock_source": 4},
    }
    if audio_control_entities != expected_entities:
        raise ValueError(f"AudioControl terminal/feature/clock graph differs from the reviewed UTL-01 profile: {audio_control_entities}")
    return {
        "total_length": total_length,
        "advertised_interfaces": raw[4],
        "interfaces": interfaces,
        "endpoints": endpoint_summary,
        "audio_control_entities": audio_control_entities,
        "stream_formats": {
            f"{key[0]}:{key[1]}": {"as_general": as_general[key], "type_i": format_type_i[key]}
            for key in expected_streams
        },
        "clock_sources": clock_sources,
        "hid": ({"interface": 3, "report_id": 2, "payload_bytes": 63,
                 "wire_bytes_with_report_id": 64,
                 "feature_report_id": (
                     3 if hid_descriptors[0]["report_descriptor_length"] ==
                     len(HID_REPORT_DESCRIPTOR_QUEUE_DIAG) else None
                 ),
                 "feature_payload_bytes": 63 if hid_descriptors[0]["report_descriptor_length"] ==
                     len(HID_REPORT_DESCRIPTOR_QUEUE_DIAG) else None,
                 "descriptor": hid_descriptors[0]}
                if raw[4] == 4 else None),
        "configuration_hex": raw.hex(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    symbols = elf32_symbols(args.elf)
    device = extract_symbol(args.elf, "desc_device", symbols)
    if len(device) != 18 or device[0] != 18 or device[1] != 1:
        raise ValueError("compiled USB device descriptor is not the standard 18-byte descriptor")
    vid, pid = struct.unpack_from("<HH", device, 8)
    if (vid, pid) != (0x303A, 0x80FD):
        raise ValueError(f"unexpected compiled VID/PID {vid:04X}:{pid:04X}")
    configuration = inspect_configuration(extract_symbol(args.elf, "desc_configuration", symbols))
    hid_report = None
    if configuration["hid"] is not None:
        hid_report = extract_symbol(args.elf, "hid_report_desc", symbols)
        validate_hid_report(hid_report)
        if configuration["hid"]["descriptor"]["report_descriptor_length"] != len(hid_report):
            raise ValueError("compiled HID descriptor length differs from report descriptor symbol")
    receipt = {
        "schema": "utl01-compiled-descriptor-audit-1",
        "verdict": "PASS",
        "evidence_class": "compiled ELF descriptor extraction; not physical on-wire capture",
        "vid": f"{vid:04X}",
        "pid": f"{pid:04X}",
        "device_descriptor_hex": device.hex(),
        "configuration": configuration,
        "hid_report_descriptor_hex": hid_report.hex() if hid_report is not None else None,
        "usb_wire_descriptor_capture": "NOT-RUN",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
