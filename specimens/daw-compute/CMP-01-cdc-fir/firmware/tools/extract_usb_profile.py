#!/usr/bin/env python3
"""Extract and check the pinned TinyUSB CDC descriptors from an ESP-IDF ELF."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess


def tool(*names: str) -> str:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    raise RuntimeError(f"required ESP-IDF ELF tool not found; tried {', '.join(names)}")


def symbol(nm: str, elf: Path, name: str) -> tuple[int, int]:
    output = subprocess.check_output([nm, "-S", str(elf)], text=True, errors="replace")
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 4 and fields[-1] == name:
            return int(fields[0], 16), int(fields[1], 16)
    raise RuntimeError(f"ELF symbol not found: {name}")


def section(readelf: str, elf: Path, name: str) -> tuple[int, int]:
    output = subprocess.check_output([readelf, "-SW", str(elf)], text=True, errors="replace")
    for line in output.splitlines():
        match = re.match(
            r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)",
            line,
        )
        if match and match.group(1) == name:
            return int(match.group(2), 16), int(match.group(3), 16)
    raise RuntimeError(f"ELF section not found: {name}")


def read_symbol(elf: Path, address: int, size: int, section_address: int,
                section_offset: int) -> bytes:
    if address < section_address or size <= 0:
        raise RuntimeError("descriptor symbol is outside its ELF section")
    offset = section_offset + address - section_address
    with elf.open("rb") as stream:
        stream.seek(offset)
        data = stream.read(size)
    if len(data) != size:
        raise RuntimeError("descriptor bytes are truncated in the ELF")
    return data


def descriptors(configuration: bytes) -> tuple[list[dict], list[dict]]:
    parsed = []
    endpoints = []
    position = 0
    while position < len(configuration):
        if position + 2 > len(configuration):
            raise RuntimeError("truncated descriptor header")
        size = configuration[position]
        kind = configuration[position + 1]
        if size < 2 or position + size > len(configuration):
            raise RuntimeError("invalid descriptor length")
        item = configuration[position:position + size]
        parsed.append({"type": kind, "length": size, "offset": position})
        if kind == 4 and size >= 9:
            parsed[-1].update({
                "interface": item[2], "alternate": item[3], "endpoint_count": item[4],
                "class": item[5], "subclass": item[6], "protocol": item[7],
            })
        elif kind == 5 and size == 7:
            address = item[2]
            attribute = item[3] & 0x03
            packet_size, interval = struct.unpack_from("<HB", item, 4)
            endpoint = {
                "address": f"0x{address:02x}",
                "direction": "IN" if address & 0x80 else "OUT",
                "transfer_type": {0: "control", 1: "isochronous", 2: "bulk", 3: "interrupt"}[attribute],
                "max_packet_bytes": packet_size,
                "interval": interval,
            }
            endpoints.append(endpoint)
            parsed[-1].update(endpoint)
        position += size
    return parsed, endpoints


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("elf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    nm = tool("xtensa-esp32s3-elf-nm", "xtensa-esp-elf-nm")
    readelf = tool("xtensa-esp32s3-elf-readelf", "xtensa-esp-elf-readelf")

    rodata_address, rodata_offset = section(readelf, args.elf, ".flash.rodata")
    config_address, config_size = symbol(nm, args.elf, "descriptor_fs_cfg_default")
    device_address, device_size = symbol(nm, args.elf, "descriptor_dev_default")
    config = read_symbol(args.elf, config_address, config_size, rodata_address, rodata_offset)
    device = read_symbol(args.elf, device_address, device_size, rodata_address, rodata_offset)
    if len(device) != 18 or device[0] != 18 or device[1] != 1:
        raise RuntimeError("device descriptor is not an 18-byte USB device descriptor")
    parsed, endpoints = descriptors(config)
    if len(config) < 9 or config[0:2] != b"\x09\x02":
        raise RuntimeError("compiled configuration descriptor is missing or malformed")
    total_length = struct.unpack_from("<H", config, 2)[0]
    if total_length != len(config) or config[4] != 2:
        raise RuntimeError("compiled configuration descriptor length/interface count mismatch")
    interfaces = [item for item in parsed if item.get("type") == 4]
    if [(item.get("class"), item.get("subclass"), item.get("protocol")) for item in interfaces] != [
        (2, 2, 0), (10, 0, 0)
    ]:
        raise RuntimeError("compiled configuration is not a single CDC-ACM control/data pair")
    data_endpoints = [item for item in endpoints if item["transfer_type"] == "bulk"]
    if [(item["address"], item["direction"], item["max_packet_bytes"]) for item in data_endpoints] != [
        ("0x02", "OUT", 64), ("0x82", "IN", 64)
    ]:
        raise RuntimeError("compiled CDC bulk endpoint addresses or full-speed MPS differ from contract")
    if not any(item["address"] == "0x81" and item["transfer_type"] == "interrupt" and
               item["max_packet_bytes"] == 8 for item in endpoints):
        raise RuntimeError("compiled CDC notification endpoint is missing")

    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "configuration_descriptor.bin").write_bytes(config)
    (args.output / "device_descriptor.bin").write_bytes(device)
    profile = {
        "source": "descriptor_fs_cfg_default and descriptor_dev_default in linked ELF",
        "not_wire_capture": True,
        "configuration_length": len(config),
        "configuration_descriptor_hex": config.hex(),
        "device_descriptor_hex": device.hex(),
        "usb_vid": f"0x{struct.unpack_from('<H', device, 8)[0]:04x}",
        "usb_pid": f"0x{struct.unpack_from('<H', device, 10)[0]:04x}",
        "device_class": f"0x{device[4]:02x}",
        "interfaces": interfaces,
        "endpoints": endpoints,
        "usb_full_speed_bulk_mps": 64,
        "usb_physical_enumeration": "NOT-RUN",
    }
    (args.output / "usb-profile.json").write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(profile, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
