#!/usr/bin/env python3
"""Audit actual linked ELF descriptors, resource constants and artifact provenance.

This is compiled evidence only. It does not execute the ESP32-S3 or a USB host.
"""
import argparse
import hashlib
import json
import pathlib
import struct
import subprocess

from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection

ROOT = pathlib.Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def symbol(elf, name):
    for table in elf.iter_sections():
        if not isinstance(table, SymbolTableSection):
            continue
        for sym in table.iter_symbols():
            if sym.name != name:
                continue
            section = elf.get_section(sym["st_shndx"])
            start = sym["st_value"] - section["sh_addr"]
            data = section.data()[start:start + sym["st_size"]]
            assert data and len(data) == sym["st_size"], name
            return data
    raise AssertionError(f"Missing linked symbol {name}")


def descriptors(data):
    result, pos, interface = [], 0, None
    while pos < len(data):
        length = data[pos]
        assert length >= 2 and pos + length <= len(data), (pos, length)
        block = data[pos:pos+length]
        if block[1] == 4:
            interface = (block[2], block[3])
        result.append((pos, block, interface))
        pos += length
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--specimen", required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()
    index = json.loads((ROOT/"tools/fx_population/specimens.json").read_text())
    spec = next(s for s in index["specimens"] if s["directory"] == args.specimen)
    directory = ROOT/"specimens/fx"/args.specimen/"firmware"
    build = directory/"build"
    elf_path = build/(spec["namespace"]+"_uac.elf")
    with elf_path.open("rb") as stream:
        elf = ELFFile(stream)
        device = symbol(elf, "desc_device")
        config = symbol(elf, "desc_configuration")
        hid = symbol(elf, "hid_report_desc")
        sizes = {name: struct.unpack("<I", symbol(elf, name))[0] for name in
                 ["fx_engine_state_bytes", "fx_transport_state_bytes", "fx_working_buffer_bytes"]}
        budget = struct.unpack("<8I", symbol(elf, "fx_usb_budget"))
        sections = [{"name": s.name, "bytes": s["sh_size"], "address": hex(s["sh_addr"]),
                     "type": s["sh_type"]} for s in elf.iter_sections()
                    if s["sh_flags"] & 2 and s["sh_size"]]
    assert len(device) == 18 and device[:2] == bytes([18, 1])
    assert struct.unpack_from("<H", device, 8)[0] == 0x303A
    assert struct.unpack_from("<H", device, 10)[0] == spec["pid"]
    assert device[14:17] == bytes([1, 2, 3])  # distinct manufacturer/product/serial strings
    assert config[:2] == bytes([9, 2]) and config[4] == 4
    assert struct.unpack_from("<H", config, 2)[0] == len(config)
    parsed = descriptors(config)
    interfaces = [b for _, b, _ in parsed if b[1] == 4]
    assert {(b[2], b[3]) for b in interfaces} == {(0,0),(1,0),(1,1),(2,0),(2,1),(3,0)}
    endpoints = [(b[2], b[3], struct.unpack_from("<H", b, 4)[0], b[6], itf)
                 for _, b, itf in parsed if b[1] == 5]
    assert set(endpoints) == {(1,5,196,1,(1,1)), (0x81,0x11,4,1,(1,1)),
                              (0x82,5,196,1,(2,1)), (0x83,3,64,10,(3,0))}, endpoints
    for b in interfaces:
        assert sum(ep[4] == (b[2], b[3]) for ep in endpoints) == b[4]
    iad = [b for _, b, _ in parsed if b[1] == 11]
    assert len(iad) == 1 and iad[0][2:7] == bytes([0,3,1,0,0x20])
    for itf in (1,2):
        fmt = [b for _, b, context in parsed
               if context == (itf,1) and b[1:3] == bytes([0x24,2])]
        assert fmt == [bytes([6,0x24,2,1,2,16])], fmt
        stream = [b for _, b, context in parsed
                  if context == (itf,1) and b[1:3] == bytes([0x24,1])]
        assert len(stream) == 1 and stream[0][10] == 2
        assert stream[0][6:10] == bytes([1,0,0,0])  # PCM bit
    ac_pos, ac, _ = next(x for x in parsed if x[2] == (0,0) and x[1][1:3] == bytes([0x24,1]))
    ac_end = next(pos for pos, b, _ in parsed if pos > ac_pos and b[1] == 4)
    assert struct.unpack_from("<H", ac, 3)[0] == 0x200
    assert struct.unpack_from("<H", ac, 6)[0] == ac_end - ac_pos
    feature = [b for _,b,itf in parsed if itf == (0,0) and b[1:3] == bytes([0x24,6])]
    assert len(feature) == 1 and feature[0][9:17] == bytes(8), "Only master mute/volume advertised"
    clocks = [b for _, b, _ in parsed if b[1:3] == bytes([0x24,10])]
    assert len(clocks) == 1 and clocks[0][3:6] == bytes([4,3,7])
    hid_desc = [b for _, b, _ in parsed if b[1] == 0x21]
    assert len(hid_desc) == 1 and int.from_bytes(hid_desc[0][7:9], "little") == len(hid)
    assert bytes([0x85,1]) in hid and bytes([0xB1,2]) in hid
    assert bytes([0x85,2]) in hid and bytes([0x95,40]) in hid
    assert budget == (2,4312,2156,196,196,64,48000,4), budget
    assert sizes["fx_engine_state_bytes"] < 180224
    assert sizes["fx_working_buffer_bytes"] == 384
    image = build/(spec["namespace"]+"_uac.bin")
    assert image.stat().st_size < 0x100000  # actual default app partition
    sdkconfig = (directory/"sdkconfig").read_text()
    for flag in ["CONFIG_IDF_TARGET_ESP32S3=y", "CONFIG_UAC_SAMPLE_RATE=48000",
                 "CONFIG_UAC_SPEAKER_CHANNEL_NUM=2", "CONFIG_UAC_MIC_CHANNEL_NUM=2",
                 "CONFIG_UAC_BIT_RESOLUTION=16", "CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y"]:
        assert flag in sdkconfig, flag
    assert "CONFIG_SPIRAM=y" not in sdkconfig
    record = {
        "schema": "fx-target-audit-v1", "specimen": spec["id"], "status": "PASS",
        "evidence_class": "BUILD-REPRODUCED-ELF-SYMBOLS",
        "source_commit": subprocess.check_output(["git","rev-parse","HEAD"], cwd=ROOT, text=True).strip(),
        "transport_source": index["transport_source"], "physical_usb_streaming": "NOT-RUN",
        "on_wire_descriptors": "NOT-RUN", "target_cpu_time": "NOT-RUN",
        "application": {"bytes": image.stat().st_size, "sha256": sha(image)},
        "elf_sha256": sha(elf_path), "sdkconfig_sha256": sha(directory/"sdkconfig"),
        "dependency_lock_sha256": sha(directory/"dependencies.lock"),
        "vid": "303A", "pid": f"{spec['pid']:04X}", "product": f"{spec['id']} {spec['title']}",
        "configuration_bytes": len(config), "device_hex": device.hex(), "configuration_hex": config.hex(),
        "hid_hex": hid.hex(), "endpoints": endpoints, "actual_target_state_bytes": sizes,
        "compiled_usb_budget": dict(zip(["streaming_interfaces","in_fifo_bytes","out_fifo_bytes",
                                        "in_max_packet_bytes","out_max_packet_bytes",
                                        "hid_max_packet_bytes","sample_rate","frame_bytes"], budget)),
        "elf_allocated_sections": sections,
        "endpoint_budget": "OUT EP1, IN EP1/2/3; EP0 separate; allocation is compiled, not bus admission",
        "limitations": ["No physical enumeration/duplex/deadline/latency result",
                        "No target heap high-water or PSRAM throughput measurement",
                        "Provisional component-level scheduling/lifecycle is not physically accepted"],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2)+"\n")
    print(json.dumps({"specimen":spec["id"],"status":"PASS","application_bytes":image.stat().st_size,
                      "engine_bytes":sizes["fx_engine_state_bytes"],"physical":"NOT-RUN"}))


if __name__ == "__main__":
    main()
