"""Optional consistency witness for the pinned PCM16 packet-trace recorder; offline only."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys

from normalize_trace import bounded, digest, integer, member, need, normalize, parse, I64

BASE_BLOB = 'c1cfe9e16560753de7a64ff8bdbff3d34d50cb48'


def git_blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def verify(receipt_path):
    need(git_blob(Path(__file__).with_name('normalize_trace.py').read_bytes()) == BASE_BLOB,
         'unexpected normalizer source; this witness is pinned')
    rows, norm = normalize(receipt_path)
    source = bounded(receipt_path, 4 * 1024 * 1024)
    need(digest(source) == norm['recorder_receipt_sha256'], 'receipt changed during verification')
    r = parse(source)
    raw = member(receipt_path.parent, r['rawPath'])
    h = hashlib.sha256()
    first = expected = None
    discontinuities = gaps = overlaps = silent_frames = total = 0
    # The donor's historical counters skip TimestampError only, retaining the
    # preceding expected end across those rows. This is NOT a confidence run.
    with raw.open('rb') as f:
        for row in map(parse, io.BytesIO(rows)):
            frames, pos, flags = row['frames'], row['position'], row['flags']
            pcm = f.read(4 * frames)
            need(len(pcm) == 4 * frames, 'raw PCM truncated during consistency check')
            h.update(pcm)
            total += frames
            if 'SILENT' in flags:
                need(pcm == bytes(len(pcm)), 'SILENT packet contains nonzero PCM16 bytes')
                silent_frames += frames
            if 'TIMESTAMP_ERROR' in flags:
                continue
            if first is None:
                first = pos
            if expected is not None and pos != expected:
                discontinuities += 1
                gaps += max(0, pos - expected)
                overlaps += max(0, expected - pos)
                need(max(gaps, overlaps) <= I64, 'historical counter arithmetic overflow')
            expected = pos + frames
        need(not f.read(1), 'raw PCM grew during consistency check')
    need(total == norm['frames'] and h.hexdigest() == norm['raw_pcm_sha256'],
         'raw PCM changed during consistency check')
    counters = dict(devicePositionDiscontinuityCount=discontinuities,
                    devicePositionGapFrames=gaps, devicePositionOverlapFrames=overlaps,
                    firstDevicePosition=first, lastDevicePositionEnd=expected)
    for key, value in counters.items():
        need(key in r and type(r[key]) is type(value) and r[key] == value,
             'historical recorder counter mismatch: ' + key)
    need(r.get('recordingDisposition') == 'PASS', 'contradictory recording disposition')
    strict = r.get('strictOutcome')
    need(strict in ('PASS', 'FAIL', 'INCONCLUSIVE'), 'missing/invalid strict outcome')
    adverse = discontinuities > 0 or any(r[k] for k in (
        'discontinuityPacketCount', 'silentPacketCount', 'timestampErrorPacketCount'))
    # CaptureQualification.Evaluate makes any of these failures decisive.
    need(not adverse or strict == 'FAIL', 'strict verdict contradicts packet-derived failures')
    return dict(schema='usb-audio-recorder-consistency-v1', outcome='CONSISTENT-SUBMITTED-BYTES-ONLY',
                physical='HOLD', recorder_receipt_sha256=norm['recorder_receipt_sha256'],
                normalized_sha256=norm['normalized_sha256'], raw_pcm_sha256=h.hexdigest(),
                original_trace_sha256=norm['original_trace_sha256'], frames=total,
                silent_zero_frames=silent_frames, historical_position_counters=counters,
                original_strict_outcome=strict, original_recording_disposition=r['recordingDisposition'],
                limitations='No independent full verdict, sequence oracle, WAV equality, trusted timestamps or physical provenance. Historical counters are not loss estimates.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipt', type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(verify(a.receipt), indent=2))
    except (ValueError, OSError, RecursionError) as e:
        print('REJECTED/HOLD: ' + str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
