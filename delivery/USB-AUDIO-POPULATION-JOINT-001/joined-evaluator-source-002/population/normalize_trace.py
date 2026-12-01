"""Offline adapter for the pinned opt-in WASAPI recorder overlay; no device access."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

SAFE = 2**53 - 1
I64 = 2**63 - 1
LIMIT = 32 * 1024 * 1024  # downstream speech JSONL input limit
FIELDS = {'sequence', 'device_position', 'qpc_position', 'frames', 'flag_mask',
          'acquisition_ticks', 'raw_frame_offset'}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def integer(x, low=0, high=I64):
    return type(x) is int and low <= x <= high


def unique(pairs):
    obj = {}
    for k, v in pairs:
        need(k not in obj, 'duplicate JSON key: ' + k)
        obj[k] = v
    return obj


def parse(data):
    def invalid(s):
        raise ValueError('invalid JSON constant: ' + s)
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique, parse_constant=invalid)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def member(root, name):
    need(type(name) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,239}', name)
         and not name.endswith('.'), 'unsafe evidence filename')
    p = root / name
    need(not p.is_symlink() and p.is_file(), 'missing/nonregular evidence: ' + name)
    return p


def bounded(path, limit):
    with path.open('rb') as f:
        b = f.read(limit + 1)
    need(len(b) <= limit, 'evidence exceeds size limit')
    return b


def normalize(receipt_path):
    source = bounded(receipt_path, 4 * 1024 * 1024)
    r = parse(source)
    need(type(r) is dict and r.get('schema') == 'usb-audio-capture-direct-v3'
         and r.get('toolVersion') == '1.4.0-packet-trace-overlay', 'unsupported recorder schema/version')
    t = r.get('packetTrace')
    need(type(t) is dict and t.get('schema') == 'usb-audio-packet-trace-v1', 'missing trace receipt')
    need(t.get('complete') is True and t.get('outcome') == 'COMPLETE-RECORDED-ROWS'
         and 'error' in t and t['error'] is None and 'error' in r and r['error'] is None,
         'incomplete or failed trace; retain original evidence')
    for key in ('capacity', 'observed_packets', 'stored_packets', 'overflow_packets', 'stored_frames',
                'capture_packets', 'capture_frames', 'stopwatch_frequency'):
        need(integer(t.get(key)), 'invalid trace receipt integer: ' + key)
    n, total, freq = t['stored_packets'], t['stored_frames'], t['stopwatch_frequency']
    need(1 <= n <= t['capacity'] <= 1000000 and t['overflow_packets'] == 0 and freq > 0
         and n == t['observed_packets'] == t['capture_packets'] and total == t['capture_frames'],
         'trace count/capacity/overflow mismatch')
    need(integer(r.get('packetCount')) and r['packetCount'] == n and integer(r.get('capturedFrames'))
         and r['capturedFrames'] == total, 'outer recorder count mismatch')
    fmt = r.get('waveFormat')
    need(type(fmt) is dict and fmt.get('encoding') == 'Pcm' and all(type(fmt.get(k)) is int and fmt[k] == v
         for k, v in {'sampleRate':48000, 'channels':2, 'bitsPerSample':16, 'blockAlign':4}.items()),
         'unsupported speech comparison format (requires stereo PCM16 48 kHz)')
    need(integer(r.get('bytesWritten'), 1, 512 * 1024 * 1024) and r['bytesWritten'] == total * 4,
         'raw PCM byte count mismatch')
    raw_name, trace_name = r.get('rawPath'), t.get('trace_file')
    need(type(raw_name) is str and raw_name.endswith('.raw') and trace_name == raw_name[:-4] + '.packets.jsonl',
         'raw/trace basename mismatch')
    root = receipt_path.parent
    raw_path, trace_path = member(root, raw_name), member(root, trace_name)
    h, size = hashlib.sha256(), 0
    with raw_path.open('rb') as f:
        while chunk := f.read(1024 * 1024):
            size += len(chunk)
            need(size <= r['bytesWritten'], 'raw PCM exceeds receipt')
            h.update(chunk)
    need(size == r['bytesWritten'] and h.hexdigest() == t.get('raw_sha256') == r.get('rawSha256'),
         'raw PCM size/hash mismatch')
    # Bound original raw trace separately: one million short rows may exceed downstream 32 MiB.
    trace = bounded(trace_path, 256 * 1024 * 1024)
    trace_hash = digest(trace)
    need(trace_hash == t.get('trace_sha256'), 'raw trace hash mismatch')
    need(trace.endswith(b'\n') and b'\r' not in trace, 'unexpected raw JSONL line framing')
    out = bytearray()
    offset = 0
    origin = previous = high = None
    gaps = overlaps = 0
    counts = [0, 0, 0]
    rows = 0
    import io
    for i, line in enumerate(io.BytesIO(trace), 1):
        need(i <= n and len(line) <= 1024, 'row count/length exceeds declared bounds')
        p = parse(line)
        need(type(p) is dict and set(p) == FIELDS, 'unexpected packet fields')
        need(integer(p['sequence'], 1) and p['sequence'] == i and integer(p['raw_frame_offset'])
             and p['raw_frame_offset'] == offset, 'packet sequence/PCM offset mismatch')
        need(integer(p['device_position'], -I64-1) and integer(p['qpc_position'], -I64-1)
             and integer(p['frames'], 1, 480000) and integer(p['flag_mask'], 0, 2**32-1)
             and integer(p['acquisition_ticks']), 'invalid raw packet integer')
        pos, frames, ticks, mask = (p[k] for k in ('device_position','frames','acquisition_ticks','flag_mask'))
        need(0 <= pos <= SAFE - frames, 'device position cannot be represented losslessly; retain raw trace')
        need(previous is None or ticks >= previous, 'acquisition clock regression')
        if origin is None:
            origin = ticks
        elapsed = (ticks - origin) * 1000000 // freq
        need(elapsed <= SAFE, 'relative time exceeds safe integer range')
        flags = []
        for j, name in enumerate(('DATA_DISCONTINUITY', 'SILENT', 'TIMESTAMP_ERROR')):
            if mask & (1 << j):
                flags.append(name)
                counts[j] += 1
        if mask & ~7:
            flags.append(f'UNKNOWN_MASK_{mask & ~7:08X}')
        end = pos + frames
        if high is not None:
            gaps += max(0, pos - high)
            overlaps += max(0, min(end, high) - pos)
        high = end if high is None else max(high, end)
        offset += frames
        need(offset <= total and max(gaps, overlaps, offset) <= SAFE, 'aggregate arithmetic exceeds safe range')
        out.extend((json.dumps(dict(t_us=elapsed, segment=0, position=pos, frames=frames, flags=flags),
                               separators=(',', ':')) + '\n').encode('ascii'))
        need(len(out) <= LIMIT, 'normalized JSONL exceeds downstream 32 MiB limit')
        previous, rows = ticks, i
    need(rows == n and offset == total, 'actual packet/frame totals mismatch')
    for key, count in zip(('discontinuityPacketCount','silentPacketCount','timestampErrorPacketCount'), counts):
        need(integer(r.get(key)) and r[key] == count, 'outer flag counter mismatch: ' + key)
    result = dict(schema='usb-audio-trace-normalization-v1', outcome='NORMALIZED-ROWS-ONLY', physical='HOLD',
                  recorder_receipt_sha256=digest(source), original_trace_sha256=trace_hash,
                  raw_pcm_sha256=h.hexdigest(), normalized_sha256=digest(out), rows=rows, frames=offset,
                  stopwatch_frequency=freq, stopwatch_origin_ticks=str(origin),
                  time_basis='floor((acquisition_ticks-first_ticks)*1000000/frequency); relative, not CDC aligned',
                  original_strict_outcome=r.get('strictOutcome'), original_recording_disposition=r.get('recordingDisposition'),
                  limitations='No WAV identity, CDC alignment, firmware provenance, continuity or physical acceptance. Preserve raw QPC and flag mask in original evidence.')
    return bytes(out), result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipt', type=Path)
    p.add_argument('new_output_directory', type=Path)
    a = p.parse_args()
    try:
        data, result = normalize(a.receipt)
        a.new_output_directory.mkdir()  # refuse reuse/overwrite
        (a.new_output_directory / 'host-capture-log.jsonl').write_bytes(data)
        (a.new_output_directory / 'normalization-receipt.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(result))
    except (OSError, ValueError, RecursionError) as e:
        print('REJECTED/HOLD: ' + str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
