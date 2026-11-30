"""Offline #38 synth/FX evidence intake; never grants physical acceptance."""
import argparse, csv, hashlib, io, json, re, struct, wave, zipfile
from pathlib import Path

SOURCE = 'a2a1e172adaf7cc57eb27d408bbe761743f9bc58'
LEDGER = '88428dd387576dafbd6baecaf6a007de5d2f602a61d88f1407dc9f1e4aa1901c'
ARCHIVE = 'beba2ec29bf2f75518e4585b80cbf94a408630b31a5a1ebd8f6f99648b9cc476'

def need(ok, why):
    if not ok:
        raise ValueError(why)

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def unique(pairs):
    result = {}
    for k, v in pairs:
        need(k not in result, 'duplicate JSON key')
        result[k] = v
    return result

def read_json(path):
    need(path.stat().st_size <= 1024*1024, 'JSON size')
    return json.loads(path.read_bytes(), object_pairs_hook=unique)

def profiles():
    p = Path(__file__).with_name('cumulative-receipt.json')
    need(digest(p) == LEDGER, 'frozen ledger hash')
    j = read_json(p)
    need(j['source'] == SOURCE and len(j['profiles']) == 18, 'ledger identity')
    return {x['label']: x for x in j['profiles']}

def identity(label):
    p = profiles()[label]
    return dict(source=SOURCE, profile=label, artifact=p['artifact'],
                vid=p['vid'], pid=p['pid'], app_sha256=p['app_sha256'])

def roles(label):
    return ['capture', 'packets', 'enumeration', 'raw_host_log'] + (
        ['input_reference', 'raw_playback_log'] if label.startswith('FX-') else [])

def template(label):
    return dict(schema='population-capture-intake-v1', identity=identity(label),
                host='', capture_api='', board_alias='',
                evidence={k: dict(file='', sha256='') for k in roles(label)})

def linked(p):
    return p.is_symlink() or bool(getattr(p.lstat(), 'st_file_attributes', 0) & 0x400)

def evidence_path(root, item):
    need(set(item) == {'file', 'sha256'}, 'evidence fields')
    n = item['file']
    need(isinstance(n, str) and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}', n)
         and not n.endswith('.') and not re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', n), 'unsafe evidence filename')
    p = root/n
    need(p.is_file() and not linked(p) and p.stat().st_size > 0, 'missing or linked evidence')
    need(digest(p) == item['sha256'], 'evidence hash: '+n)
    return p

def wave_stats(path):
    with wave.open(str(path), 'rb') as w:
        need((w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype()) == (2, 2, 48000, 'NONE'), 'expected stereo PCM16 48 kHz')
        declared = w.getnframes()
        need(declared > 0, 'empty WAV')
        frames = peak = clipped = 0
        while True:
            data = w.readframes(16384)
            if not data:
                break
            need(len(data)%4 == 0, 'partial PCM frame')
            frames += len(data)//4
            for (sample,) in struct.iter_unpack('<h', data):
                peak = max(peak, abs(sample))
                clipped += sample in (-32768, 32767)
        need(frames == declared, 'truncated PCM data')
        return dict(frames=frames, peak=peak, clipped_samples=clipped)

def packet_stats(path):
    # Normalized WASAPI packet positions in sample frames; flags use AUDCLNT_BUFFERFLAGS.
    need(path.stat().st_size <= 256*1024*1024, 'packet CSV too large')
    result = dict(packets=0, frames=0, gap_events=0, gap_frames=0,
                  overlap_events=0, overlap_frames=0, discontinuity=0, silent=0, timestamp_error=0)
    end = None
    with path.open(encoding='utf-8', newline='') as f:
        rows = csv.reader(f, strict=True)
        need(next(rows, None) == ['position', 'frames', 'flags'], 'packet CSV header')
        for row in rows:
            need(len(row) == 3 and all(re.fullmatch(r'[0-9]{1,20}', x) for x in row), 'malformed packet')
            pos, n, flags = map(int, row)
            need(0 < n <= 480000 and 0 <= flags <= 7 and pos+n <= 2**64-1, 'packet bounds')
            if end is not None:
                delta = pos-end
                if delta > 0:
                    result['gap_events'] += 1; result['gap_frames'] += delta
                elif delta < 0:
                    result['overlap_events'] += 1; result['overlap_frames'] -= delta
            end = pos+n
            result['packets'] += 1; result['frames'] += n
            for bit, key in [(1, 'discontinuity'), (2, 'silent'), (4, 'timestamp_error')]:
                result[key] += bool(flags & bit)
    need(result['packets'] > 0, 'empty packet trace')
    result['position_observation'] = ('ADVERSE_OR_UNTRUSTED' if any(result[k] for k in
        ('gap_events', 'overlap_events', 'discontinuity', 'timestamp_error')) else 'NO_REPORTED_POSITION_ANOMALY')
    return result

def validate(path):
    path = Path(path)
    need(not linked(path) and not linked(path.parent), 'linked receipt/root')
    r = read_json(path)
    need(set(r) == {'schema', 'identity', 'host', 'capture_api', 'board_alias', 'evidence'} and
         r['schema'] == 'population-capture-intake-v1', 'receipt schema')
    label = r['identity']['profile']
    need(r['identity'] == identity(label), 'profile/build identity')
    for k in ('host', 'capture_api', 'board_alias'):
        need(isinstance(r[k], str) and 0 < len(r[k].strip()) <= 200, 'missing '+k)
    need(set(r['evidence']) == set(roles(label)), 'evidence roles')
    files = {k: evidence_path(path.parent, v) for k, v in r['evidence'].items()}
    need(len({p.name.casefold() for p in files.values()}) == len(files) and
         all(p.name.casefold() != path.name.casefold() for p in files.values()), 'duplicate evidence role')
    audio = wave_stats(files['capture']); packets = packet_stats(files['packets'])
    need(audio['frames'] == packets['frames'], 'packet/WAV frame total mismatch')
    out = dict(status='INTAKE-VALID', physical='HOLD', identity=r['identity'], capture=audio, packets=packets)
    if 'input_reference' in files:
        out['input_reference'] = wave_stats(files['input_reference'])
    return out

def verify_builds(path):
    need(digest(Path(path)) == ARCHIVE, 'cumulative archive identity')
    results = {}
    with zipfile.ZipFile(path) as z:
        for label, p in profiles().items():
            with zipfile.ZipFile(io.BytesIO(z.read('targets/'+label+'.zip'))) as q:
                args = json.loads(q.read('flasher_args.json'))
                images = {}; layout = []
                for k in ('app', 'bootloader', 'partition-table'):
                    declared = args[k]['file']; actual = declared
                    if declared not in q.namelist():
                        need(label.startswith('FX-') and k in ('bootloader', 'partition-table'), 'unexpected missing image')
                        actual = {'bootloader': 'bootloader.bin', 'partition-table': 'partition-table.bin'}[k]
                        need(declared == {'bootloader': 'bootloader/bootloader.bin', 'partition-table': 'partition_table/partition-table.bin'}[k], 'unexpected FX path')
                        prefix = 'USB-FX-POPULATION-001/'+label+'/firmware/'
                        need(q.read(actual) == z.read(prefix+declared), 'FX archive/delivery image mismatch')
                        layout.append(dict(declared=declared, archived=actual))
                    images[k] = hashlib.sha256(q.read(actual)).hexdigest()
                need(images['app'] == p['app_sha256'], 'application hash '+label)
                results[label] = dict(images=images, layout_mismatches=layout)
    return dict(status='ARCHIVE-IDENTITIES-VERIFIED', physical='HOLD', profiles=results)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['template', 'validate', 'verify-builds'])
    parser.add_argument('value')
    a = parser.parse_args()
    try:
        result = {'template': template, 'validate': validate, 'verify-builds': verify_builds}[a.command](a.value)
        print(json.dumps(result, indent=2))
    except (ValueError, TypeError, KeyError, OSError, EOFError, wave.Error, csv.Error, zipfile.BadZipFile) as e:
        parser.exit(1, 'REJECTED: '+str(e)+'\n')

if __name__ == '__main__':
    main()
