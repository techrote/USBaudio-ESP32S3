#!/usr/bin/env python3
"""Extract and validate TOP-01 USB descriptors from an ESP-IDF ELF.

UAC2 does not encode a clock source's nominal frequency in its static
descriptor. This tool validates the fixed-clock entity and the 1 ms endpoint
packet budget for the selected 48 kHz profile. The actual clock frequency
returned by the UAC2 clock-source GET_CUR request is runtime evidence and is
not claimed by this ELF report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


VID = 0x303A
PID = 0x80A1
EXPECTED_INTERFACES = {0, 1, 2}
UAC2_VERSION = 0x0200
USB_DESCRIPTOR_CONFIGURATION = 0x02
USB_DESCRIPTOR_INTERFACE = 0x04
USB_DESCRIPTOR_ENDPOINT = 0x05
USB_DESCRIPTOR_INTERFACE_ASSOCIATION = 0x0B
USB_DESCRIPTOR_CS_INTERFACE = 0x24
USB_DESCRIPTOR_CS_ENDPOINT = 0x25
USB_CLASS_AUDIO = 0x01
USB_SUBCLASS_AUDIO_CONTROL = 0x01
USB_SUBCLASS_AUDIO_STREAMING = 0x02
UAC2_AC_HEADER = 0x01
UAC2_INPUT_TERMINAL = 0x02
UAC2_OUTPUT_TERMINAL = 0x03
UAC2_CLOCK_SOURCE = 0x0A
UAC2_AS_GENERAL = 0x01
UAC2_FORMAT_TYPE = 0x02
UAC2_FORMAT_TYPE_I = 0x01
UAC2_FORMAT_PCM = 0x00000001
UAC2_CLOCK_INTERNAL_FIXED = 0x01
UAC2_USB_STREAMING_TERMINAL = 0x0101
UAC2_MICROPHONE_TERMINAL = 0x0201
CHANNEL_CONFIG_FRONT_LEFT_FRONT_RIGHT = 0x00000003
TRANSFER_TYPE_ISOCHRONOUS = 0x01
ISO_USAGE_DATA = 0x00
ISO_USAGE_FEEDBACK = 0x01
ISO_SYNC_ASYNCHRONOUS = 0x01


class DescriptorError(ValueError):
    """An ELF symbol or USB descriptor does not satisfy the TOP-01 contract."""


@dataclass
class Interface:
    number: int
    alternate: int
    endpoint_count: int
    class_code: int
    subclass_code: int
    protocol: int
    string_index: int
    endpoints: list[dict[str, int]] = field(default_factory=list)
    as_general: dict[str, int] | None = None
    format_type: dict[str, int] | None = None


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise DescriptorError(message)


def _u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 2], "little")


def _u32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 4], "little")


def _hex(value: int, digits: int = 2) -> str:
    return f"0x{value:0{digits}x}"


def _walk_descriptors(data: bytes, label: str) -> Iterable[tuple[int, bytes]]:
    offset = 0
    while offset < len(data):
        _need(len(data) - offset >= 2,
              f"{label}: truncated descriptor header at offset {offset}")
        length = data[offset]
        _need(length >= 2,
              f"{label}: invalid descriptor length {length} at offset {offset}")
        end = offset + length
        _need(end <= len(data),
              f"{label}: descriptor at offset {offset} declares {length} bytes, "
              f"but only {len(data) - offset} remain")
        yield offset, data[offset:end]
        offset = end


def _configuration_blob(raw: bytes) -> bytes:
    _need(len(raw) >= 9, "configuration symbol is shorter than its 9-byte header")
    _need(raw[0] == 9 and raw[1] == USB_DESCRIPTOR_CONFIGURATION,
          "configuration symbol does not begin with a standard 9-byte configuration descriptor")
    total_length = _u16(raw, 2)
    _need(total_length >= 9, f"configuration wTotalLength is invalid: {total_length}")
    _need(total_length <= len(raw),
          f"configuration wTotalLength is {total_length}, but ELF symbol has only {len(raw)} bytes")
    return raw[:total_length]


def _parse_configuration(data: bytes) -> dict[str, Any]:
    data = _configuration_blob(data)
    configuration = data[:9]
    interface_count = configuration[4]
    _need(interface_count == 3,
          f"configuration declares {interface_count} interfaces; TOP-01 requires 3")

    interfaces: dict[tuple[int, int], Interface] = {}
    iad_descriptors: list[dict[str, int]] = []
    ac_headers: list[dict[str, int]] = []
    ac_entity_bytes = 0
    clock_sources: list[dict[str, int]] = []
    input_terminals: list[dict[str, int]] = []
    output_terminals: list[dict[str, int]] = []
    current: Interface | None = None

    for offset, descriptor in _walk_descriptors(data[9:], "configuration"):
        absolute_offset = offset + 9
        descriptor_type = descriptor[1]

        if descriptor_type == USB_DESCRIPTOR_INTERFACE_ASSOCIATION:
            _need(len(descriptor) >= 8,
                  f"IAD at offset {absolute_offset} is shorter than 8 bytes")
            iad_descriptors.append({
                "first_interface": descriptor[2],
                "interface_count": descriptor[3],
                "function_class": descriptor[4],
                "function_subclass": descriptor[5],
                "function_protocol": descriptor[6],
            })
            continue

        if descriptor_type == USB_DESCRIPTOR_INTERFACE:
            _need(len(descriptor) >= 9,
                  f"interface descriptor at offset {absolute_offset} is shorter than 9 bytes")
            current = Interface(
                number=descriptor[2],
                alternate=descriptor[3],
                endpoint_count=descriptor[4],
                class_code=descriptor[5],
                subclass_code=descriptor[6],
                protocol=descriptor[7],
                string_index=descriptor[8],
            )
            key = (current.number, current.alternate)
            _need(key not in interfaces,
                  f"duplicate interface {current.number} alternate {current.alternate}")
            interfaces[key] = current
            continue

        if descriptor_type == USB_DESCRIPTOR_ENDPOINT:
            _need(current is not None,
                  f"endpoint descriptor at offset {absolute_offset} appears before an interface")
            _need(len(descriptor) >= 7,
                  f"endpoint descriptor at offset {absolute_offset} is shorter than 7 bytes")
            current.endpoints.append({
                "address": descriptor[2],
                "attributes": descriptor[3],
                "max_packet_size_raw": _u16(descriptor, 4),
                "interval": descriptor[6],
            })
            continue

        if descriptor_type == USB_DESCRIPTOR_CS_INTERFACE:
            _need(len(descriptor) >= 3,
                  f"class-specific interface descriptor at offset {absolute_offset} is shorter than 3 bytes")
            subtype = descriptor[2]
            if current is None:
                raise DescriptorError(
                    f"class-specific interface descriptor at offset {absolute_offset} appears before an interface"
                )
            is_ac = (current.class_code == USB_CLASS_AUDIO and
                     current.subclass_code == USB_SUBCLASS_AUDIO_CONTROL)
            is_as = (current.class_code == USB_CLASS_AUDIO and
                     current.subclass_code == USB_SUBCLASS_AUDIO_STREAMING)
            if is_ac and subtype != UAC2_AC_HEADER:
                # TinyUSB's _totallen argument counts the clock, unit, and
                # terminal descriptors. The AC header macro adds its own
                # 9-byte descriptor length to that value.
                ac_entity_bytes += len(descriptor)
            if is_ac and subtype == UAC2_AC_HEADER:
                _need(len(descriptor) >= 9,
                      f"UAC2 AC header at offset {absolute_offset} is shorter than 9 bytes")
                ac_headers.append({
                    "bcd_adc": _u16(descriptor, 3),
                    "total_length": _u16(descriptor, 6),
                })
            elif is_ac and subtype == UAC2_CLOCK_SOURCE:
                _need(len(descriptor) >= 8,
                      f"UAC2 clock source at offset {absolute_offset} is shorter than 8 bytes")
                clock_sources.append({
                    "id": descriptor[3],
                    "attributes": descriptor[4],
                    "controls": descriptor[5],
                    "associated_terminal": descriptor[6],
                })
            elif is_ac and subtype == UAC2_INPUT_TERMINAL:
                _need(len(descriptor) >= 17,
                      f"UAC2 input terminal at offset {absolute_offset} is shorter than 17 bytes")
                input_terminals.append({
                    "id": descriptor[3],
                    "terminal_type": _u16(descriptor, 4),
                    "clock_source_id": descriptor[7],
                    "channels": descriptor[8],
                    "channel_config": _u32(descriptor, 9),
                })
            elif is_ac and subtype == UAC2_OUTPUT_TERMINAL:
                _need(len(descriptor) >= 12,
                      f"UAC2 output terminal at offset {absolute_offset} is shorter than 12 bytes")
                output_terminals.append({
                    "id": descriptor[3],
                    "terminal_type": _u16(descriptor, 4),
                    "source_id": descriptor[7],
                    "clock_source_id": descriptor[8],
                })
            elif is_as and subtype == UAC2_AS_GENERAL:
                _need(len(descriptor) >= 16,
                      f"UAC2 AS General descriptor at offset {absolute_offset} is shorter than 16 bytes")
                current.as_general = {
                    "terminal_link": descriptor[3],
                    "format_type": descriptor[5],
                    "formats": _u32(descriptor, 6),
                    "channels": descriptor[10],
                    "channel_config": _u32(descriptor, 11),
                }
            elif is_as and subtype == UAC2_FORMAT_TYPE:
                _need(len(descriptor) >= 6,
                      f"UAC2 Type-I format descriptor at offset {absolute_offset} is shorter than 6 bytes")
                current.format_type = {
                    "format_type": descriptor[3],
                    "subslot_bytes": descriptor[4],
                    "valid_bits": descriptor[5],
                }

    _need(interfaces, "configuration contains no interface descriptors")
    _need(len(iad_descriptors) == 1,
          f"configuration contains {len(iad_descriptors)} IAD descriptors; expected exactly one")
    iad = iad_descriptors[0]
    _need(iad["first_interface"] == 0 and iad["interface_count"] == 3,
          "IAD must cover interfaces 0 through 2")
    _need(iad["function_class"] == USB_CLASS_AUDIO and iad["function_protocol"] == 0x20,
          "IAD must identify a UAC2 audio function (class 0x01, protocol 0x20)")
    _need({number for number, _ in interfaces} == EXPECTED_INTERFACES,
          "configuration interface descriptors must cover interface numbers 0, 1, and 2")
    expected_alternates = {(0, 0), (1, 0), (1, 1), (2, 0), (2, 1)}
    _need(set(interfaces) == expected_alternates,
          "TOP-01 must contain interface 0 alternate 0 and interfaces 1/2 alternates 0/1 only")

    for number in EXPECTED_INTERFACES:
        _need((number, 0) in interfaces,
              f"interface {number} is missing alternate setting 0")
        _need(interfaces[(number, 0)].endpoint_count == 0 and
              not interfaces[(number, 0)].endpoints,
              f"interface {number} alternate 0 is not zero-bandwidth")

    _need(interfaces[(0, 0)].class_code == USB_CLASS_AUDIO and
          interfaces[(0, 0)].subclass_code == USB_SUBCLASS_AUDIO_CONTROL,
          "interface 0 alternate 0 must be an Audio Control interface")
    for number in (1, 2):
        _need((number, 1) in interfaces,
              f"streaming interface {number} is missing alternate setting 1")
        _need(interfaces[(number, 0)].class_code == USB_CLASS_AUDIO and
              interfaces[(number, 0)].subclass_code == USB_SUBCLASS_AUDIO_STREAMING and
              interfaces[(number, 1)].class_code == USB_CLASS_AUDIO and
              interfaces[(number, 1)].subclass_code == USB_SUBCLASS_AUDIO_STREAMING,
              f"interface {number} must be UAC2 Audio Streaming at alternate settings 0 and 1")
        streaming_alt = interfaces[(number, 1)]
        _need(streaming_alt.protocol == 0x20,
              f"interface {number} alternate 1 protocol is not UAC2 (0x20)")
        _need(streaming_alt.endpoint_count == len(streaming_alt.endpoints),
              f"interface {number} alternate 1 declares {streaming_alt.endpoint_count} endpoint(s) "
              f"but contains {len(streaming_alt.endpoints)}")
        _need(streaming_alt.as_general is not None,
              f"interface {number} alternate 1 is missing its UAC2 AS General descriptor")
        _need(streaming_alt.format_type is not None,
              f"interface {number} alternate 1 is missing its UAC2 Type-I format descriptor")

    _need(interfaces[(0, 0)].protocol == 0x20,
          "interface 0 protocol is not UAC2 (0x20)")
    _need(len(ac_headers) == 1 and ac_headers[0]["bcd_adc"] == UAC2_VERSION,
          "Audio Control interface must contain exactly one UAC2 (bcdADC 0x0200) header")
    expected_ac_total_length = 9 + ac_entity_bytes
    _need(ac_headers[0]["total_length"] == expected_ac_total_length,
          f"UAC2 AC header wTotalLength is {ac_headers[0]['total_length']}; "
          f"expected 9-byte AC header plus {ac_entity_bytes} class-specific entity bytes "
          f"({expected_ac_total_length} total)")
    _need(len(clock_sources) == 1,
          f"expected one UAC2 clock source descriptor; found {len(clock_sources)}")
    clock = clock_sources[0]
    _need((clock["attributes"] & 0x03) == UAC2_CLOCK_INTERNAL_FIXED,
          "clock source is not an internal fixed clock")
    clock_id = clock["id"]
    _need(all(t["clock_source_id"] == clock_id for t in input_terminals),
          "an input terminal references a missing or different clock source")
    _need(all(t["clock_source_id"] == clock_id for t in output_terminals),
          "an output terminal references a missing or different clock source")

    _need(len(input_terminals) == 2,
          f"expected two UAC2 input terminals for duplex audio; found {len(input_terminals)}")
    for terminal_type, direction in ((UAC2_USB_STREAMING_TERMINAL, "playback USB-streaming"),
                                     (UAC2_MICROPHONE_TERMINAL, "capture microphone")):
        matches = [t for t in input_terminals if t["terminal_type"] == terminal_type]
        _need(len(matches) == 1,
              f"expected exactly one {direction} input terminal; found {len(matches)}")
        terminal = matches[0]
        _need(terminal["channels"] == 2 and
              terminal["channel_config"] == CHANNEL_CONFIG_FRONT_LEFT_FRONT_RIGHT,
              f"{direction} terminal must declare 2 channels with explicit FL+FR map 0x00000003")

    streaming_details: dict[str, dict[str, Any]] = {}
    for number, role in ((1, "playback"), (2, "capture")):
        interface = interfaces[(number, 1)]
        general = interface.as_general
        fmt = interface.format_type
        assert general is not None and fmt is not None
        _need(general["format_type"] == UAC2_FORMAT_TYPE_I and
              general["formats"] == UAC2_FORMAT_PCM,
              f"{role} AS General must advertise Type-I PCM")
        _need(general["channels"] == 2 and
              general["channel_config"] == CHANNEL_CONFIG_FRONT_LEFT_FRONT_RIGHT,
              f"{role} AS General must declare 2 channels with explicit FL+FR map 0x00000003")
        _need(fmt["format_type"] == UAC2_FORMAT_TYPE_I,
              f"{role} format descriptor is not Type I")
        _need(fmt["valid_bits"] == 24,
              f"{role} format valid-bit resolution is {fmt['valid_bits']}; expected 24")
        streaming_details[role] = {
            "interface_number": number,
            "alternate_setting": 1,
            "channels": general["channels"],
            "channel_config": _hex(general["channel_config"], 8),
            "format": "PCM Type I",
            "subslot_bytes": fmt["subslot_bytes"],
            "valid_bits": fmt["valid_bits"],
        }

    return {
        "raw": data,
        "interface_count": interface_count,
        "interfaces": interfaces,
        "iad": iad,
        "ac_header": ac_headers[0],
        "interface_alternates": [
            {
                "interface_number": interface.number,
                "alternate_setting": interface.alternate,
                "class_code": interface.class_code,
                "subclass_code": interface.subclass_code,
                "protocol": interface.protocol,
                "declared_endpoint_count": interface.endpoint_count,
                "parsed_endpoint_count": len(interface.endpoints),
            }
            for _, interface in sorted(interfaces.items())
        ],
        "clock_source": clock,
        "input_terminals": input_terminals,
        "output_terminals": output_terminals,
        "streaming": streaming_details,
    }


def validate_descriptors(device_raw: bytes, configuration_raw: bytes,
                         profile: str) -> tuple[bytes, bytes, dict[str, Any]]:
    """Validate the TOP-01 device/configuration bytes and return a JSON report."""
    if profile not in {"packed24", "packed24-sequence", "padded24", "padded24-sequence"}:
        raise DescriptorError(f"unsupported profile {profile!r}")
    device_raw = bytes(device_raw)
    configuration_raw = bytes(configuration_raw)
    _need(len(device_raw) >= 18,
          f"device symbol is {len(device_raw)} bytes; expected an 18-byte USB device descriptor")
    device = device_raw[:18]
    _need(device[0] == 18 and device[1] == 0x01,
          "device symbol does not begin with an 18-byte standard device descriptor")
    vid = _u16(device, 8)
    pid = _u16(device, 10)
    _need(vid == VID, f"device VID is {_hex(vid, 4)}; expected 0x303a")
    _need(pid == PID, f"device PID is {_hex(pid, 4)}; expected 0x80a1")
    _need(device[17] == 1,
          f"device descriptor declares {device[17]} configurations; expected 1")

    parsed = _parse_configuration(configuration_raw)
    expected_slot_bytes = 4 if profile.startswith("padded24") else 3
    expected_packet_size = 392 if expected_slot_bytes == 4 else 294
    for role, details in parsed["streaming"].items():
        _need(details["subslot_bytes"] == expected_slot_bytes,
              f"{role} subslot is {details['subslot_bytes']} bytes for profile {profile}; "
              f"expected {expected_slot_bytes}")

    playback = parsed["interfaces"][(1, 1)]
    capture = parsed["interfaces"][(2, 1)]
    _need(len(playback.endpoints) == 2,
          f"playback alternate 1 must contain OUT data and explicit feedback endpoints; "
          f"found {len(playback.endpoints)} endpoint(s)")
    _need(len(capture.endpoints) == 1,
          f"capture alternate 1 must contain one IN data endpoint; found {len(capture.endpoints)}")

    def check_audio_endpoint(endpoint: dict[str, int], role: str, direction_in: bool) -> dict[str, Any]:
        address = endpoint["address"]
        attributes = endpoint["attributes"]
        address_in = bool(address & 0x80)
        _need(address_in == direction_in,
              f"{role} endpoint {_hex(address)} has the wrong direction")
        _need((address & 0x0F) != 0, f"{role} endpoint address zero is reserved")
        _need((attributes & 0x03) == TRANSFER_TYPE_ISOCHRONOUS,
              f"{role} endpoint {_hex(address)} is not isochronous")
        _need(((attributes >> 4) & 0x03) == ISO_USAGE_DATA,
              f"{role} endpoint {_hex(address)} is not an isochronous data endpoint")
        _need(((attributes >> 2) & 0x03) == ISO_SYNC_ASYNCHRONOUS,
              f"{role} endpoint {_hex(address)} is not asynchronous")
        raw_packet = endpoint["max_packet_size_raw"]
        _need(raw_packet <= 1023,
              f"{role} endpoint packet size {raw_packet} exceeds the full-speed isochronous limit of 1023")
        _need(raw_packet == expected_packet_size,
              f"{role} endpoint max packet is {raw_packet}; profile {profile} requires "
              f"{expected_packet_size} bytes")
        _need(endpoint["interval"] == 1,
              f"{role} endpoint interval is {endpoint['interval']}; expected 1 ms (bInterval=1)")
        return {
            "address": _hex(address),
            "transfer_type": "isochronous",
            "usage": "data",
            "synchronization": "asynchronous",
            "max_packet_bytes": raw_packet,
            "interval": endpoint["interval"],
        }

    out_candidates = [ep for ep in playback.endpoints if not (ep["address"] & 0x80)]
    feedback_candidates = [ep for ep in playback.endpoints if (ep["address"] & 0x80)]
    _need(len(out_candidates) == 1,
          f"playback alternate 1 must have exactly one OUT data endpoint; found {len(out_candidates)}")
    _need(len(feedback_candidates) == 1,
          f"playback alternate 1 must have exactly one IN feedback endpoint; found {len(feedback_candidates)}")
    out_endpoint = check_audio_endpoint(out_candidates[0], "playback OUT", False)
    in_endpoint = check_audio_endpoint(capture.endpoints[0], "capture IN", True)

    feedback = feedback_candidates[0]
    fb_address = feedback["address"]
    fb_attributes = feedback["attributes"]
    _need(fb_address & 0x80,
          f"feedback endpoint {_hex(fb_address)} must be IN")
    _need((fb_attributes & 0x03) == TRANSFER_TYPE_ISOCHRONOUS and
          ((fb_attributes >> 4) & 0x03) == ISO_USAGE_FEEDBACK,
          f"endpoint {_hex(fb_address)} is not an explicit isochronous feedback endpoint")
    _need(feedback["max_packet_size_raw"] == 4,
          f"explicit feedback endpoint max packet is {feedback['max_packet_size_raw']} bytes; expected 4")
    _need(feedback["interval"] == 1,
          f"explicit feedback endpoint interval is {feedback['interval']}; expected 1 ms (bInterval=1)")
    feedback_details = {
        "address": _hex(fb_address),
        "transfer_type": "isochronous",
        "usage": "explicit feedback",
        "max_packet_bytes": 4,
        "interval": feedback["interval"],
    }
    _need(len({out_endpoint["address"], in_endpoint["address"],
               feedback_details["address"]}) == 3,
          "OUT, IN, and feedback endpoints must use distinct endpoint addresses")

    frame_bytes = 2 * expected_slot_bytes
    implied_rate = ((expected_packet_size // frame_bytes) - 1) * 1000
    _need(expected_packet_size % frame_bytes == 0 and implied_rate == 48000,
          "endpoint packet budget does not match the 48 kHz plus one-frame tolerance profile")

    details = {
        "device": {
            "usb_version_bcd": _hex(_u16(device, 2), 4),
            "vendor_id": _hex(vid, 4),
            "product_id": _hex(pid, 4),
            "configuration_count": device[17],
        },
        "configuration": {
            "total_length": len(parsed["raw"]),
            "interface_count": parsed["interface_count"],
            "uac_version": "2.0",
            "iad": {
                "first_interface": parsed["iad"]["first_interface"],
                "interface_count": parsed["iad"]["interface_count"],
                "function_class": _hex(parsed["iad"]["function_class"]),
                "function_protocol": _hex(parsed["iad"]["function_protocol"]),
            },
            "clock_source": {
                "id": parsed["clock_source"]["id"],
                "attributes": _hex(parsed["clock_source"]["attributes"]),
                "kind": "internal fixed",
                "nominal_rate_hz_in_descriptor": None,
                "packet_budget_implied_design_rate_hz": implied_rate,
                "rate_evidence": (
                    "The static UAC2 clock-source descriptor carries no nominal frequency. "
                    "The endpoint max packet encodes a 48 kHz design budget plus one stereo frame; "
                    "verify the runtime clock-source GET_CUR response separately."
                ),
            },
            "streams": parsed["streaming"],
            "audio_control": {
                "class_specific_total_length": parsed["ac_header"]["total_length"],
                "input_terminals": [
                    {
                        "id": terminal["id"],
                        "terminal_type": _hex(terminal["terminal_type"], 4),
                        "channels": terminal["channels"],
                        "channel_config": _hex(terminal["channel_config"], 8),
                        "clock_source_id": terminal["clock_source_id"],
                    }
                    for terminal in parsed["input_terminals"]
                ],
            },
            "interface_alternates": parsed["interface_alternates"],
            "endpoints": {
                "playback_out": out_endpoint,
                "capture_in": in_endpoint,
                "playback_explicit_feedback": feedback_details,
            },
            "packet_budget": {
                "speed_assumption": "full-speed, one isochronous service interval per 1 ms frame",
                "channels": 2,
                "subslot_bytes": expected_slot_bytes,
                "valid_bits": 24,
                "stereo_frame_bytes": frame_bytes,
                "design_rate_hz_inferred": implied_rate,
                "one_frame_tolerance": True,
                "max_packet_bytes_per_direction": expected_packet_size,
                "full_speed_limit_bytes": 1023,
            },
        },
    }
    return device, parsed["raw"], details


def extract_symbols_from_elf(elf_path: str | Path) -> tuple[bytes, bytes]:
    """Read the two local descriptor symbols using pyelftools."""
    try:
        from elftools.elf.elffile import ELFFile
        from elftools.common.exceptions import ELFError
    except ImportError as exc:
        raise DescriptorError(
            "pyelftools is required to read an ELF; install it with `python -m pip install pyelftools`"
        ) from exc

    path = Path(elf_path)
    try:
        stream = path.open("rb")
    except OSError as exc:
        raise DescriptorError(f"cannot open ELF {path}: {exc}") from exc

    with stream:
        try:
            elf = ELFFile(stream)
        except ELFError as exc:
            raise DescriptorError(f"cannot parse ELF {path}: {exc}") from exc
        symtab = elf.get_section_by_name(".symtab")
        if symtab is None:
            raise DescriptorError("ELF has no .symtab; descriptor symbols may have been stripped")

        def read_symbol(name: str) -> bytes:
            matches = [symbol for symbol in symtab.iter_symbols()
                       if symbol.name == name and int(symbol.entry["st_size"]) > 0]
            if len(matches) != 1:
                if not matches:
                    raise DescriptorError(f"ELF symbol {name!r} was not found or has zero size")
                raise DescriptorError(f"ELF contains {len(matches)} sized symbols named {name!r}; expected one")
            symbol = matches[0]
            section_index = symbol.entry["st_shndx"]
            if not isinstance(section_index, int):
                raise DescriptorError(f"ELF symbol {name!r} is not defined in a section")
            section = elf.get_section(section_index)
            if section is None:
                raise DescriptorError(f"ELF symbol {name!r} refers to a missing section")
            start = int(symbol.entry["st_value"]) - int(section.header["sh_addr"])
            size = int(symbol.entry["st_size"])
            if start < 0 or start + size > int(section.header["sh_size"]):
                raise DescriptorError(
                    f"ELF symbol {name!r} range [{start}, {start + size}) exceeds section size "
                    f"{section.header['sh_size']}"
                )
            return section.data()[start:start + size]

        return read_symbol("s_desc_device"), read_symbol("s_desc_configuration")


def write_report(device: bytes, configuration: bytes, details: dict[str, Any],
                 profile: str, elf_path: str | Path, output_dir: str | Path) -> Path:
    """Write raw blobs and a hash-bound JSON report; return the JSON path."""
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    device_path = target / "device_descriptor.bin"
    config_path = target / "configuration_descriptor.bin"
    report_path = target / "descriptors.json"
    device_path.write_bytes(device)
    config_path.write_bytes(configuration)
    report = {
        "schema_version": 1,
        "profile": profile,
        "elf": Path(elf_path).name,
        "artifacts": {
            "device": {
                "file": device_path.name,
                "size_bytes": len(device),
                "sha256": hashlib.sha256(device).hexdigest(),
            },
            "configuration": {
                "file": config_path.name,
                "size_bytes": len(configuration),
                "sha256": hashlib.sha256(configuration).hexdigest(),
            },
        },
        "parsed": details,
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract and validate TOP-01 UAC2 descriptors from an ELF"
    )
    parser.add_argument("elf", help="ESP-IDF ELF containing s_desc_device and s_desc_configuration")
    parser.add_argument(
        "profile",
        choices=("packed24", "packed24-sequence", "padded24", "padded24-sequence"),
    )
    parser.add_argument("output_dir", help="directory for raw descriptor blobs and descriptors.json")
    args = parser.parse_args(argv)
    try:
        device_raw, configuration_raw = extract_symbols_from_elf(args.elf)
        device, configuration, details = validate_descriptors(
            device_raw, configuration_raw, args.profile
        )
        report_path = write_report(
            device, configuration, details, args.profile, args.elf, args.output_dir
        )
    except (DescriptorError, OSError, ValueError) as exc:
        print(f"extract_descriptors: error: {exc}", file=sys.stderr)
        return 2
    print(f"Validated {args.profile} descriptors: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
