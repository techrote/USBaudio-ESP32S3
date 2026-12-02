"""Adjudicate original Windows evidence without rerunning or relabeling hosted CI."""
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile

ORIGINAL = 'eb336c0b93876afdba08a0952797bb2b8fd151bab49b24728eb37d86773bfc1b'
RETURNED = 'f7d6c4a1e5b359db0e72e9241466bfe5b4c8967500c4bac3c116cdffb8aab3e1'
HEAD = '93fe70f2f44851d2a4d6a4a8fcb8ff4901ebd028'
MANIFEST = '62225bbfad0301475adc73e9d344fac546860f0886667c37c8e59af06b32cfd8'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key: ' + key)
        result[key] = value
    return result


def read_json(data):
    def reject(value):
        raise ValueError('nonfinite JSON: ' + value)
    return json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique, parse_constant=reject)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def compare_speech(actual, expected, python_version, node_version):
    keys = {'result', 'controls', 'scope', 'physical', 'python', 'node', 'adapter_blob',
            'consistency_blob', 'helper_blob', 'witness_blob', 'results'}
    for value in (actual, expected):
        require(type(value) is dict and set(value) == keys, 'Speech schema mismatch')
        require(value['result'] == 'PASS' and type(value['controls']) is int and
                value['controls'] == 48 and value['physical'] == 'HOLD', 'Speech gate mismatch')
        require(type(value['results']) is list and len(value['results']) == 48 and
                all(type(r) is dict and r.get('result') == 'PASS' for r in value['results']),
                'Speech control inventory mismatch')
        for key in ('python', 'node'):
            require(type(value[key]) is str and re.fullmatch(r'v?\d+\.\d+\.\d+', value[key]),
                    'Invalid runtime version: ' + key)
    require(actual['python'] == python_version and actual['node'] == node_version,
            'Windows runtime inventory mismatch')
    runtime = {key: {'actual': actual[key], 'reference': expected[key]} for key in ('python', 'node')}
    require(canonical({k: v for k, v in actual.items() if k not in runtime}) ==
            canonical({k: v for k, v in expected.items() if k not in runtime}),
            'Non-runtime Speech receipt mismatch')
    return runtime


def manifest(zip_file, count):
    names = zip_file.namelist()
    require(len(names) == len(set(names)) == count + 1 and zip_file.testzip() is None,
            'Archive inventory or CRC mismatch')
    rows = {}
    for line in zip_file.read('SHA256SUMS').decode('utf-8-sig').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  (.+)', line)
        require(match is not None, 'Malformed manifest')
        digest, name = match.groups()
        require(name not in rows and name != 'SHA256SUMS', 'Duplicate manifest path')
        rows[name] = digest
    require(set(rows) == set(names) - {'SHA256SUMS'}, 'Manifest inventory mismatch')
    for name, digest in rows.items():
        require(sha(zip_file.read(name)) == digest, 'Member digest mismatch: ' + name)
    return rows


def adjudicate(original, returned):
    require(sha(original) == ORIGINAL and sha(returned) == RETURNED, 'Pinned archive mismatch')
    with ZipFile(io.BytesIO(original)) as base, ZipFile(io.BytesIO(returned)) as evidence:
        base_rows = manifest(base, 82)
        manifest(evidence, 35)
        require(sha(base.read('SHA256SUMS')) == MANIFEST, 'Original manifest anchor mismatch')
        require(evidence.read('workflow-head.txt').decode().strip() == HEAD, 'Workflow head mismatch')
        rebuilt = evidence.read('USBaudio-Windows-evaluator-001-HOLD.zip')
        with ZipFile(io.BytesIO(rebuilt)) as windows:
            require(manifest(windows, 82) == base_rows and
                    windows.read('SHA256SUMS') == base.read('SHA256SUMS'), 'Windows payload mismatch')
        extraction = read_json(evidence.read('extraction.json'))
        require(canonical(extraction) == canonical(dict(files=83, manifest_sha256=MANIFEST,
                gallery_included=False, original_zip_sha256=ORIGINAL,
                byte_identical=sha(rebuilt) == ORIGINAL, actual_zip_sha256=sha(rebuilt))),
                'Extraction receipt mismatch')
        for name in ('native-offline-status.txt', 'extraction-after-status.txt'):
            require(evidence.read(name).decode().strip() == 'PASS', name + ' not PASS')
        for name in ('assembly.stderr', 'self-check.stderr', 'speech-003.stderr', 'verify.stderr'):
            require(evidence.read(name) == b'', name + ' not empty')
        native = read_json(evidence.read('self-check.json'))
        require(canonical(native) == canonical(read_json(base.read('evidence/recorder-self-check.json')))
                and native['outcome'] == 'PASS' and native['hardwareAccessed'] is False,
                'Native receipt mismatch')
        replay = read_json(evidence.read('replay-002/receipt.json'))
        frozen = read_json(base.read('evidence/replay-receipt.json'))
        require(canonical({k: v for k, v in replay.items() if k != 'steps'}) ==
                canonical({k: v for k, v in frozen.items() if k != 'steps'}) and
                replay['outcome'] == 'OFFLINE-SUITES-PASS' and replay['planned_suites'] == 13 and
                replay['physical'] == 'HOLD', 'Replay receipt mismatch')
        require(len(replay['steps']) == len(frozen['steps']) == 16, 'Replay step count mismatch')
        for row, ref in zip(replay['steps'], frozen['steps']):
            require(canonical({k: v for k, v in row.items() if k != 'sha256'}) ==
                    canonical({k: v for k, v in ref.items() if k != 'sha256'}) and
                    row['status'] == 'PASS' and type(row['exit_code']) is int and row['exit_code'] == 0,
                    'Replay step mismatch')
            require(sha(evidence.read('replay-002/' + row['log'])) == row['sha256'], 'Replay log mismatch')
        py = evidence.read('python-version.txt').decode().strip()
        require(py.startswith('Python '), 'Invalid Python inventory')
        runtime = compare_speech(read_json(evidence.read('speech-003.json')),
                                 read_json(base.read('evidence/speech-003.json')),
                                 py.removeprefix('Python '), evidence.read('node-version.txt').decode().strip())
        return dict(outcome='OFFLINE-EVIDENCE-CONSISTENT', historical_hosted_run=46771258230,
                    historical_conclusion='failure', workflow_head=HEAD, artifact_sha256=RETURNED,
                    original_zip_sha256=ORIGINAL, windows_zip_sha256=sha(rebuilt),
                    exact_payload_files=83, returned_evidence_hashes=35, native_self_check='PASS',
                    replay_suites=13, replay_steps=16, speech_controls=48, runtime=runtime,
                    gallery_included=False, independent_acceptance='HOLD', physical='HOLD', release='HOLD')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: adjudicate.py ORIGINAL_COMPANION.zip RETURNED_ARTIFACT.zip')
    try:
        print(json.dumps(adjudicate(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes()), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit('REFUSED/HOLD: ' + str(exc))
