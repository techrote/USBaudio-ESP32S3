"""Verify the immutable joined evaluator source package; no execution/device access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

LIMIT = 2 * 1024 * 1024
SCHEMA = 'usb-audio-joined-evaluator-source-v1'
MANIFEST = 'package-manifest.json'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'duplicate JSON key: ' + key)
        result[key] = value
    return result


def regular(path):
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and not path.is_symlink()
         and not getattr(st, 'st_file_attributes', 0) & 0x400,
         'not a regular file: ' + str(path))
    need(st.st_size <= LIMIT, 'file size limit: ' + str(path))
    data = path.read_bytes()
    need(len(data) == st.st_size and len(data) <= LIMIT, 'file changed or exceeds limit')
    return data


def path_parts(name):
    parts = name.split('/')
    need(all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', p) and not p.endswith('.')
             and p.split('.')[0].upper() not in {'CON', 'PRN', 'AUX', 'NUL',
                 *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
             for p in parts), 'unsafe portable path: ' + name)
    return parts


def verify(root):
    root = Path(root).absolute()
    need(root.is_dir() and not root.is_symlink() and not getattr(root.lstat(), 'st_file_attributes', 0) & 0x400,
         'root is not an ordinary directory')
    m = json.loads(regular(root / MANIFEST), object_pairs_hook=unique)
    need(m['schema'] == SCHEMA and m['physical'] == 'HOLD' and m['native_build'] == 'NOT-RUN', 'manifest scope')
    rows = m['files']
    need(isinstance(rows, list) and 0 < len(rows) <= 128, 'manifest count')
    files, directories, folded = {}, set(), {MANIFEST.casefold(): MANIFEST}
    for row in rows:
        name = row['path']
        parts = path_parts(name)
        need(name != MANIFEST and name not in files, 'duplicate/reserved file')
        for i in range(1, len(parts) + 1):
            prefix = '/'.join(parts[:i])
            key = prefix.casefold()
            need(folded.get(key, prefix) == prefix, 'case collision: ' + prefix)
            folded[key] = prefix
            if i < len(parts):
                directories.add(prefix)
        need(type(row['bytes']) is int and 0 <= row['bytes'] <= LIMIT, 'invalid file size')
        need(re.fullmatch(r'[0-9a-f]{40}', row['blob']) and re.fullmatch(r'[0-9a-f]{64}', row['sha256']), 'invalid digest')
        files[name] = row
    need(not directories.intersection(files), 'file/directory collision')
    actual = set()
    for d, dirs, names in os.walk(root, followlinks=False):
        for name in dirs:
            p = Path(d) / name
            rel = p.relative_to(root).as_posix()
            need(rel in directories and not p.is_symlink() and not getattr(p.lstat(), 'st_file_attributes', 0) & 0x400,
                 'unexpected directory/reparse point: ' + rel)
        for name in names:
            p = Path(d) / name
            rel = p.relative_to(root).as_posix()
            need(rel == MANIFEST or rel in files, 'unexpected file: ' + rel)
            if rel == MANIFEST:
                continue
            row = files[rel]
            data = regular(p)
            blob = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
            need(len(data) == row['bytes'] and blob == row['blob'] and hashlib.sha256(data).hexdigest() == row['sha256'],
                 'content mismatch: ' + rel)
            actual.add(rel)
    need(actual == set(files), 'missing files: ' + ', '.join(sorted(set(files) - actual)))
    return {'schema': SCHEMA, 'outcome': 'SOURCE-PACKAGE-ONLY', 'files': len(actual),
            'manifest_sha256': hashlib.sha256(regular(root / MANIFEST)).hexdigest(),
            'native_build': 'NOT-RUN', 'physical': 'HOLD'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root', type=Path)
    args = ap.parse_args()
    try:
        print(json.dumps(verify(args.root), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print('REFUSED/HOLD: ' + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
