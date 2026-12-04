#!/usr/bin/env python3
"""Inspect compiled FX-12 ELF descriptors and emit exact build provenance."""
import argparse
import hashlib
import json
import pathlib
import struct

from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def symbol(elf, name):
    for table in elf.iter_sections():
        if not isinstance(table, SymbolTableSection):
            continue
        for sym in table.iter_symbols():
            if sym.name == name:
                section = elf.get_section(sym["st_shndx"])
                start = sym["st_value"] - section["sh_addr"]
                data = section.data()[start:start + sym["st_size"]]
                assert data and len(data) == sym["st_size"], name
                return data
    raise AssertionError(f"Missing linked ELF symbol: {name}")


def parse_descriptors(data):
    parsed = []
    offset = 0
    current_interface = None
    while offset < len(data):
        length = data[offset]
        assert length >= 2 and offset + length <= len(data), (offset, length)
        block = data[offset:offset + length]
        if block[1] == 4:
            current_interface = (block[2], block[3])
        parsed.append((offset, block, current_interface))
        offset += length
    return parsed


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--elf", type=pathlib.Path, required=True)
    p.add_argument("--app", type=pathlib.Path, required=True)
    p.add_argument("--sdkconfig", type=pathlib.Path, required=True)
    p.add_argument("--lock", type=pathlib.Path, required=True)
    p.add_argument("--out", type=pathlib.Path, required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--idf", required=True)
    p.add_argument("--compiler", required=True)
    a = p.parse_args()

    with a.elf.open("rb") as stream:
        elf = ELFFile(stream)
        device = symbol(elf, "desc_device")
        configuration = symbol(elf, "desc_configuration")
        hid = symbol(elf, "hid_report_desc")
        resource_names = ["fx_engine_state_bytes", "fx_transport_state_bytes", "fx_working_buffer_bytes"]
        resources = {name: struct.unpack("<I", symbol(elf, name))[0] for name in resource_names}
        budget = struct.unpack("<8I", symbol(elf, "fx_usb_budget"))
        sections = [{"name": sec.name, "bytes": sec["sh_size"], "address": hex(sec["sh_addr"])}
                    for sec in elf.iter_sections() if sec["sh_flags"] & 2 and sec["sh_size"]]
        linked_strings = b"".join(sec.data() for sec in elf.iter_sections()
                                   if sec["sh_type"] == "SHT_PROGBITS" and sec["sh_flags"] & 2)

    assert len(device) == 18 and device[:2] == bytes((18, 1))
    assert struct.unpack_from("<H", device, 2)[0] == 0x0200
    assert device[4:8] == bytes((0xEF, 0x02, 0x01, 64))
    vid, pid = struct.unpack_from("<HH", device, 8)
    assert (vid, pid) == (0x303A, 0x80FC), (hex(vid), hex(pid))
    assert struct.unpack_from("<H", device, 12)[0] == 0x0001
    assert device[14:17] == bytes((1, 2, 3))
    assert b"FX-12 Stereo Noise Gate" in linked_strings
    assert b"FX12-%02X%02X%02X%02X%02X%02X" in linked_strings
    assert configuration[:2] == bytes((9, 2))
    assert struct.unpack_from("<H", configuration, 2)[0] == len(configuration)
    parsed = parse_descriptors(configuration)
    interfaces = [b for _, b, _ in parsed if b[1] == 4]
    assert {(b[2], b[3]) for b in interfaces} == {
        (0, 0), (1, 0), (1, 1), (2, 0), (2, 1), (3, 0)
    }
    assert configuration[4] == 4
    endpoints = [(b[2], b[3], struct.unpack_from("<H", b, 4)[0], b[6], itf)
                 for _, b, itf in parsed if b[1] == 5]
    expected_endpoints = {
        (0x01, 0x05, 196, 1, (1, 1)),
        (0x81, 0x11, 4, 1, (1, 1)),
        (0x82, 0x05, 196, 1, (2, 1)),
        (0x83, 0x03, 64, 10, (3, 0)),
    }
    assert set(endpoints) == expected_endpoints, endpoints
    for interface in interfaces:
        assert sum(endpoint[4] == (interface[2], interface[3]) for endpoint in endpoints) == interface[4]
    iad = [b for _, b, _ in parsed if b[1] == 11]
    assert len(iad) == 1 and iad[0][2:7] == bytes((0, 3, 1, 0, 0x20))
    for interface_number in (1, 2):
        context = (interface_number, 1)
        formats = [b for _, b, itf in parsed if itf == context and b[1:3] == bytes((0x24, 2))]
        assert formats == [bytes((6, 0x24, 2, 1, 2, 16))], formats
        streams = [b for _, b, itf in parsed if itf == context and b[1:3] == bytes((0x24, 1))]
        assert len(streams) == 1 and streams[0][10] == 2
        assert streams[0][6:10] == bytes((1, 0, 0, 0))
        assert streams[0][11:15] == bytes((3, 0, 0, 0)), "Expected front-left/front-right channel map"
    ac_pos, ac, _ = next(item for item in parsed if item[2] == (0, 0) and item[1][1:3] == bytes((0x24, 1)))
    ac_end = next(pos for pos, block, _ in parsed if pos > ac_pos and block[1] == 4)
    assert struct.unpack_from("<H", ac, 3)[0] == 0x0200
    assert struct.unpack_from("<H", ac, 6)[0] == ac_end - ac_pos
    clocks = [b for _, b, _ in parsed if b[1:3] == bytes((0x24, 10))]
    assert len(clocks) == 1 and clocks[0][3:6] == bytes((4, 3, 7))
    feature = [b for _, b, itf in parsed if itf == (0, 0) and b[1:3] == bytes((0x24, 6))]
    assert len(feature) == 1
    assert feature[0][5:9] == bytes((0x0F, 0, 0, 0)), "Master mute and volume controls must be read/write"
    assert feature[0][9:17] == bytes(8), "Per-channel controls remain unadvertised"
    assert feature[0][17] == 0, "Feature Unit string index must be zero"
    hid_desc = [b for _, b, _ in parsed if b[1] == 0x21]
    assert len(hid_desc) == 1 and int.from_bytes(hid_desc[0][7:9], "little") == len(hid)
    assert bytes((0x85, 1)) in hid and bytes((0xB1, 2)) in hid
    assert bytes((0x85, 2)) in hid and bytes((0x95, 40)) in hid
    assert budget == (2, 4312, 2156, 196, 196, 64, 48000, 4), budget
    assert resources["fx_engine_state_bytes"] < 4096
    assert resources["fx_working_buffer_bytes"] == 384
    assert a.app.stat().st_size < 0x100000
    sdkconfig = a.sdkconfig.read_text(encoding="utf-8")
    for flag in ("CONFIG_IDF_TARGET_ESP32S3=y", "CONFIG_UAC_SAMPLE_RATE=48000",
                 "CONFIG_UAC_SPEAKER_CHANNEL_NUM=2", "CONFIG_UAC_MIC_CHANNEL_NUM=2",
                 "CONFIG_UAC_BIT_RESOLUTION_16=y", "CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y"):
        assert flag in sdkconfig, flag
    assert "CONFIG_SPIRAM=y" not in sdkconfig
    report = {
        "schema": "fx12-target-audit-v1", "status": "PASS",
        "evidence_class": "BUILD-REPRODUCED-LINKED-ELF",
        "specimen": "FX-12", "source_commit": a.source, "idf_commit": a.idf,
        "compiler": a.compiler, "vid": f"{vid:04X}", "pid": f"{pid:04X}",
        "usb_product": "FX-12 Stereo Noise Gate", "uac": "UAC2 48 kHz stereo PCM16 full duplex",
        "configuration_bytes": len(configuration), "device_hex": device.hex(),
        "configuration_hex": configuration.hex(), "hid_report_hex": hid.hex(),
        "endpoints": endpoints, "compiled_usb_budget": budget,
        "target_state_bytes": resources, "elf_sections": sections,
        "application_bytes": a.app.stat().st_size, "application_sha256": sha(a.app),
        "elf_sha256": sha(a.elf), "sdkconfig_sha256": sha(a.sdkconfig),
        "dependencies_lock_sha256": sha(a.lock),
        "physical_usb_enumeration": "NOT-RUN", "physical_usb_streaming": "NOT-RUN",
        "target_audio_deadlines": "NOT-RUN",
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"specimen": "FX-12", "status": "PASS", "application_bytes": report["application_bytes"],
                      "application_sha256": report["application_sha256"], "physical": "NOT-RUN"}))


if __name__ == "__main__":
    main()
