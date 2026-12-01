"""Offline replay of the exact joined evaluator successor; never runs recorder/device code."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan(python, node):
    p, s = 'population', 'TTS-STATUS-SEMANTICS-001'
    return [
        ('package-tests', '.', [python, '-B', '-m', 'unittest', '-v', 'test_verify_package']),
        ('population-tests', p, [python, '-B', '-m', 'unittest', '-v', 'test_normalize_trace', 'test_recorder_consistency']),
        ('counter-oracle', p, [python, '-B', 'packet_counter_oracle.py', '.']),
        ('binder', s, [python, '-B', 'bind_receipt.py', 'selftest']),
        ('semantics', s, [node, 'semantics.cjs', 'selftest']),
        ('paired-position', s, [node, 'paired-fixture.cjs']),
        ('position-oracle', s, [node, 'position-oracle-test.cjs']),
        ('position-trust', s, [node, 'position-trust-test.cjs']),
        ('recorder-interop', s, [python, '-B', 'recorder-interop-fixture.py', '../population/normalize_trace.py']),
        ('custody-tests', s, [python, '-B', '-m', 'unittest', '-v', 'test_wav_payload_witness']),
        ('multiblock', s, [python, '-B', 'multiblock-interop.py', '../population/normalize_trace.py', 'wav_payload_witness.py']),
        ('paired-custody', s, [python, '-B', 'full-paired-custody.py', '../population/normalize_trace.py']),
        ('consistency-custody', s, [python, '-B', 'joined-consistency-custody.py', '../population', '../TTS-CAPTURE-RECEIPT-001/validate.py', 'wav_payload_witness.py']),
    ]


def run_step(root, output, name, cwd, argv, timeout):
    log = output / (name + '.log')
    try:
        with log.open('xb') as f:
            result = subprocess.run(argv, cwd=root / cwd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, check=False)
        status, code = ('PASS' if result.returncode == 0 else 'FAIL'), result.returncode
    except subprocess.TimeoutExpired:
        status, code = 'TIMEOUT', None
    except OSError as exc:
        status, code = 'BLOCKED', None
        with log.open('ab') as f:
            f.write((str(exc) + '\n').encode())
    return dict(step=name, status=status, exit_code=code, log=log.name, sha256=digest(log))


def replay(root, output, manifest_sha, verifier_sha, timeout):
    root, output = root.resolve(strict=True), output.resolve()
    if output == root or root in output.parents:
        raise ValueError('output must be outside package')
    if digest(root / 'package-manifest.json') != manifest_sha or digest(root / 'verify_package.py') != verifier_sha:
        raise ValueError('external trust anchor mismatch')
    output.mkdir(parents=False, exist_ok=False)
    rows = []
    def receipt():
        result = dict(schema='usb-audio-joined-offline-replay-v1', manifest_sha256=manifest_sha,
                      verifier_sha256=verifier_sha, steps=rows, planned_suites=13,
                      outcome='OFFLINE-SUITES-PASS' if len(rows) == 16 and all(r['status'] == 'PASS' for r in rows) else 'INCOMPLETE/HOLD',
                      native_build='NOT-RUN', native_self_check='NOT-RUN', physical='HOLD')
        (output / 'receipt.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        return 0 if result['outcome'] == 'OFFLINE-SUITES-PASS' else 2
    verify = [sys.executable, '-B', 'verify_package.py', '.']
    rows.append(run_step(root, output, 'verify-original-before', '.', verify, timeout))
    if rows[-1]['status'] != 'PASS':
        return receipt()
    with tempfile.TemporaryDirectory(prefix='usb-evaluator-') as tmp:
        work = Path(tmp) / 'package'
        shutil.copytree(root, work, symlinks=True)
        if digest(work / 'package-manifest.json') != manifest_sha or digest(work / 'verify_package.py') != verifier_sha:
            raise ValueError('copied trust anchor mismatch')
        rows.append(run_step(work, output, 'verify-working-copy', '.', verify, timeout))
        if rows[-1]['status'] == 'PASS':
            for name, cwd, argv in plan(sys.executable, shutil.which('node') or 'node'):
                rows.append(run_step(work, output, name, cwd, argv, timeout))
    if digest(root / 'package-manifest.json') != manifest_sha or digest(root / 'verify_package.py') != verifier_sha:
        rows.append(dict(step='verify-original-after', status='FAIL', exit_code=None, reason='external trust anchor changed'))
    else:
        rows.append(run_step(root, output, 'verify-original-after', '.', verify, timeout))
    return receipt()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--manifest-sha256', required=True)
    p.add_argument('--verifier-sha256', required=True)
    p.add_argument('--timeout', type=int, default=180)
    a = p.parse_args()
    if not 1 <= a.timeout <= 1800:
        p.error('timeout must be 1..1800 seconds')
    try:
        return replay(a.root, a.output, a.manifest_sha256, a.verifier_sha256, a.timeout)
    except (OSError, ValueError) as exc:
        print('REFUSED/HOLD: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
