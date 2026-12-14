"""Exercise the real 004 native recorder boundary, never full 004 admission."""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ARTIFACT = '0c34f457dd1fbadf53246a061232f4327b7f0a2f8d7bfbd4aa78eb89678672e1'
SOURCE = 'ea93e190af561bb8da392eec797ddfd7b70a2ed4'
WORKFLOW = '7465ba9b2385052c6ee8477da8e289460b2c1f01'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fixture(artifact, archive):
    raw = artifact.read_bytes()
    require(sha(raw) == ARTIFACT, 'original recorder artifact identity')
    with zipfile.ZipFile(artifact) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, 'original ZIP integrity')
        members = {n: z.read(n) for n in names}
    sums = {}
    for row in members['SHA256SUMS'].decode('utf-8-sig').splitlines():
        h, name = row.split(maxsplit=1)
        name = name.lstrip('*').removeprefix('./')
        require(name not in sums and len(h) == 64, 'original manifest row')
        sums[name] = h
    require(set(sums) == set(members) - {'SHA256SUMS'}, 'original manifest coverage')
    require(all(sha(members[n]) == h for n, h in sums.items()), 'original member digest')
    require(members['source-commit.txt'].decode().strip() == SOURCE and
            members['workflow-head.txt'].decode().strip() == WORKFLOW, 'recorder source identity')
    receipt = json.loads(members['receipt.json'])
    selfcheck = json.loads(members['self-check.json'])
    require(receipt['outcome'] == 'PASS' and receipt['hardwareAccessed'] is False and
            receipt['physical'] == 'HOLD' and selfcheck['outcome'] == 'PASS' and
            selfcheck['hardwareAccessed'] is False and selfcheck['packetTrace']['cases'] == 5 and
            not members['self-check.stderr'], 'original offline recorder receipt')
    files = {'windows/recorder/' + n.removeprefix('native-build/'): b
             for n, b in members.items() if n.startswith('native-build/')}
    require(len(files) == 12 and sha(files['windows/recorder/NAudio.Core.dll']) ==
            'fcf493fc47a2f478a65303886b975fbdbf714cbb1f2d79f7fce97e4bb16b01a8', 'native payload identity')
    files['windows/evidence/recorder-self-check.json'] = members['self-check.json']
    files['INPUTS.json'] = b'{"candidate":"USB-AUDIO-JOINT-COMMISSIONING-004","fixture":"recorder-boundary-only"}\n'
    # Deliberately omit actual speech suites: admission MUST refuse after recorder.
    files['speech/FIXTURE-NOT-AN-EVALUATOR.txt'] = b'No speech suite or donor.\n'
    manifest = ''.join(f'{sha(b)}  {n}\n' for n, b in sorted(files.items())).encode()
    files['SHA256SUMS'] = manifest
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_STORED) as z:
        for n, b in sorted(files.items()):
            info = zipfile.ZipInfo(n, (2026, 12, 14, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, b)
    return dict(archive_sha256=sha(archive.read_bytes()), manifest_sha256=sha(manifest),
                files=len(files), native_files=12, original_members=len(members))


def execute(artifact, out, prepare_only=False):
    out = out.resolve()
    out.mkdir()
    archive = out / 'recorder-boundary-fixture.zip'
    pins = fixture(artifact, archive)
    (out / 'fixture.json').write_text(json.dumps(pins, indent=2)+'\n', encoding='utf-8')
    if prepare_only:
        return pins
    import admit004 as a
    require(sys.platform == 'win32', 'native Windows required')
    root, evidence = out / 'cold extraction', out / 'native evidence'
    try:
        a.admit(archive, pins['archive_sha256'], pins['manifest_sha256'], pins['files'], root,
                evidence, Path(a.__file__).with_name('test_pyserial_loopback.py'))
    except ValueError as e:
        require(str(e) == 'receipt failed', 'unexpected admission refusal: ' + str(e))
    else:
        raise RuntimeError('incomplete fixture admitted')
    require(not (evidence / 'admission.json').exists(), 'false admission receipt')
    require((evidence / 'recorder.stderr').stat().st_size == 0, 'recorder stderr')
    a.recorder_receipt(evidence / 'recorder.stdout', root / 'windows/evidence/recorder-self-check.json')
    a.verify(root, pins['manifest_sha256'], pins['files'])
    result = dict(pins, recorder_boundary='PASS', omitted_speech_gate='REFUSED',
                  final_admission='NOT-RUN', hardwareAccessed=False)
    (out / 'result.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('artifact', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--prepare-only', action='store_true')
    print(json.dumps(execute(**vars(p.parse_args())), indent=2))
