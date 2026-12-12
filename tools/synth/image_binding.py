"""Strict ESP32-S3 app/ELF load-byte binding for the pinned synth build format.
No target tools required. Deliberately rejects unsupported image layouts.
"""
import hashlib
import struct


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def bind_image(elf, image):
    require(len(elf) >= 52 and elf[:7] == b'\x7fELF\x01\x01\x01', 'expected ELF32 little endian')
    _, kind, machine, version, entry, _, shoff, _, ehsize, _, _, shsize, shnum, shstr = struct.unpack_from('<16sHHIIIIIHHHHHH', elf)
    require((kind, machine, version, ehsize, shsize) == (2, 94, 1, 52, 40), 'expected Xtensa executable ELF')
    require(0 < shnum and shstr < shnum and shoff+40*shnum <= len(elf), 'invalid ELF section table')
    sections = [struct.unpack_from('<10I', elf, shoff+40*i) for i in range(shnum)]
    _, typ, _, _, offset, size, *_ = sections[shstr]
    require(typ == 3 and offset+size <= len(elf), 'invalid ELF section name table')
    names = elf[offset:offset+size]
    regions = []
    sha = hashlib.sha256(elf).digest()
    desc_count = 0
    for name_off, typ, flags, addr, offset, size, *_ in sections:
        if not (flags & 2) or not size or typ == 8:  # SHF_ALLOC, skip SHT_NOBITS
            continue
        require(typ == 1 and offset+size <= len(elf) and addr+size <= 2**32, 'unsupported allocated ELF section')
        end = names.find(b'\0', name_off)
        require(end >= name_off, 'invalid ELF section name')
        name = names[name_off:end]
        data = elf[offset:offset+size]
        if name == b'.flash.appdesc':
            require(size == 256 and data[:4] == b'\x32\x54\xcd\xab' and data[144:176] == bytes(32), 'unsupported app descriptor')
            data = data[:144]+sha+data[176:]
            desc_count += 1
        regions.append((addr, data))
    require(desc_count == 1, 'expected one app descriptor')
    regions.sort()
    require(all(a+len(d) <= b for (a,d),(b,_) in zip(regions,regions[1:])), 'overlapping allocated ELF sections')
    require(len(image) >= 24 and image[0] == 0xe9 and 0 < image[1] <= 16 and image[23] == 1, 'unsupported ESP image header')
    require(struct.unpack_from('<H',image,12)[0] == 9, 'not an ESP32-S3 application')
    require(struct.unpack_from('<I',image,4)[0] == entry, 'ELF/image entry point mismatch')
    cursor = 24
    checksum = 0xef
    segments = []
    for _ in range(image[1]):
        require(cursor+8 <= len(image), 'truncated image segment header')
        addr, size = struct.unpack_from('<II',image,cursor)
        cursor += 8
        require(size > 0 and size % 4 == 0 and cursor+size <= len(image) and addr+size <= 2**32, 'invalid image segment size')
        data = image[cursor:cursor+size]
        cursor += size
        for value in data:
            checksum ^= value
        segments.append((addr,data))
    check_at = cursor + (15-cursor%16)
    require(check_at+33 == len(image) and image[cursor:check_at] == bytes(check_at-cursor), 'unsupported image trailer or padding')
    require(image[check_at] == checksum and hashlib.sha256(image[:check_at+1]).digest() == image[check_at+1:], 'image checksum/digest mismatch')
    segments.sort()
    require(all(a+len(d) <= b for (a,d),(b,_) in zip(segments,segments[1:])), 'overlapping image segments')
    covered = [0]*len(regions)
    for addr, data in segments:
        pos = 0
        for i,(base, expected) in enumerate(regions):
            lo, hi = max(addr,base), min(addr+len(data),base+len(expected))
            if lo >= hi:
                continue
            require(lo-addr == pos, 'unmapped bytes inside image segment')
            require(data[lo-addr:hi-addr] == expected[lo-base:hi-base], f'ELF/image load bytes differ at 0x{lo:08x}')
            covered[i] += hi-lo
            pos = hi-addr
        require(pos > 0 and len(data)-pos <= 3 and data[pos:] == bytes(len(data)-pos), 'unexpected image segment tail')
    require(all(n == len(d) for n,(_,d) in zip(covered,regions)), 'image omits allocated ELF bytes')
    return {'app_load_binding':'PASS','elf_load_bytes':sum(covered),'app_segments':len(segments)}
