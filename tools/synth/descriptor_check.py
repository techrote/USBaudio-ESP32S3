#!/usr/bin/env python3
"""Validate descriptor bytes extracted from the actual linked target ELF.

No third-party ELF package is required. Host object extraction is also supported
and is labelled HOST-COMPILED; it is never substituted for target ELF evidence.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import struct
from pathlib import Path


def require(condition, name):
    """Validation remains active under python -O; assertions are not a gate."""
    if not condition:
        raise ValueError(name)


def elf_machine(path: Path) -> int:
    data = path.read_bytes()
    require(len(data) >= 20 and data[:4] == b'\x7fELF' and data[5] == 1,
            'little-endian ELF header required')
    return struct.unpack_from('<H', data, 18)[0]


def require_target_elf(path: Path):
    data = path.read_bytes()
    require(elf_machine(path) == 94, 'target evidence requires Xtensa ELF')
    require(data[4] == 1 and struct.unpack_from('<H', data, 16)[0] == 2,
            'target evidence requires a linked ELF32 executable, not a host or relocatable object')


def symbols(path: Path, names: list[str]) -> dict[str, bytes]:
    data = path.read_bytes()
    require(len(data) >= 16 and data[:4] == b'\x7fELF' and data[5:7] == b'\x01\x01',
            'little-endian ELF version 1 required')
    bits = data[4]
    if bits == 1:
        require(len(data) >= 52, 'complete ELF32 header required')
        shoff = struct.unpack_from('<I', data, 32)[0]
        entsize, count = struct.unpack_from('<HH', data, 46)
        form, symform = '<IIIIIIIIII', '<IIIBBH'
    elif bits == 2:
        require(len(data) >= 64, 'complete ELF64 header required')
        shoff = struct.unpack_from('<Q', data, 40)[0]
        entsize, count = struct.unpack_from('<HH', data, 58)
        form, symform = '<IIQQQQIIQQ', '<IBBHQQ'
    else:
        raise ValueError('unsupported ELF class')
    require(entsize == struct.calcsize(form) and count > 0,
            'ordinary ELF section table required')
    require(shoff + count * entsize <= len(data), 'ELF section table bounds')
    sections = [struct.unpack_from(form, data, shoff+i*entsize) for i in range(count)]
    found = {}
    for section in sections:
        if section[1] != 2:
            continue
        require(section[6] < count, 'ELF symbol string-table link')
        strings = sections[section[6]]
        require(strings[1] == 3 and strings[4] + strings[5] <= len(data),
                'ELF string-table bounds and type')
        strtab = data[strings[4]:strings[4]+strings[5]]
        require(section[9] == struct.calcsize(symform) and section[5] % section[9] == 0,
                'ELF symbol entry size')
        require(section[4] + section[5] <= len(data), 'ELF symbol-table bounds')
        for offset in range(section[4], section[4]+section[5], section[9]):
            values = struct.unpack_from(symform, data, offset)
            if bits == 1:
                name, value, size, _, _, index = values
            else:
                name, _, _, index, value, size = values
            require(name < len(strtab), 'ELF symbol-name bounds')
            end = strtab.find(b'\x00', name)
            require(end >= name, 'ELF symbol-name terminator')
            name = strtab[name:end].decode('utf-8', errors='strict')
            if name not in names:
                continue
            require(name not in found, f'ambiguous duplicate ELF symbol: {name}')
            require(0 < index < count, f'defined descriptor symbol: {name}')
            target = sections[index]
            require(target[1] != 8 and value >= target[3] and
                    value - target[3] + size <= target[5],
                    f'descriptor symbol section bounds: {name}')
            start = target[4] + value - target[3]
            require(start + size <= len(data), f'descriptor symbol file bounds: {name}')
            found[name] = data[start:start+size]
    require(set(found) == set(names), f'missing symbols: {set(names)-set(found)}')
    return found


def validate(device: bytes, config: bytes, midi: bool) -> dict:
    """Qualify exactly the population's two known profiles, not arbitrary UAC.

    Every standard/interface/class field that determines host binding, PCM
    interpretation, entity links or MIDI jack routing is checked. This remains
    compiled-byte evidence; physical enumeration and FIFO registers are separate.
    """
    checks = []
    def check(condition, name):
        require(condition, name)
        checks.append(name)
    check(len(device) == 18 and device[:2] == bytes([18, 1]), 'device descriptor shape')
    check(device[2:4] == bytes([0, 2]), 'USB 2.0 device version')
    check(device[4:8] == bytes([0xef, 2, 1, 64]), 'IAD composite class and EP0')
    check(device[8:10] == bytes([0x3a, 0x30]), 'experimental Espressif VID')
    pid = int.from_bytes(device[10:12], 'little')
    check(pid in range(0x80b1, 0x80b7) if midi else pid in range(0x80a1, 0x80a7),
          'population PID allocated to selected profile')
    check(device[12:18] == bytes([0, 1, 1, 2, 3, 1]),
          'device revision, string indices and one configuration')
    check(len(config) >= 9 and config[:2] == bytes([9, 2]) and
          int.from_bytes(config[2:4], 'little') == len(config), 'configuration wTotalLength')
    check(len(config) == (245 if midi else 145), 'exact known-profile descriptor length')
    check(config[4] == (4 if midi else 2), 'number of interfaces')
    check(config[5:9] == bytes([1, 0, 0x80, 50]),
          'configuration value, bus power attributes and 100 mA request')
    blocks, offset, interface = [], 0, None
    interfaces, eps, iads, interface_order = {}, [], [], []
    while offset < len(config):
        size = config[offset]
        check(size >= 2 and offset+size <= len(config), f'descriptor boundary {offset}')
        b = config[offset:offset+size]
        check(b[1] in (2, 4, 5, 11, 0x24, 0x25), f'known descriptor type at {offset}')
        if b[1] == 2:
            check(offset == 0 and size == 9, 'one configuration descriptor at start')
        elif b[1] == 4:
            check(size == 9, f'standard interface length at {offset}')
            interface = (b[2], b[3])
            check(interface not in interfaces, 'unique interface/alternate descriptor')
            interface_order.append(interface)
            interfaces[interface] = {'endpoints': b[4], 'class': b[5], 'subclass': b[6],
                                     'protocol': b[7], 'string': b[8], 'seen': 0}
        elif b[1] == 5:
            check(interface in ((1, 1), (3, 0)) and size == (7 if interface == (1, 1) else 9),
                  'endpoint parent and standard descriptor length')
            interfaces[interface]['seen'] += 1
            if size == 9:
                check(b[7:9] == bytes([0, 0]), 'MIDI unused refresh/synchronization fields')
            eps.append({'interface': list(interface), 'address': b[2], 'attributes': b[3],
                        'max_packet': int.from_bytes(b[4:6], 'little'), 'interval': b[6]})
        elif b[1] == 11:
            check(size == 8, 'IAD descriptor length')
            iads.append(list(b[2:8]))
        else:
            check(interface is not None and size >= 3, 'class descriptor parent and subtype')
        blocks.append((offset, interface, b))
        offset += size
    signature = [(b[1], b[2] if b[1] in (0x24, 0x25) else None) for _, _, b in blocks]
    expected_signature = [(2, None), (11, None), (4, None), (0x24, 1), (0x24, 10),
                          (0x24, 2), (0x24, 6), (0x24, 3), (4, None), (4, None),
                          (0x24, 1), (0x24, 2), (5, None), (0x25, 1)]
    if midi:
        expected_signature += [(11, None), (4, None), (0x24, 1), (4, None), (0x24, 1),
                               (0x24, 2), (0x24, 2), (0x24, 3), (0x24, 3),
                               (5, None), (0x25, 1), (5, None), (0x25, 1)]
    check(signature == expected_signature,
          'descriptor order and class endpoint adjacency for the known profile')
    expected = [(0, 0), (1, 0), (1, 1)] + ([(2, 0), (3, 0)] if midi else [])
    check(interface_order == expected, 'exact interface/alternate order')
    expected_class = {(0, 0): (1, 1, 32, 4), (1, 0): (1, 2, 32, 5),
                      (1, 1): (1, 2, 32, 5), (2, 0): (1, 1, 0, 6), (3, 0): (1, 3, 0, 0)}
    for interface, properties in interfaces.items():
        actual = tuple(properties[k] for k in ('class', 'subclass', 'protocol', 'string'))
        check(actual == expected_class[interface], f'host binding class/protocol for {interface}')
    check(all(x['endpoints'] == x['seen'] for x in interfaces.values()), 'per-alternate endpoint counts')
    check(interfaces[(0, 0)]['endpoints'] == interfaces[(1, 0)]['endpoints'] == 0 and
          interfaces[(1, 1)]['endpoints'] == 1, 'AC, zero-bandwidth and capture endpoint counts')
    check(iads == ([[0, 2, 1, 0, 32, 4], [2, 2, 1, 0, 0, 6]] if midi else [[0, 2, 1, 0, 32, 4]]),
          'separate UAC2 and MIDI IAD ranges')
    expected_ep = [(0x81, 0x0d, 192, 1)] + ([(2, 2, 64, 0), (0x82, 2, 64, 0)] if midi else [])
    check([(e['address'], e['attributes'], e['max_packet'], e['interval']) for e in eps] == expected_ep,
          'endpoint direction/type/packet capacity and cadence')
    ac = [b for _, itf, b in blocks if itf == (0, 0) and b[1] == 0x24]
    check([len(b) for b in ac] == [9, 8, 17, 18, 12] and
          [b[2] for b in ac] == [1, 10, 2, 6, 3], 'clock-terminal-feature graph entity shapes')
    header, clock, terminal, feature, output = ac
    check(header[3:6] == bytes([0, 2, 0xff]) and header[8] == 0 and
          int.from_bytes(header[6:8], 'little') == sum(len(b) for b in ac),
          'UAC2 AC version, category, controls and class length')
    check(clock == bytes([8, 0x24, 10, 4, 5, 5, 0, 0]),
          'fixed SOF-synchronized clock / read-only controls')
    check(terminal == bytes([17, 0x24, 2, 1, 1, 2, 0, 4, 2, 3, 0, 0, 0, 0, 0, 0, 0]),
          'stereo generic-microphone input terminal and clock link')
    check(feature == bytes([18, 0x24, 6, 2, 1, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]),
          'master-only volume/mute feature controls and source')
    check(output == bytes([12, 0x24, 3, 3, 1, 1, 0, 2, 4, 0, 0, 0]),
          'USB-streaming output terminal links feature and clock')
    check(not any(itf == (1, 0) and b[1] in (0x24, 0x25) for _, itf, b in blocks),
          'zero-bandwidth alternate has no stream class descriptors')
    stream = [b for _, itf, b in blocks if itf == (1, 1) and b[1] == 0x24]
    check(stream == [bytes([16, 0x24, 1, 3, 0, 1, 1, 0, 0, 0, 2, 3, 0, 0, 0, 0]),
                     bytes([6, 0x24, 2, 1, 2, 16])],
          'Type-I PCM, stereo terminal/FL-FR link, PCM16 and two-byte subslot')
    audio_cs_eps = [b for _, itf, b in blocks if itf == (1, 1) and b[1] == 0x25]
    check(audio_cs_eps == [bytes([8, 0x25, 1, 0, 0, 0, 0, 0])],
          'one UAC class-specific isochronous data endpoint descriptor')
    check(not any(itf == (0, 0) and b[1] == 0x25 for _, itf, b in blocks),
          'no spurious AC endpoint class descriptors')
    if midi:
        check(interfaces[(2, 0)]['endpoints'] == 0 and interfaces[(3, 0)]['endpoints'] == 2,
              'MIDI AC and streaming endpoint counts')
        midi_ac = [b for _, itf, b in blocks if itf == (2, 0) and b[1] == 0x24]
        check(midi_ac == [bytes([9, 0x24, 1, 0, 1, 9, 0, 1, 3])],
              'MIDI Audio 1.0 control header and associated streaming interface')
        check(not any(itf == (2, 0) and b[1] == 0x25 for _, itf, b in blocks),
              'no spurious MIDI AC endpoint class descriptors')
        midi_cs = [b for _, itf, b in blocks if itf == (3, 0) and b[1] == 0x24]
        check([len(b) for b in midi_cs] == [7, 6, 6, 9, 9] and
              [b[2] for b in midi_cs] == [1, 2, 2, 3, 3], 'MIDI header and four jack shapes')
        midi_total = sum(len(b) for _, itf, b in blocks if itf == (3, 0) and b[1] in (0x24, 5, 0x25))
        check(midi_cs[0][3:5] == bytes([0, 1]) and
              int.from_bytes(midi_cs[0][5:7], 'little') == midi_total, 'MIDI 1.0 streaming version and total length')
        check(midi_cs[1:] == [bytes([6, 0x24, 2, 1, 1, 0]), bytes([6, 0x24, 2, 2, 2, 0]),
                              bytes([9, 0x24, 3, 1, 3, 1, 2, 1, 0]), bytes([9, 0x24, 3, 2, 4, 1, 1, 1, 0])],
              'MIDI embedded/external jack types, unique IDs, pins and source graph')
        cs_eps = [b for _, itf, b in blocks if itf == (3, 0) and b[1] == 0x25]
        check(cs_eps == [bytes([5, 0x25, 1, 1, 1]), bytes([5, 0x25, 1, 1, 3])],
              'MIDI endpoint jack associations')
    # TinyUSB 0.19 allocator screen, 7 hardware EP positions, 256 FIFO words.
    # Both slave mode and conservative DMA endpoint metadata reservation shown.
    rx = 13+1+2*(64//4+1)+2*7
    tx = 64//4+192//4+(64//4 if midi else 0)
    check(rx+tx+14 <= 256, 'DWC2 FIFO conservative allocation screen')
    check(len([e for e in eps if e['address'] & 128])+1 <= 5, 'IN endpoints including EP0 within S3 bound')
    return {'status': 'PASS', 'checks': checks, 'check_count': len(checks), 'configuration_bytes': len(config),
            'endpoints': eps, 'fifo_model': {'evidence_class': 'DERIVED', 'rx_words': rx, 'tx_words_including_ep0': tx,
            'slave_total_words': rx+tx, 'dma_total_words': rx+tx+14, 'available_words': 256,
            'actual_register_allocation': 'NOT-RUN'}, 'configuration_hex': config.hex(), 'device_hex': device.hex(),
            'on_wire_validation': 'NOT-RUN', 'windows_admission': 'NOT-RUN'}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--elf',type=Path,required=True)
    parser.add_argument('--profile',choices=['uac','midi'],required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--source',required=True)
    parser.add_argument('--host',action='store_true')
    args=parser.parse_args()
    if not args.host:
        require_target_elf(args.elf)
    raw=symbols(args.elf,['desc_device','desc_configuration'])
    result=validate(raw['desc_device'],raw['desc_configuration'],args.profile=='midi')
    result.update(source_commit=args.source,elf_sha256=hashlib.sha256(args.elf.read_bytes()).hexdigest(),
                  evidence_class='HOST-COMPILED-DESCRIPTORS' if args.host else 'BUILD-REPRODUCED-TARGET-ELF',profile=args.profile)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['status','check_count','configuration_bytes','evidence_class','profile']}))

if __name__=='__main__': main()
