"""Restore only the observed DOS timestamps of distinct recovered Population ZIP.
Never substitutes a historical digest or modifies the original archive.
"""
import hashlib
import mmap
import shutil
import struct
import sys
import zipfile
from pathlib import Path

EXPECTED = 'ca23ab2431bd5979892a3f83df8ea101220bcfad2daaf0dea6e8c5f4d7c921c7'
MANIFEST = '753fc0d93442172346ad33168194b27d36b11db1f00a8d0ece2b4cc8584dadb7'
# Ordered central-directory runs observed in the authenticated recovered ZIP.
RUNS = ((0, 2, 4), (2, 1061, 2), (1061, 1066, 4), (1066, 1102, 0),
        (1102, 1108, 4), (1108, 1114, 2), (1114, 1120, 4))


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def restore(source, out):
    require(not out.exists(), 'output already exists')
    require(source.stat().st_size == 215520609, 'unexpected source size')
    with zipfile.ZipFile(source) as z:
        infos = z.infolist()
        pos = z.start_dir
        require(len(infos) == 1120 and len(set(z.namelist())) == 1120, 'inventory mismatch')
        require(hashlib.sha256(z.read('SHA256SUMS')).hexdigest() == MANIFEST, 'manifest mismatch')
    seconds = [s for start, stop, s in RUNS for _ in range(start, stop)]
    require(len(seconds) == len(infos), 'timestamp inventory')
    shutil.copyfile(source, out)
    try:
        with out.open('r+b') as f, mmap.mmap(f.fileno(), 0) as data:
            for info, sec in zip(infos, seconds):
                local = info.header_offset
                require(data[local:local+4] == b'PK\x03\x04' and data[pos:pos+4] == b'PK\x01\x02', 'ZIP header signature')
                n, extra, comment = struct.unpack_from('<HHH', data, pos+28)
                ln, _ = struct.unpack_from('<HH', data, local+26)
                require(n == ln and data[pos+46:pos+46+n] == data[local+30:local+30+ln], 'local/central filename mismatch')
                stamp = struct.pack('<HH', (1<<11) | (36<<5) | (sec//2), ((2026-1980)<<9) | (12<<5) | 2)
                data[local+10:local+14] = stamp
                data[pos+12:pos+16] = stamp
                pos += 46+n+extra+comment
            require(data[pos:pos+4] == b'PK\x05\x06', 'unexpected central directory terminator')
        require(sha(out) == EXPECTED, 'recovered archive SHA-256 mismatch; do not repin')
    except BaseException:
        out.unlink(missing_ok=True)
        raise
    print('Exact recovered Population ZIP:', EXPECTED)


if __name__ == '__main__':
    restore(Path(sys.argv[1]), Path(sys.argv[2]))
