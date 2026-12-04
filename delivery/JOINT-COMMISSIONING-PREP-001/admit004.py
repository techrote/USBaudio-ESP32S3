"""Cold Windows admission of the exact reviewed 004 archive; offline only."""
import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path
from assemble004 import digest, namesafe, require
from commissioning_overlay import sha


def verify(root, manifest_hash, count):
    manifest = root / 'SHA256SUMS'
    require(digest(manifest) == manifest_hash, 'manifest identity')
    rows = manifest.read_text(encoding='utf-8').splitlines()
    names = [row[66:] for row in rows]
    namesafe(names + ['SHA256SUMS'])
    require(len(rows) + 1 == count, 'manifest count')
    paths = list(root.rglob('*'))
    require(not any(p.is_symlink() for p in paths), 'unexpected symlink')
    require({p.relative_to(root).as_posix() for p in paths if p.is_file()} == set(names) | {'SHA256SUMS'}, 'extraction inventory')
    for row, name in zip(rows, names):
        require(len(row) > 66 and row[64:66] == '  ' and digest(root / name) == row[:64], 'file digest: ' + name)
    return names


def extract(archive, archive_hash, manifest_hash, count, root):
    require(digest(archive) == archive_hash, 'archive identity')
    require(not root.exists(), 'extraction destination exists')
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        namesafe(names)
        require(len(names) == count and all(not i.is_dir() and stat.S_IFMT(i.external_attr >> 16) in (0, stat.S_IFREG) for i in z.infolist()), 'archive inventory/type')
        require(sha(z.read('SHA256SUMS')) == manifest_hash, 'archive manifest identity')
        root.mkdir()
        z.extractall(root)
    verify(root, manifest_hash, count)
    require(json.loads((root / 'INPUTS.json').read_bytes())['candidate'] == 'USB-AUDIO-JOINT-COMMISSIONING-004', 'wrong candidate')


def recorder_receipt(actual, expected):
    a, b = (json.loads(p.read_text(encoding='utf-8-sig')) for p in (actual, expected))
    require(a == b and a['outcome'] == 'PASS' and a['hardwareAccessed'] is False and a['packetTrace']['cases'] == 5, 'native recorder receipt mismatch')


def suite_receipt(log, minimum):
    log = log.replace('\r\n', '\n')
    match = re.search(r'^Ran (\d+) tests? in [^\n]+$', log, re.M)
    require(match and int(match.group(1)) >= minimum and log.rstrip().endswith('\nOK'), 'missing complete successful suite evidence')


def admit(archive, archive_hash, manifest_hash, count, root, evidence):
    require(sys.platform == 'win32' and sys.version_info[:3] == (3, 13, 5), 'native Windows Python 3.13.5 required')
    root, evidence = root.resolve(), evidence.resolve()
    require(root != evidence and root not in evidence.parents and evidence not in root.parents, 'separate evidence directory required')
    require(not evidence.exists(), 'evidence destination exists')
    dotnet = shutil.which('dotnet')
    require(dotnet, 'existing dotnet runtime required')
    extract(archive, archive_hash, manifest_hash, count, root)
    evidence.mkdir()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')

    def run(name, cmd, cwd):
        with (evidence / (name + '.stdout')).open('xb') as out, (evidence / (name + '.stderr')).open('xb') as err:
            p = subprocess.run(cmd, cwd=cwd, env=env, stdout=out, stderr=err, timeout=120)
        require(p.returncode == 0, name + ' failed')

    run('dotnet-runtimes', [dotnet, '--list-runtimes'], root)
    run('recorder', [dotnet, str(root / 'windows/recorder/UsbAudioCapture.dll'), '--self-check'], root / 'windows')
    require((evidence / 'recorder.stderr').stat().st_size == 0, 'recorder stderr')
    recorder_receipt(evidence / 'recorder.stdout', root / 'windows/evidence/recorder-self-check.json')
    for name, directory, pattern, minimum in [('receipt', 'tools/receipt', 'test_*.py', 6), ('session', 'tools/tts', 'test_session.py', 15)]:
        run(name, [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', directory, '-p', pattern, '-v'], root / 'speech')
        log = (evidence / (name + '.stderr')).read_text(encoding='utf-8', errors='replace')
        suite_receipt(log, minimum)
    verify(root, manifest_hash, count)
    result = dict(candidate='USB-AUDIO-JOINT-COMMISSIONING-004', archive_sha256=archive_hash, manifest_sha256=manifest_hash, files=count, native_windows='PASS', recorder='PASS', offline_speech_suites='PASS', hardwareAccessed=False, physical='HOLD', independent_review='REQUIRED')
    (evidence / 'admission.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive', type=Path)
    p.add_argument('archive_hash')
    p.add_argument('manifest_hash')
    p.add_argument('count', type=int)
    p.add_argument('root', type=Path)
    p.add_argument('evidence', type=Path)
    print(json.dumps(admit(**vars(p.parse_args())), indent=2))
