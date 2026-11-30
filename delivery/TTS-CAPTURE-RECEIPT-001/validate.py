#!/usr/bin/env python3
"""Offline receipt intake only; never opens USB or asserts physical PASS."""
import argparse
import hashlib
import json
import pathlib
import re
import struct
import wave

CANDIDATE = '749df2948312c275be0d911df18d62a3a3a61b3e'
PARTITION = '7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820'
PINS = {
    'TTS-01-microvox': ('80C1', 15375585996, '6fc2ba05778b17f90994a10c1b37c46dff4a01c58b02c8f97369470e9784c00b', '1e176ef2d105dff7cc8af8e94df9d7cf7a77db43ec3b2fffc6c10dd7b0b31ad0'),
    'TTS-02-lpc-speak': ('80C2', 15374352385, 'a78778e38232adc11a8f2c06e4310bd12018e84fe15e2e5ab15447decee9eb33', '2a094f4d0b109b093440ab26ed433d3ed2675cfa50a83006c5c9235aa472487a'),
    'TTS-03-neurovox': ('80C3', 15374292590, 'e071393c057250d8639dd668306d605320dac22e59c9c85123edd2fe517c6e7b', '55ff70ad013cfcb307a9b306bb1ae7d872ac6b5a2ae47c0f69bb731eb0b7e3e4'),
    'TTS-04-polyglot': ('80C4', 15375211324, 'dd8e68296cdc0a025c60e248dccff15d4632dd55d1b6e9e7852d8841f01b84d2', 'd41a8794c1de09984118b82094584f006fbd209ff9764e5a5c90bfc7d1261940'),
}
ROLES = ('enumeration', 'firmware-custody', 'cdc-transcript', 'host-capture-log', 'capture-wav')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, 'duplicate JSON key: ' + key)
        out[key] = value
    return out


def read_json(path):
    require(path.stat().st_size <= 65536, 'receipt exceeds 64 KiB')
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_object)


def identity(engine):
    pid, artifact, app, boot = PINS[engine]
    return dict(candidate=CANDIDATE, vid='303A', pid=pid, artifact=artifact,
                app_sha256=app, bootloader_sha256=boot, partition_sha256=PARTITION)


def template(engine):
    return dict(schema=1, specimen=engine, identity=identity(engine),
                board_alias='', host_os='', capture_api='', endpoint_alias='',
                observation='NOT-RUN', evidence={role: {'file': '', 'sha256': ''} for role in ROLES})


def sha_file(path):
    with path.open('rb') as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
        return h.hexdigest()


def validate(root, receipt):
    require(type(receipt.get('schema')) is int and receipt['schema'] == 1, 'schema')
    engine = receipt.get('specimen')
    require(engine in PINS, 'unknown specimen')
    require(receipt.get('identity') == identity(engine), 'incorrect firmware or USB pin')
    require(receipt.get('observation') in ('OWNER-REPORTED', 'OWNER-REPORTED-FAIL', 'OWNER-REPORTED-INCONCLUSIVE'), 'owner observation required')
    for key in ('board_alias', 'host_os', 'capture_api', 'endpoint_alias'):
        value = receipt.get(key)
        require(isinstance(value, str) and 0 < len(value.strip()) <= 256, 'missing/invalid ' + key)
    evidence = receipt.get('evidence')
    require(isinstance(evidence, dict) and set(evidence) == set(ROLES), 'evidence roles')
    root = root.resolve(strict=True)
    seen = set()
    paths = {}
    for role, entry in evidence.items():
        require(isinstance(entry, dict) and set(entry) == {'file', 'sha256'}, 'evidence fields')
        name, digest = entry['file'], entry['sha256']
        require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,119}', name) and not name.endswith('.'), 'unsafe filename')
        require(not re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\..*)?', name), 'reserved Windows name')
        require(name.casefold() not in seen, 'duplicate evidence file')
        seen.add(name.casefold())
        path = root / name
        require(path.is_file() and not path.is_symlink() and path.resolve().parent == root, 'missing or unsafe evidence file')
        require(path.stat().st_size > 0, 'empty evidence')
        require(isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest) and sha_file(path) == digest, 'evidence hash mismatch: ' + role)
        paths[role] = path
    wav = paths['capture-wav']
    peak = clips = frames = 0
    with wave.open(str(wav), 'rb') as stream:
        require((stream.getnchannels(), stream.getsampwidth(), stream.getframerate(), stream.getcomptype()) == (2, 2, 48000, 'NONE'), 'expected unprocessed stereo PCM16 48k WAV')
        declared = stream.getnframes()
        require(declared > 0, 'empty capture')
        while frames < declared:
            data = stream.readframes(min(48000, declared - frames))
            require(data and len(data) % 4 == 0, 'truncated capture')
            frames += len(data) // 4
            for (sample,) in struct.iter_unpack('<h', data):
                peak = max(peak, abs(sample))
                clips += sample in (-32768, 32767)
        require(frames == declared, 'capture frame mismatch')
    return dict(result='INTAKE-VALID', specimen=engine, observation=receipt['observation'],
                frames=frames, seconds=frames / 48000, peak_abs=peak, full_scale_samples=clips,
                physical='HOLD', independent_review='REQUIRED',
                limitations='Hashes bind submitted files, not actual USB provenance; no continuity, timing, custody or intelligibility adjudication.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('template'); p.add_argument('specimen', choices=PINS)
    p = sub.add_parser('validate'); p.add_argument('receipt', type=pathlib.Path)
    args = parser.parse_args()
    try:
        result = template(args.specimen) if args.command == 'template' else validate(args.receipt.parent, read_json(args.receipt))
        print(json.dumps(result, indent=2))
    except (ValueError, KeyError, TypeError, OSError, EOFError, wave.Error) as exc:
        parser.exit(2, 'REJECTED: ' + str(exc) + '\n')


if __name__ == '__main__':
    main()
