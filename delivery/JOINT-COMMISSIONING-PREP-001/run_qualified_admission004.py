#!/usr/bin/env python3
"""Launch the Windows-qualified offline 004 admission source, not its old control."""
import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

# The actual source closure from qualification commit 44ac6f6ff871.
PINS = {
    'admit004_isolated.py': 'da744472a446a069e143d558e08f70829851ca56',
    'assemble004.py': '76789d5fbf5c250231af2802d1481946399679d0',
    'commissioning_overlay.py': '3eb4dc458af139d3a9803ca98c1e3a0bd2b9dcbd',
    'test_pyserial_loopback.py': '12bc843a35b7b2c5b39eb080db982381cf431d4f',
}


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode('ascii') + data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def separate(a, b):
    return a != b and a not in b.parents and b not in a.parents


def materialize(repo, source):
    require(not source.exists() and not source.is_symlink(), 'source destination exists')
    require(source.parent.is_dir(), 'source destination parent absent')
    payload = {}
    # Read Git objects directly; do not use working-tree text or mutable refs.
    for name, pin in PINS.items():
        data = subprocess.check_output(['git', '--no-replace-objects', '-C', str(repo),
                                        'cat-file', 'blob', pin], timeout=30)
        require(blob(data) == pin, 'wrong source blob: ' + name)
        payload[name] = data
    source.mkdir()
    for name, data in payload.items():
        with (source / name).open('xb') as f:
            f.write(data)
    verify_source(source)


def verify_source(source):
    require({p.name for p in source.iterdir()} == set(PINS), 'source inventory')
    for name, pin in PINS.items():
        p = source / name
        require(p.is_file() and not p.is_symlink() and blob(p.read_bytes()) == pin,
                'changed launch source: ' + name)


def launch(repo, source, archive, archive_hash, manifest_hash, count, root, evidence):
    require(all(not p.exists() and not p.is_symlink() for p in (source, root, evidence)),
            'fresh source, extraction and evidence required')
    repo, source, archive, root, evidence = (p.resolve() for p in (repo, source, archive, root, evidence))
    require(repo.is_dir() and archive.is_file(), 'existing repository and archive required')
    require(all(separate(a, b) for a, b in ((source, repo), (source, archive), (source, root),
                                           (source, evidence), (root, evidence), (root, repo),
                                           (evidence, repo), (root, archive), (evidence, archive))),
            'source, archive, extraction, evidence and repository must be separate')
    require(not root.exists() and not evidence.exists(), 'fresh extraction and evidence required')
    require(root.parent.is_dir() and evidence.parent.is_dir(), 'destination parent absent')
    materialize(repo, source)
    # Keep sibling source imports; ignore ambient PYTHON* and user site packages.
    # The qualified entrypoint itself enforces native Windows/Python 3.13.5.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('PYTHON')}
    cmd = [sys.executable, '-E', '-s', '-B', str(source / 'admit004_isolated.py'),
           str(archive), archive_hash, manifest_hash, str(count), str(root), str(evidence),
           '--pyserial-witness', str(source / 'test_pyserial_loopback.py')]
    result = subprocess.run(cmd, cwd=source, env=env)
    verify_source(source)
    return result.returncode


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('repo', 'source', 'archive'):
        p.add_argument(name, type=Path)
    p.add_argument('archive_hash')
    p.add_argument('manifest_hash')
    p.add_argument('count', type=int)
    p.add_argument('root', type=Path)
    p.add_argument('evidence', type=Path)
    return launch(**vars(p.parse_args()))


if __name__ == '__main__':
    sys.exit(main())
