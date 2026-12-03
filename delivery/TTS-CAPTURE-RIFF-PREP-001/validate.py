#!/usr/bin/env python3
"""Offline receipt intake only; never opens USB or asserts physical PASS."""
import argparse
import hashlib
import json
import pathlib
import re
import struct
import wave

PARTITION = '7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820'
PINS = {
    'TTS-01-microvox': ('80C1', 15375585996, '6fc2ba05778b17f90994a10c1b37c46dff4a01c58b02c8f97369470e9784c00b', '1e176ef2d105dff7cc8af8e94df9d7cf7a77db43ec3b2fffc6c10dd7b0b31ad0', '749df2948312c275be0d911df18d62a3a3a61b3e', 'beb2ec2848fc8a38d6114e6a23272c74b08365f1', '59b020bdee454a5f815b3568a72ddb40b1033b91'),
    'TTS-02-lpc-speak': ('80C2', 15374352385, 'a78778e38232adc11a8f2c06e4310bd12018e84fe15e2e5ab15447decee9eb33', '2a094f4d0b109b093440ab26ed433d3ed2675cfa50a83006c5c9235aa472487a', '749df2948312c275be0d911df18d62a3a3a61b3e', 'beb2ec2848fc8a38d6114e6a23272c74b08365f1', '9b715a0a6651aa02597f48a5905b78ba69b8833f'),
    'TTS-03-neurovox': ('80C3', 15569085250, 'f445ae469acf6af3ec3dcc8494216b98071db05c472c19a7272ae2791066f553', '781bd1ded593ba573aff5bae22325ae504adf1f0b13e67deaa1b8609ad49376d', 'f57f61dd077ce084133f0e49010b3aacda2429ee', '2000f4209cae74401e2f833df6547ef75ee58357', '9b129c839a0479fad4ece0774995f7dbe4ea4892'),
    'TTS-04-polyglot': ('80C4', 15375211324, 'dd8e68296cdc0a025c60e248dccff15d4632dd55d1b6e9e7852d8841f01b84d2', 'd41a8794c1de09984118b82094584f006fbd209ff9764e5a5c90bfc7d1261940', '749df2948312c275be0d911df18d62a3a3a61b3e', '9c18ff8f18bda6f53c337afc8be6933c09f62b6d', 'dbdc8a9bb4c68c8c094d426a2463c5948cd0593f'),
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
    pid, artifact, app, boot, candidate, source, overlay = PINS[engine]
    return dict(candidate=candidate, source=source, overlay_commit=overlay, vid='303A', pid=pid, artifact=artifact,
                app_sha256=app, bootloader_sha256=boot, partition_sha256=PARTITION)


def template(engine):
    return dict(schema=2, specimen=engine, identity=identity(engine),
                board_alias='', host_os='', capture_api='', endpoint_alias='',
                observation='NOT-RUN', evidence={role: {'file': '', 'sha256': ''} for role in ROLES})


def sha_file(path):
    with path.open('rb') as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
        return h.hexdigest()


def verify_pcm16_riff(path):
    """Check wire-format fields and chunk lengths that wave does not expose."""
    pcm_guid = bytes.fromhex('0100000000001000800000aa00389b71')
    with path.open('rb') as stream:
        size = path.stat().st_size
        header = stream.read(12)
        require(len(header) == 12 and header[:4] == b'RIFF' and header[8:] == b'WAVE', 'expected RIFF/WAVE')
        require(struct.unpack_from('<I', header, 4)[0] + 8 == size, 'RIFF size mismatch')
        fmt_seen = False
        frames = None
        while stream.tell() < size:
            chunk = stream.read(8)
            require(len(chunk) == 8, 'truncated RIFF chunk header')
            kind, length = struct.unpack('<4sI', chunk)
            start = stream.tell()
            end = start + length + (length & 1)
            require(end <= size, 'truncated RIFF chunk')
            if kind == b'fmt ':
                require(not fmt_seen and frames is None and length >= 16, 'invalid fmt chunk')
                fmt = stream.read(min(length, 40))
                tag, channels, rate, byte_rate, align, bits = struct.unpack_from('<HHIIHH', fmt)
                require((channels, rate, byte_rate, align, bits) == (2, 48000, 192000, 4, 16), 'expected unprocessed stereo PCM16 48k format fields')
                if tag == 0xfffe:
                    require(length >= 40 and struct.unpack_from('<H', fmt, 16)[0] >= 22, 'invalid extensible fmt')
                    require(18 + struct.unpack_from('<H', fmt, 16)[0] <= length, 'truncated extensible fmt')
                    require(struct.unpack_from('<H', fmt, 18)[0] == 16 and fmt[24:40] == pcm_guid, 'expected 16 valid PCM bits')
                else:
                    require(tag == 1, 'expected PCM format tag')
                fmt_seen = True
            elif kind == b'data':
                require(fmt_seen and frames is None and length > 0 and length % 4 == 0, 'invalid PCM data chunk length/order')
                frames = length // 4
            stream.seek(end)
        require(fmt_seen and frames is not None, 'missing PCM fmt/data')
        return frames


def validate(root, receipt):
    require(type(receipt.get('schema')) is int and receipt['schema'] == 2, 'schema')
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
    wire_frames = verify_pcm16_riff(wav)
    peak = clips = frames = 0
    with wave.open(str(wav), 'rb') as stream:
        require((stream.getnchannels(), stream.getsampwidth(), stream.getframerate(), stream.getcomptype()) == (2, 2, 48000, 'NONE'), 'expected unprocessed stereo PCM16 48k WAV')
        declared = stream.getnframes()
        require(declared == wire_frames, 'capture frame count disagrees with RIFF')
        while frames < declared:
            data = stream.readframes(min(48000, declared - frames))
            require(data and len(data) % 4 == 0, 'truncated capture')
            frames += len(data) // 4
            for (sample,) in struct.iter_unpack('<h', data):
                peak = max(peak, abs(sample))
                clips += sample in (-32768, 32767)
        require(frames == declared, 'capture frame mismatch')
    return dict(result='INTAKE-VALID', specimen=engine, identity=identity(engine), observation=receipt['observation'],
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
