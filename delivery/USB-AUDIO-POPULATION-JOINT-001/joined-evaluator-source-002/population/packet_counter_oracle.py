"""Seeded offline differential for the immutable Population recorder witnesses."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import random
import sys
import tempfile

PINS = {
    'normalize_trace.py': 'c1cfe9e16560753de7a64ff8bdbff3d34d50cb48',
    'recorder_consistency.py': 'bc1a042bb083385c62d69c6f14204557e6a338eb',
    'test_normalize_trace.py': '9b6ff94bd855df596b77c1352bfc2dd2673be8d4',
    'test_recorder_consistency.py': '7a3e1d7765c04451d0d7f47c86706637e2b4d807',
}
SEED = 0x380039
SAFE = (1 << 53) - 1
I64 = (1 << 63) - 1
KEYS = ('devicePositionDiscontinuityCount', 'devicePositionGapFrames',
        'devicePositionOverlapFrames', 'firstDevicePosition', 'lastDevicePositionEnd')


def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def authenticate(root):
    for name, expected in PINS.items():
        p = root / name
        check(p.is_file() and not p.is_symlink(), 'nonregular input: ' + name)
        data = p.read_bytes()
        actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        check(actual == expected, 'source pin mismatch: ' + name)


def specimen(rng, i):
    # Deliberately independent reference: reduce adjacent *trusted* intervals,
    # instead of reproducing the donor's stateful scan over all packet rows.
    n = 16 + rng.randrange(81)
    base = SAFE - 100000 if i % 2 else 100000
    freq = (1000000, 3000000, 10000000, 32768)[i % 4]
    pos, tick, offset = base, I64 - 10000000, 0
    rows, pcm = [], bytearray()
    for j in range(n):
        frames = rng.randrange(1, 193)
        mask = rng.choice((0, 0, 0, 1, 2, 4, 6, 0x80000000, 0x80000005))
        if j == 0:
            mask = 2  # ensure adverse verdict and a silent payload control
        if i % 8 == 7:
            mask |= 4  # all timestamps excluded by historical recorder counter
        rows.append(dict(sequence=j+1, device_position=pos, qpc_position=I64-j,
                         frames=frames, flag_mask=mask, acquisition_ticks=tick,
                         raw_frame_offset=offset))
        pcm.extend((b'\0' if mask & 2 else bytes([1 + j % 254])) * (4*frames))
        pos += frames + rng.choice((-3, -1, 0, 0, 0, 1, 7))
        tick += rng.randrange(0, 10000)
        offset += frames
    trusted = [(p['device_position'], p['device_position']+p['frames'])
               for p in rows if not p['flag_mask'] & 4]
    deltas = [b[0]-a[1] for a,b in zip(trusted, trusted[1:])]
    counts = dict(zip(KEYS, (sum(d != 0 for d in deltas),
                            sum(d for d in deltas if d > 0),
                            -sum(d for d in deltas if d < 0),
                            trusted[0][0] if trusted else None,
                            trusted[-1][1] if trusted else None)))
    return rows, bytes(pcm), freq, counts


def write_case(root, rows, pcm, freq, counts):
    trace = b''.join((json.dumps(p)+'\n').encode() for p in rows)
    total = sum(p['frames'] for p in rows)
    n = len(rows)
    trace_receipt = dict(schema='usb-audio-packet-trace-v1', complete=True,
                         outcome='COMPLETE-RECORDED-ROWS', capacity=n,
                         observed_packets=n, stored_packets=n, overflow_packets=0,
                         stored_frames=total, capture_packets=n, capture_frames=total,
                         stopwatch_frequency=freq, trace_file='oracle.packets.jsonl',
                         raw_sha256=sha(pcm), trace_sha256=sha(trace), error=None)
    receipt = dict(schema='usb-audio-capture-direct-v3', toolVersion='1.4.0-packet-trace-overlay',
                   packetTrace=trace_receipt, error=None, packetCount=n, capturedFrames=total,
                   bytesWritten=len(pcm), rawPath='oracle.raw', rawSha256=sha(pcm),
                   waveFormat=dict(encoding='Pcm', sampleRate=48000, channels=2,
                                   bitsPerSample=16, blockAlign=4),
                   discontinuityPacketCount=sum(bool(p['flag_mask'] & 1) for p in rows),
                   silentPacketCount=sum(bool(p['flag_mask'] & 2) for p in rows),
                   timestampErrorPacketCount=sum(bool(p['flag_mask'] & 4) for p in rows),
                   strictOutcome='FAIL', recordingDisposition='PASS', **counts)
    (root/'oracle.raw').write_bytes(pcm)
    (root/'oracle.packets.jsonl').write_bytes(trace)
    path = root/'oracle.receipt.json'
    path.write_text(json.dumps(receipt), encoding='utf-8')
    return path, receipt


def refused(fn, path, contains):
    try:
        fn(path)
    except ValueError as exc:
        check(contains in str(exc), 'unexpected refusal: ' + str(exc))
    else:
        raise RuntimeError('accepted mutation: ' + contains)


def run(source):
    authenticate(source)
    sys.path.insert(0, str(source))
    from normalize_trace import normalize
    from recorder_consistency import verify
    rng = random.Random(SEED)
    totals = dict(positive=0, counter_mutations=0, forged_verdicts=0,
                  rehashed_silent_mutations=0, rows=0, frames=0, all_timestamp_error=0)
    with tempfile.TemporaryDirectory(prefix='population-oracle-') as tmp:
        root = Path(tmp)
        for i in range(96):
            rows, pcm, freq, counts = specimen(rng, i)
            path, original = write_case(root, rows, pcm, freq, counts)
            data, normal = normalize(path)
            derived = verify(path)
            expected_times = [(p['acquisition_ticks']-rows[0]['acquisition_ticks'])*1000000//freq for p in rows]
            check([json.loads(p)['t_us'] for p in data.splitlines()] == expected_times, 'relative time mismatch')
            check(derived['historical_position_counters'] == counts, 'counter mismatch')
            check(derived['silent_zero_frames'] == sum(p['frames'] for p in rows if p['flag_mask'] & 2), 'silent mismatch')
            check(derived['original_strict_outcome'] == 'FAIL' and derived['physical'] == 'HOLD', 'scope/verdict mismatch')
            check(derived['normalized_sha256'] == normal['normalized_sha256'] == sha(data), 'normalization hash mismatch')
            totals['positive'] += 1
            totals['rows'] += len(rows)
            totals['frames'] += len(pcm)//4
            totals['all_timestamp_error'] += counts['firstDevicePosition'] is None
            key = KEYS[i % len(KEYS)]
            mutated = dict(original)
            mutated[key] = 1 if counts[key] is None else counts[key]+1
            path.write_text(json.dumps(mutated), encoding='utf-8')
            normalize(path)  # admitted by narrower historical adapter
            refused(verify, path, 'historical recorder counter mismatch: ' + key)
            totals['counter_mutations'] += 1
            path.write_text(json.dumps(dict(original, strictOutcome='PASS')), encoding='utf-8')
            normalize(path)
            refused(verify, path, 'strict verdict contradicts')
            totals['forged_verdicts'] += 1
            if i % 3 == 0:
                changed = b'\x01' + pcm[1:]
                path, _ = write_case(root, rows, changed, freq, counts)
                normalize(path)
                refused(verify, path, 'SILENT packet contains nonzero')
                totals['rehashed_silent_mutations'] += 1
    authenticate(source)
    return dict(schema='population-packet-counter-oracle-v1', outcome='OFFLINE-SYNTHETIC-ONLY',
                python=platform.python_version(), seed=SEED, source_blobs=PINS,
                totals=totals, native_recorder='NOT-RUN', physical='HOLD')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('population', type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.population.resolve()), sort_keys=True, indent=2))
