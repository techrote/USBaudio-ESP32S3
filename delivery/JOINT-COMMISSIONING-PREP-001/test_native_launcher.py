"""Exercise the exact owner CLI with the already-qualified incomplete fixture."""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import zipfile
from pathlib import Path

PREFIX = 'delivery/JOINT-COMMISSIONING-PREP-001/'
PINS = {'run_qualified_admission004.py': '3226e0e2cfddda364b451271d905f25ff3059da0',
        'admit004.py': '351f880ccad99b3a46516287f5442cb59d663661',
        'admit004_isolated.py': 'da744472a446a069e143d558e08f70829851ca56',
        'assemble004.py': '76789d5fbf5c250231af2802d1481946399679d0',
        'commissioning_overlay.py': '3eb4dc458af139d3a9803ca98c1e3a0bd2b9dcbd',
        'test_pyserial_loopback.py': '12bc843a35b7b2c5b39eb080db982381cf431d4f'}
OUTER = '3ff5dfa4dfebd3edbad5f9a20ca8f824c0a19eee622260f2a60561cc52c39e82'
ARCHIVE = 'bcb1a68d925cf5b33eb39929490362e492dca0f79d49b68ae2a9a0c2b391fa32'
MANIFEST = '3535147806e5eeb8adb1f58c5c5e0ae1fa1495c372e06e288e7ecad61b24ec16'
COUNT = 16


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode('ascii') + data).hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(repo, original, out, portable=False):
    repo, original, out = (p.resolve() for p in (repo, original, out))
    native = sys.platform == 'win32' and sys.version_info[:3] == (3, 13, 5)
    require(native or (portable and sys.platform == 'linux'), 'native Windows Python 3.13.5 required')
    require(not out.exists() and repo not in out.parents, 'fresh output outside repository required')
    out.mkdir()
    sources = out/'entry source'; sources.mkdir()
    for name, expected in PINS.items():
        data = subprocess.check_output(['git', '--no-replace-objects', '-C', str(repo), 'cat-file', 'blob', 'HEAD:'+PREFIX+name])
        require(blob(data) == expected, 'wrong source: '+name)
        (sources/name).write_bytes(data)
    raw = original.read_bytes()
    require(sha(raw) == OUTER, 'wrong original artifact')
    with zipfile.ZipFile(original) as z:
        require(z.testzip() is None, 'original artifact CRC')
        archive = out/'incomplete evaluator.zip'
        data = z.read('recorder-boundary-fixture.zip')
        require(sha(data) == ARCHIVE, 'wrong original fixture')
        archive.write_bytes(data)
        expected_recorder = json.loads(z.read('native evidence/recorder.stdout').decode('utf-8-sig'))
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None and len(z.namelist()) == COUNT, 'fixture CRC/inventory')
        expected_files = {n:sha(z.read(n)) for n in z.namelist()}
        require(expected_files['SHA256SUMS'] == MANIFEST, 'wrong fixture manifest')
    ambient = out/'ambient python'; ambient.mkdir()
    (ambient/'argparse.py').write_text('raise SystemExit(0)\n', encoding='utf-8')
    env = dict(os.environ, PYTHONPATH=str(ambient), PYTHONOPTIMIZE='1')
    def paths(label):
        return out/(label+' sources'), out/(label+' extraction'), out/(label+' evidence')
    def capture(label, cmd):
        p = subprocess.run(cmd, env=env, capture_output=True, timeout=180)
        (out/(label+'.stdout')).write_bytes(p.stdout)
        (out/(label+'.stderr')).write_bytes(p.stderr)
        return p
    _, root, evidence = paths('original')
    old = capture('original', [sys.executable, '-B', str(sources/'admit004.py'), str(archive), ARCHIVE, MANIFEST, str(COUNT), str(root), str(evidence), '--pyserial-witness', str(sources/'test_pyserial_loopback.py')])
    require(old.returncode == 0 and not old.stdout and not old.stderr and not root.exists() and not evidence.exists(), 'original false-success control not reproduced')
    result = {'platform': platform.platform(), 'python': sys.version, 'candidate': subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'], text=True).strip(), 'source_pins': PINS, 'original_false_success': True, 'cases': {}}
    for label, digest in [('wrong archive', '0'*64), ('incomplete fixture', ARCHIVE)]:
        src, root, evidence = paths(label)
        child = capture(label, [sys.executable, '-I', '-B', str(sources/'run_qualified_admission004.py'), str(repo), str(src), str(archive), digest, MANIFEST, str(COUNT), str(root), str(evidence)])
        require(child.returncode != 0, 'false admission: '+label)
        require({p.name:blob(p.read_bytes()) for p in src.iterdir()} == {k:v for k,v in PINS.items() if k not in ('admit004.py','run_qualified_admission004.py')}, 'exact launcher materialization: '+label)
        if not native:
            require(b'native Windows Python 3.13.5 required' in child.stderr and not root.exists() and not evidence.exists(), 'portable platform refusal')
            outcome = 'PLATFORM_REFUSED'
        elif label == 'wrong archive':
            require(b'archive identity' in child.stderr and not root.exists() and not evidence.exists(), 'wrong digest was not refused before extraction')
            outcome = 'ARCHIVE_REFUSED'
        else:
            require(b'receipt failed' in child.stderr, 'expected missing receipt gate')
            require((evidence/'recorder.stderr').stat().st_size == 0, 'recorder stderr')
            require(json.loads((evidence/'recorder.stdout').read_text(encoding='utf-8-sig')) == expected_recorder and expected_recorder['hardwareAccessed'] is False, 'actual recorder differs')
            require(b'tools/receipt' in (evidence/'receipt.stderr').read_bytes(), 'wrong missing receipt reason')
            require(not (evidence/'admission.json').exists() and not (evidence/'session.stdout').exists(), 'incomplete fixture admitted')
            actual = {p.relative_to(root).as_posix():sha(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
            require(actual == expected_files, 'post-execution extraction integrity')
            outcome = 'NATIVE_RECORDER_PASS_RECEIPT_REFUSED'
        result['cases'][label] = {'returncode': child.returncode, 'outcome': outcome, 'source_files': 4}
    require(sha(archive.read_bytes()) == ARCHIVE, 'archive changed')
    require({p.name:blob(p.read_bytes()) for p in sources.iterdir()} == PINS, 'outer source changed')
    result.update(archive_sha256=ARCHIVE, manifest_sha256=MANIFEST, final_admission='NOT-RUN', hardwareAccessed=False)
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', type=Path)
    parser.add_argument('original', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--portable', action='store_true')
    run(**vars(parser.parse_args()))
