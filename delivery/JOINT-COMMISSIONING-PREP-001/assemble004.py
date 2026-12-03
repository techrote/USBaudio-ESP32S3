"""Assemble a pinned POLYGLOT-corrected joint evaluator; no device access."""
import argparse
import array
import io
import json
import os
import re
import stat
import sys
import tempfile
import wave
import zipfile
from pathlib import Path
from urllib.parse import unquote
import commissioning_overlay as overlay
from commissioning_overlay import require, sha, manifest

BASE_SHA = '970c1dae7cfc66e092a0745758ce6aad89ae1c285655c438dd8ac0c241c9cc21'
BASE_COUNT = 1672
POLY = overlay.PROFILES[3]


def digest(path):
    import hashlib
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def namesafe(names):
    seen, leaves = {}, set()
    for name in names:
        parts = name.split('/')
        require(all(p and p not in ('.', '..') and not p.endswith((' ', '.')) and not re.search(r'[<>:"\\|?*\x00-\x1f]', p) and not re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?', p) for p in parts), 'unsafe path: '+name)
        for i in range(1, len(parts)+1):
            s = '/'.join(parts[:i]); key = s.casefold()
            require(seen.get(key, s) == s, 'case alias: '+name)
            seen[key] = s
            if i < len(parts):
                require(key not in leaves, 'file/parent collision: '+name)
        require(key not in leaves and not any(k.startswith(key+'/') for k in seen), 'duplicate/file-parent collision: '+name)
        leaves.add(key)


def verify(files, name):
    require(files[name] == manifest({k:v for k,v in files.items() if k != name}), 'manifest: '+name)


def load(path, pin, count, manifest_name):
    require(digest(path) == pin, 'archive pin: '+str(path))
    with zipfile.ZipFile(path) as z:
        names = z.namelist(); namesafe(names)
        require(len(names) == count and all(not i.is_dir() and stat.S_IFMT(i.external_attr >> 16) in (0, stat.S_IFREG) for i in z.infolist()), 'archive inventory/type')
        files = {n:z.read(n) for n in names}
    verify(files, manifest_name)
    return files


def pcm(data):
    import struct
    require(len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WAVE', 'speech RIFF header')
    require(struct.unpack_from('<I', data, 4)[0] + 8 == len(data), 'speech RIFF size')
    fmt_seen, frames = False, None
    pos = 12
    while pos < len(data):
        require(len(data) - pos >= 8, 'speech RIFF chunk header')
        kind, length = struct.unpack_from('<4sI', data, pos)
        start = pos + 8
        end = start + length + (length & 1)
        require(end <= len(data), 'speech RIFF truncated chunk')
        if kind == b'fmt ':
            require(not fmt_seen and frames is None and length >= 16, 'speech RIFF fmt order/length')
            tag, channels, rate, byte_rate, align, bits = struct.unpack_from('<HHIIHH', data, start)
            require((channels, rate, byte_rate, align, bits) == (1, 48000, 96000, 2, 16), 'speech PCM format fields')
            if tag == 0xfffe:
                require(length >= 40, 'speech extensible fmt length')
                extension, valid = struct.unpack_from('<HH', data, start + 16)
                require(22 <= extension <= length - 18 and valid == 16 and data[start+24:start+40] == bytes.fromhex('0100000000001000800000aa00389b71'), 'speech extensible PCM fields')
            else:
                require(tag == 1, 'speech PCM format tag')
            fmt_seen = True
        elif kind == b'data':
            require(fmt_seen and frames is None and length > 0 and length % 2 == 0, 'speech PCM data length/order')
            frames = length // 2
        pos = end
    require(fmt_seen and frames is not None, 'speech PCM missing fmt/data')
    with wave.open(io.BytesIO(data), 'rb') as w:
        p = w.getparams(); a = array.array('h'); a.frombytes(w.readframes(p.nframes))
    require(p[:3] == (1, 2, 48000) and p.comptype == 'NONE' and len(a) == p.nframes == frames, 'speech PCM format')
    if sys.byteorder != 'little': a.byteswap()
    return p, a


def gallery(files, name, count):
    page = overlay.Audition(); page.feed(files[name].decode())
    require(len(page.audio) == count, 'gallery control count: '+name)
    prefix = name.rpartition('/')[0]; prefix = prefix+'/' if prefix else ''
    require(all(prefix+unquote(p) in files for p in page.links), 'gallery link: '+name)


def verify_device_identity(data, profile):
    # Retain the descriptor family qualified by the #39/#40 identity overlays.
    vid, pid = profile['vid'], profile['pid']
    require(re.fullmatch(r'[0-9A-F]{4}', vid) and re.fullmatch(r'[0-9A-F]{4}', pid), 'USB identity format')
    prefix = bytes.fromhex('12010002ef020140')
    suffix = bytes.fromhex('000101020301')
    expected = prefix + int(vid, 16).to_bytes(2, 'little') + int(pid, 16).to_bytes(2, 'little') + suffix
    require(bytes.fromhex(profile['device_hex']) == expected, 'receipt device identity mismatch')
    hits = list(re.finditer(re.escape(prefix) + b'....' + re.escape(suffix), data, re.S))
    require(len(hits) == 1 and hits[0].group() == expected, 'compiled device family/identity mismatch')


def replace_speech(base, speech, pins):
    old = {k[7:]:v for k,v in base.items() if k.startswith('speech/')}
    verify(old, 'SHA256SUMS.txt'); verify(speech, 'SHA256SUMS.txt')
    changed = {k:[sha(old[k]) if k in old else None, sha(speech[k]) if k in speech else None] for k in old.keys() | speech.keys() if old.get(k) != speech.get(k)}
    require(changed == pins['speech_changes'], 'unreviewed speech differential')
    allowed = ('firmware/'+POLY+'/', 'audio-original/polyglot/', 'audio-preview/polyglot/', 'original-ci/')
    require(all(k in ('README.txt','index.html','receipt.json','SHA256SUMS.txt') or k.startswith(allowed) for k in changed), 'unrelated speech drift')
    prev = json.loads(old['receipt.json']); cur = json.loads(speech['receipt.json'])
    profiles = cur['profiles']; before = prev['profiles']
    require(tuple(p['specimen'] for p in profiles) == overlay.PROFILES and profiles[:3] == before[:3], 'unrelated profile drift')
    p, q = profiles[3], before[3]
    require(p['source'] != q['source'] and p['app_sha256'] != q['app_sha256'] and (p['vid'],p['pid']) == (q['vid'],q['pid']), 'POLYGLOT correction identity')
    for profile in profiles:
        for key, filename in overlay.IMAGES.items():
            data = speech[f"firmware/{profile['specimen']}/flash/{filename}"]
            require(sha(data) == profile[key], 'firmware hash')
            if key == 'app_sha256':
                verify_device_identity(data, profile)
    population = json.loads(base['population/receipt.json'])['profiles']
    ids = [(p['vid'],p['pid']) for p in population+profiles]
    require(len(ids) == len(set(ids)) == 22, 'USB profile collision')
    rows = cur['native_wavs']; pairs = {r['original']:r for r in rows}
    require(len(pairs) == len(rows) == pins['speech_pairs'] and len({r['preview'] for r in rows}) == len(rows), 'speech pair inventory')
    unchanged = lambda rows: {r['original']:r for r in rows if not r['original'].startswith('audio-original/polyglot/')}
    require(unchanged(rows) == unchanged(prev['native_wavs']), 'non-POLYGLOT receipt drift')
    require(set(pairs) == {k for k in speech if k.startswith('audio-original/') and k.endswith('.wav')} and {r['preview'] for r in rows} == {k for k in speech if k.startswith('audio-preview/') and k.endswith('.wav')}, 'unlisted WAV')
    for r in rows:
        k, v = r['original'], r['preview']; require(v == k.replace('audio-original/', 'audio-preview/', 1), 'preview pairing')
        require(sha(speech[k]) == r['original_sha256'] and sha(speech[v]) == r['preview_sha256'], 'WAV digest')
        pp,a = pcm(speech[k]); pq,b = pcm(speech[v]); require(pp == pq and len(a) == r['frames'] and 0 < max(map(abs,a), default=0) < 32767, 'WAV shape/level')
        require(all((x//8 if x >= 0 else -((-x)//8)) == y for x,y in zip(a,b)), 'preview attenuation')
    gallery(speech, 'index.html', len(rows))
    page = overlay.Audition()
    page.feed(speech['index.html'].decode())
    page.close()
    expected = {r['preview'] for r in rows}
    actual = [unquote(p) if isinstance(p, str) else None for p in page.audio]
    require(len(actual) == len(expected) and set(actual) == expected,
            'speech gallery must reference each attenuated preview exactly once')
    result = {k:v for k,v in base.items() if not k.startswith('speech/') and k != 'SHA256SUMS'}
    result.update({'speech/'+k:v for k,v in speech.items()}); result['SHA256SUMS'] = manifest(result)
    return result


def assemble(base_path, speech_path, staging, pin_path, pin_sha, out):
    require(not out.exists(), 'output exists')
    pin_bytes = pin_path.read_bytes(); require(sha(pin_bytes) == pin_sha, 'handoff pin digest')
    pins = json.loads(pin_bytes)
    require(pins['candidate'] == 'USB-AUDIO-JOINT-COMMISSIONING-004' and pins['base_sha256'] == BASE_SHA, 'wrong batch')
    base = load(base_path, BASE_SHA, BASE_COUNT, 'SHA256SUMS')
    speech = load(speech_path, pins['speech_sha256'], pins['speech_files'], 'SHA256SUMS.txt')
    files = replace_speech(base, speech, pins)
    require(staging.is_dir() and not staging.is_symlink(), 'staging directory')
    paths = list(staging.rglob('*')); require(not any(p.is_symlink() for p in paths), 'staging symlink')
    staged = {p.relative_to(staging).as_posix():p.read_bytes() for p in paths if p.is_file()}
    files = overlay.apply(files, staged, pins['staged_sha256'], pins['profile_candidates'])
    files['index.html'] = files['index.html'].replace(b'conditioned joint evaluator 003', b'joint commissioning evaluator 004').replace(b'150 original and 150 attenuated previews', f"{pins['speech_pairs']} original and {pins['speech_pairs']} attenuated previews".encode())
    files['START-HERE.txt'] = files['START-HERE.txt'].replace(b'CONDITIONED JOINT EVALUATOR 003', b'JOINT COMMISSIONING EVALUATOR 004').replace(b'C:\\USB003', b'C:\\USB004')
    files['START-HERE.txt'] += b'\nPOLYGLOT uses the corrected pinned donor. See speech/receipt.json and the commissioning guide. Previous 003 is frozen; do not mix firmware or controls between packages.\n'
    new = {'predecessor-003-INPUTS.json':base['INPUTS.json'], 'assembly-pins.json':pin_bytes, 'assemble004.py':Path(__file__).read_bytes(), 'commissioning_overlay.py':Path(overlay.__file__).read_bytes()}
    require(not set(new)&set(files), 'assembly metadata collision'); files.update(new)
    files['INPUTS.json'] = (json.dumps(dict(candidate=pins['candidate'], predecessor_sha256=BASE_SHA, speech_sha256=pins['speech_sha256'], handoff_sha256=pin_sha, profile_count=22, speech_pairs=pins['speech_pairs'], physical='NOT-RUN', windows='NOT-RUN', independent_integrated='HOLD', release='HOLD'), indent=2)+'\n').encode()
    del files['SHA256SUMS']; files['SHA256SUMS'] = manifest(files)
    namesafe(list(files)); gallery(files,'index.html',103); gallery(files,'speech/index.html',pins['speech_pairs']); gallery(files,'speech/matched.html',119)
    require(all(files[k] == v for k,v in base.items() if k.startswith(('population/','windows/'))), 'population/recorder drift')
    with tempfile.TemporaryDirectory(prefix='joint004-', dir=out.parent) as tmp:
        root = Path(tmp); zpath = root/'candidate.zip'
        with zipfile.ZipFile(zpath,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for k,v in sorted(files.items()):
                i = zipfile.ZipInfo(k,(2026,12,2,0,0,0)); i.create_system=3; i.external_attr=0o100644<<16; i.compress_type=zipfile.ZIP_DEFLATED; z.writestr(i,v,compresslevel=5)
        clean = root/'cold extraction'; clean.mkdir()
        with zipfile.ZipFile(zpath) as z: z.extractall(clean)
        require({p.relative_to(clean).as_posix() for p in clean.rglob('*') if p.is_file()} == set(files), 'cold extraction inventory')
        require(all(sha((clean/k).read_bytes()) == sha(v) for k,v in files.items()), 'cold extraction hash')
        os.link(zpath, out)  # exclusive publication on same filesystem; no overwrite
    return dict(candidate=pins['candidate'], archive_sha256=digest(out), files=len(files), manifest_sha256=sha(files['SHA256SUMS']), physical='NOT-RUN', windows='NOT-RUN', independent_integrated='HOLD')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ('base_path','speech_path','staging','pin_path'): parser.add_argument(k,type=Path)
    parser.add_argument('pin_sha'); parser.add_argument('out',type=Path)
    print(json.dumps(assemble(**vars(parser.parse_args())),indent=2))
