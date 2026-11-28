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


def symbols(path: Path, names: list[str]) -> dict[str, bytes]:
    data = path.read_bytes()
    assert data[:4] == b'\x7fELF' and data[5] == 1, 'little-endian ELF required'
    bits = data[4]
    if bits == 1:
        shoff = struct.unpack_from('<I', data, 32)[0]
        entsize, count = struct.unpack_from('<HH', data, 46)
        form, symform = '<IIIIIIIIII', '<IIIBBH'
    elif bits == 2:
        shoff = struct.unpack_from('<Q', data, 40)[0]
        entsize, count = struct.unpack_from('<HH', data, 58)
        form, symform = '<IIQQQQIIQQ', '<IBBHQQ'
    else:
        raise ValueError('unsupported ELF class')
    sections = [struct.unpack_from(form, data, shoff+i*entsize) for i in range(count)]
    found = {}
    for section in sections:
        if section[1] != 2:
            continue
        strings = sections[section[6]]
        strtab = data[strings[4]:strings[4]+strings[5]]
        for offset in range(section[4], section[4]+section[5], section[9]):
            values = struct.unpack_from(symform, data, offset)
            if bits == 1:
                name, value, size, _, _, index = values
            else:
                name, _, _, index, value, size = values
            name = strtab[name:strtab.find(b'\x00', name)].decode()
            if name not in names:
                continue
            target = sections[index]
            start = target[4] + value - target[3]
            found[name] = data[start:start+size]
    assert set(found) == set(names), f'missing symbols: {set(names)-set(found)}'
    return found


def validate(device: bytes, config: bytes, midi: bool) -> dict:
    checks = []
    def check(condition, name):
        assert condition, name
        checks.append(name)
    check(len(device)==18 and device[:2]==bytes([18,1]),'device descriptor shape')
    check(device[4:8]==bytes([0xef,2,1,64]),'IAD composite class and EP0')
    check(config[:2]==bytes([9,2]) and int.from_bytes(config[2:4],'little')==len(config),'configuration wTotalLength')
    check(config[4]==(4 if midi else 2),'number of interfaces')
    blocks, offset, interface = [], 0, None
    interfaces, eps, iads = {}, [], []
    while offset < len(config):
        size = config[offset]
        check(size>=2 and offset+size<=len(config),f'descriptor boundary {offset}')
        b = config[offset:offset+size]
        if b[1] == 4:
            interface=(b[2],b[3]); interfaces[interface]={'endpoints':b[4],'class':b[5],'subclass':b[6],'protocol':b[7],'seen':0}
        elif b[1] == 5:
            check(interface is not None,'endpoint has interface')
            interfaces[interface]['seen'] += 1
            eps.append({'interface':list(interface),'address':b[2],'attributes':b[3],'max_packet':int.from_bytes(b[4:6],'little'),'interval':b[6]})
        elif b[1] == 11:
            iads.append(list(b[2:7]))
        blocks.append((offset,interface,b))
        offset += size
    expected={(0,0),(1,0),(1,1)} | ({(2,0),(3,0)} if midi else set())
    check(set(interfaces)==expected,'exact interface/alternate allocation')
    check(all(x['endpoints']==x['seen'] for x in interfaces.values()),'per-alternate endpoint counts')
    check(interfaces[(1,0)]['endpoints']==0 and interfaces[(1,1)]['endpoints']==1,'zero-bandwidth and capture alternate')
    check(iads==([[0,2,1,0,32],[2,2,1,0,0]] if midi else [[0,2,1,0,32]]),'separate UAC2 and MIDI IAD ranges')
    check([(e['address'],e['attributes'],e['max_packet']) for e in eps]==([(0x81,0x0d,192),(2,2,64),(0x82,2,64)] if midi else [(0x81,0x0d,192)]),'endpoint direction/type/packet capacity')
    check(eps[0]['interval']==1,'capture packet every full-speed millisecond')
    ac=[(o,b) for o,itf,b in blocks if itf==(0,0) and b[1]==0x24]
    check([b[2] for _,b in ac]==[1,10,2,6,3],'clock-terminal-feature graph entities')
    header=ac[0][1]
    check(header[3:5]==bytes([0,2]) and int.from_bytes(header[6:8],'little')==sum(len(b) for _,b in ac),'UAC2 AC class length')
    clock,terminal,feature,output=[b for _,b in ac[1:]]
    check(clock[3:7]==bytes([4,5,5,0]),'fixed SOF-synchronized clock / read-only controls')
    check(terminal[3]==1 and terminal[7]==4 and terminal[8]==2 and int.from_bytes(terminal[9:13],'little')==3,'stereo input terminal and clock link')
    check(feature[3:5]==bytes([2,1]) and feature[5:17]==bytes([15,0,0,0]+[0]*8),'master-only volume and mute controls')
    check(output[3]==3 and output[7:9]==bytes([2,4]),'stream output links feature and clock')
    stream=[b for _,itf,b in blocks if itf==(1,1) and b[1]==0x24]
    check(len(stream)==2 and stream[0][3]==3 and stream[0][10]==2 and int.from_bytes(stream[0][11:15],'little')==3,'AS stereo terminal link and FL/FR map')
    check(stream[1]==bytes([6,0x24,2,1,2,16]),'Type-I PCM16 / two-byte subslot')
    if midi:
        check(interfaces[(2,0)]['protocol']==0 and interfaces[(3,0)]['subclass']==3,'MIDI 1.0 class interfaces')
        midi_cs=[b for _,itf,b in blocks if itf==(3,0) and b[1]==0x24]
        check([b[2] for b in midi_cs]==[1,2,2,3,3],'MIDI header and four jacks')
        check([b[4] for b in midi_cs[1:]]==[1,2,3,4],'unique MIDI jack IDs')
        check(midi_cs[3][6:8]==bytes([2,1]) and midi_cs[4][6:8]==bytes([1,1]),'MIDI jack source graph')
        cs_eps=[b for _,itf,b in blocks if itf==(3,0) and b[1]==0x25]
        check(cs_eps==[bytes([5,0x25,1,1,1]),bytes([5,0x25,1,1,3])],'MIDI endpoint jack associations')
    # TinyUSB 0.19 allocator screen, 7 hardware EP positions, 256 FIFO words.
    # Both slave mode and conservative DMA endpoint metadata reservation shown.
    rx=13+1+2*(64//4+1)+2*7
    tx=64//4+192//4+(64//4 if midi else 0)
    check(rx+tx+14<=256,'DWC2 FIFO conservative allocation screen')
    check(len([e for e in eps if e['address']&128])+1<=5,'IN endpoints including EP0 within S3 bound')
    return {'status':'PASS','checks':checks,'check_count':len(checks),'configuration_bytes':len(config),
            'endpoints':eps,'fifo_model':{'evidence_class':'DERIVED','rx_words':rx,'tx_words_including_ep0':tx,
            'slave_total_words':rx+tx,'dma_total_words':rx+tx+14,'available_words':256,
            'actual_register_allocation':'NOT-RUN'},'configuration_hex':config.hex(),'device_hex':device.hex(),
            'on_wire_validation':'NOT-RUN','windows_admission':'NOT-RUN'}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--elf',type=Path,required=True)
    parser.add_argument('--profile',choices=['uac','midi'],required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--source',required=True)
    parser.add_argument('--host',action='store_true')
    args=parser.parse_args()
    raw=symbols(args.elf,['desc_device','desc_configuration'])
    result=validate(raw['desc_device'],raw['desc_configuration'],args.profile=='midi')
    result.update(source_commit=args.source,elf_sha256=hashlib.sha256(args.elf.read_bytes()).hexdigest(),
                  evidence_class='HOST-COMPILED-DESCRIPTORS' if args.host else 'BUILD-REPRODUCED-TARGET-ELF',profile=args.profile)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['status','check_count','configuration_bytes','evidence_class','profile']}))

if __name__=='__main__': main()
