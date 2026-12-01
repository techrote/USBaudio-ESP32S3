"""Check exact joined evaluator 002 replay output; not proof of execution."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

MANIFEST = '01e0282cbb9d570dadfa88b1d4aada41ada0306087515077825a03cab38cd9cf'
VERIFIER = '8b432d6b58850524a4bc594d1da47ba0f2234fd79f240b38f30ff3e572cb3a96'
STEPS = ('verify-original-before', 'verify-working-copy', 'package-tests',
         'population-tests', 'counter-oracle', 'binder', 'semantics',
         'paired-position', 'position-oracle', 'position-trust',
         'recorder-interop', 'custody-tests', 'multiblock', 'paired-custody',
         'consistency-custody', 'verify-original-after')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key: ' + key)
        result[key] = value
    return result


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def verify(root):
    require(root.is_dir() and not root.is_symlink(), 'not a regular output directory')
    expected = {'receipt.json'} | {step + '.log' for step in STEPS}
    entries = {p.name: p for p in root.iterdir()}
    require(set(entries) == expected, 'output inventory mismatch')
    require(all(p.is_file() and not p.is_symlink() for p in entries.values()),
            'non-regular or symlink member')
    receipt = entries['receipt.json']
    require(receipt.stat().st_size <= 1024 * 1024, 'receipt too large')
    data = json.loads(receipt.read_bytes(), object_pairs_hook=unique)
    require(type(data) is dict, 'receipt object required')
    fixed = dict(schema='usb-audio-joined-offline-replay-v1', manifest_sha256=MANIFEST,
                 verifier_sha256=VERIFIER, planned_suites=13, outcome='OFFLINE-SUITES-PASS',
                 native_build='NOT-RUN', native_self_check='NOT-RUN', physical='HOLD')
    require(set(data) == set(fixed) | {'steps'}, 'receipt fields mismatch')
    for key, value in fixed.items():
        require(type(data[key]) is type(value) and data[key] == value, 'receipt mismatch: ' + key)
    rows = data['steps']
    require(type(rows) is list and len(rows) == len(STEPS), 'incomplete step sequence')
    for name, row in zip(STEPS, rows):
        require(type(row) is dict and set(row) == {'step', 'status', 'exit_code', 'log', 'sha256'},
                'step fields mismatch: ' + name)
        require(row['step'] == name and row['status'] == 'PASS' and
                type(row['exit_code']) is int and row['exit_code'] == 0 and
                row['log'] == name + '.log', 'step identity or result mismatch: ' + name)
        require(row['sha256'] == sha256(entries[name + '.log']), 'log digest mismatch: ' + name)
    return dict(outcome='RECEIPT-CONSISTENT-ONLY', steps=len(STEPS), receipt_sha256=sha256(receipt),
                native_build='NOT-RUN', native_self_check='NOT-RUN', physical='HOLD',
                limitation='No proof of execution, runner identity, log semantics, or independent acceptance.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.output), indent=2))
        return 0
    except (OSError, ValueError, RecursionError) as exc:
        print('REFUSED/HOLD: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
