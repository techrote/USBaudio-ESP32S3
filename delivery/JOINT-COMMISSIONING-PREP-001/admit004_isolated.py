"""Cold Windows admission of the exact reviewed 004 archive; offline only."""
import argparse
import hashlib
import math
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


# Exact corrected controller and witness qualified by run 49236428824.
CDC_CONTROLLER = '1291fea2b2787e96c24317fc0d4f2c3399b08bf8'
CDC_TESTS = '33923607f81bad5d43a28f361e385148306509a0'
CDC_WITNESS = '12bc843a35b7b2c5b39eb080db982381cf431d4f'
CDC_CASES = ('timely', 'late_newline', 'no_reply', 'trickle')


def git_blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode('ascii') + data).hexdigest()


# Execute the exact checked bytes, not a checkout module or a .pyc. The
# witness imports tts_serial by name; preload only the authenticated extracted
# module and verify that the witness bound those classes before calling main.
CDC_BOOTSTRAP = r"""
import hashlib, pathlib, sys, types
if not __debug__:
    raise RuntimeError('witness assertions disabled')
def checked(path, pin):
    data = path.read_bytes()
    if hashlib.sha1(f'blob {len(data)}\0'.encode('ascii') + data).hexdigest() != pin:
        raise RuntimeError('changed witness input: ' + str(path))
    return data
controller, witness = map(pathlib.Path, sys.argv[1:3])
source = checked(controller, sys.argv[3])
script = checked(witness, sys.argv[4])
module = types.ModuleType('tts_serial')
module.__file__ = str(controller)
sys.modules['tts_serial'] = module
exec(compile(source, str(controller), 'exec'), module.__dict__)
ns = {'__file__': str(witness), '__name__': '_cold_cdc_witness'}
exec(compile(script, str(witness), 'exec'), ns)
if (sys.modules.get('tts_serial') is not module or
    ns.get('Controller') is not module.Controller or
    ns.get('SessionLost') is not module.SessionLost):
    raise RuntimeError('wrong extracted controller import')
ns['main']()
"""


def socket_receipt(path):
    r = json.loads(path.read_text(encoding='utf-8'))
    require(isinstance(r, dict) and r.get('status') == 'PASS' and
            isinstance(r.get('platform'), str) and r['platform'].startswith('Windows-') and
            isinstance(r.get('python'), str) and r['python'].startswith('3.13.5 ') and
            r.get('pyserial') == '3.5' and r.get('backend') == 'socket://127.0.0.1' and
            r.get('hardwareAccessed') is False, 'CDC socket runtime evidence')
    rows = r.get('results')
    require(isinstance(rows, list) and len(rows) == len(CDC_CASES) and
            all(isinstance(row, dict) for row in rows) and
            tuple(row.get('case') for row in rows) == CDC_CASES, 'CDC socket case inventory')
    for row in rows:
        timely = row['case'] == 'timely'
        elapsed = row.get('elapsed_seconds')
        require(type(elapsed) in (int, float) and math.isfinite(elapsed) and
                (0 <= elapsed < 1.5 if timely else 0.8 <= elapsed <= 1.8) and
                row.get('outcome') == ('PASS' if timely else 'SESSION_LOST') and
                row.get('original_timeout_restored') is True and
                row.get('original_write_timeout_restored') is True and
                type(row.get('commands_received')) is int and row['commands_received'] == 1,
                'CDC socket case evidence: ' + row['case'])
    return r


def packaged_cdc_witness(root, evidence, witness):
    require(sys.platform == 'win32' and sys.version_info[:3] == (3, 13, 5),
            'native Windows Python 3.13.5 required')
    root, evidence = root.resolve(), evidence.resolve()
    require(root != evidence and root not in evidence.parents and evidence not in root.parents,
            'separate evidence directory required')
    require(evidence.is_dir(), 'existing evidence directory required')
    require(root not in witness.resolve().parents, 'external CDC witness required')
    controller = root / 'speech/tools/tts/tts_serial.py'
    tests = controller.with_name('test_session.py')
    for path, pin in ((controller, CDC_CONTROLLER), (tests, CDC_TESTS), (witness, CDC_WITNESS)):
        require(path.is_file() and not path.is_symlink() and git_blob(path.read_bytes()) == pin,
                'wrong CDC source: ' + str(path))
    retained = evidence / 'pyserial-witness.py'
    with retained.open('xb') as f:
        f.write(witness.read_bytes())
    stdout, stderr = evidence / 'pyserial.stdout', evidence / 'pyserial.stderr'
    with stdout.open('xb') as out, stderr.open('xb') as err:
        child = subprocess.run([sys.executable, '-I', '-B', '-c', CDC_BOOTSTRAP,
                                str(controller), str(retained), CDC_CONTROLLER, CDC_WITNESS],
                               cwd=evidence, stdout=out, stderr=err, timeout=120)
    require(child.returncode == 0 and stderr.stat().st_size == 0, 'CDC socket witness failed')
    return socket_receipt(stdout)


def admit(archive, archive_hash, manifest_hash, count, root, evidence, pyserial_witness=None):
    require(sys.platform == 'win32' and sys.version_info[:3] == (3, 13, 5), 'native Windows Python 3.13.5 required')
    root, evidence = root.resolve(), evidence.resolve()
    require(root != evidence and root not in evidence.parents and evidence not in root.parents, 'separate evidence directory required')
    require(not evidence.exists(), 'evidence destination exists')
    require(pyserial_witness is not None, 'exact PySerial witness required')
    dotnet = shutil.which('dotnet')
    require(dotnet, 'existing dotnet runtime required')
    extract(archive, archive_hash, manifest_hash, count, root)
    evidence.mkdir()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')

    def run(name, cmd, cwd, child_env=env):
        with (evidence / (name + '.stdout')).open('xb') as out, (evidence / (name + '.stderr')).open('xb') as err:
            p = subprocess.run(cmd, cwd=cwd, env=child_env, stdout=out, stderr=err, timeout=120)
        require(p.returncode == 0, name + ' failed')

    run('dotnet-runtimes', [dotnet, '--list-runtimes'], root)
    run('recorder', [dotnet, str(root / 'windows/recorder/UsbAudioCapture.dll'), '--self-check'], root / 'windows')
    require((evidence / 'recorder.stderr').stat().st_size == 0, 'recorder stderr')
    recorder_receipt(evidence / 'recorder.stdout', root / 'windows/evidence/recorder-self-check.json')
    # Do not let the owner shell redirect unittest or its child processes.
    suite_env = {k: v for k, v in env.items() if not k.upper().startswith('PYTHON')}
    suite_env['PYTHONDONTWRITEBYTECODE'] = '1'
    for name, directory, pattern, minimum in [('receipt', 'tools/receipt', 'test_*.py', 10), ('session', 'tools/tts', 'test_session.py', 26)]:
        run(name, [sys.executable, '-I', '-B', '-m', 'unittest', 'discover', '-s', directory, '-p', pattern, '-v'], root / 'speech', suite_env)
        log = (evidence / (name + '.stderr')).read_text(encoding='utf-8', errors='replace')
        suite_receipt(log, minimum)
    packaged_cdc_witness(root, evidence, pyserial_witness)
    verify(root, manifest_hash, count)
    result = dict(candidate='USB-AUDIO-JOINT-COMMISSIONING-004', archive_sha256=archive_hash, manifest_sha256=manifest_hash, files=count, native_windows='PASS', recorder='PASS', offline_speech_suites='PASS', pyserial_socket='PASS', hardwareAccessed=False, physical='HOLD', independent_review='REQUIRED')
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
    p.add_argument('--pyserial-witness', type=Path, required=True)
    print(json.dumps(admit(**vars(p.parse_args())), indent=2))
