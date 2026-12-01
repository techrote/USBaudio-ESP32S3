#!/usr/bin/env python3
"""Optional offline raw PCM/WAV equality gate; does not admit physical evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

LIMIT = 32 * 1024 * 1024
PCM_LIMIT = 512 * 1024 * 1024
BLOCK = 1024 * 1024


def need(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'duplicate key: ' + key)
        result[key] = value
    return result


def invalid(value):
    raise ValueError('nonfinite JSON: ' + value)


def load(path, limit):
    with path.open('rb') as f:
        data = f.read(limit + 1)
    need(0 < len(data) <= limit, 'JSON input exceeds bound or is empty: ' + path.name)
    obj = json.loads(data.decode('utf-8'), object_pairs_hook=unique, parse_constant=invalid)
    need(type(obj) is dict, 'expected JSON object')
    return obj, hashlib.sha256(data).hexdigest(), len(data)


def member(root, name):
    need(type(name) is str and re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,119}', name)
         and not name.endswith('.') and not re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\..*)?', name), 'unsafe filename')
    path = root / name
    need(path.is_file() and not path.is_symlink(), 'missing/nonregular evidence: ' + name)
    return path


def hash_file(path, limit):
    h = hashlib.sha256()
    size = 0
    with path.open('rb') as f:
        while chunk := f.read(BLOCK):
            size += len(chunk)
            need(size <= limit, 'evidence exceeds bound: ' + path.name)
            h.update(chunk)
    need(size > 0, 'empty evidence')
    return h.hexdigest(), size


def compare_payload(raw, wav, size):
    """Strict recorder RIFF/WAVE PCM profile; ancillary chunks intentionally unsupported."""
    need(type(size) is int and 0 < size <= PCM_LIMIT and size % 4 == 0, 'invalid PCM byte count')
    rh, wh = hashlib.sha256(), hashlib.sha256()
    with raw.open('rb') as r, wav.open('rb') as w:
        def read(n):
            data = w.read(n)
            need(len(data) == n, 'truncated WAV')
            wh.update(data)
            return data
        magic, riff_size, kind = struct.unpack('<4sI4s', read(12))
        need(magic == b'RIFF' and kind == b'WAVE' and riff_size + 8 == wav.stat().st_size
             and riff_size + 8 <= PCM_LIMIT + 46, 'invalid RIFF extent/profile')
        chunk, n = struct.unpack('<4sI', read(8))
        need(chunk == b'fmt ' and n in (16, 18), 'unsupported fmt chunk')
        fmt = read(n)
        need(struct.unpack('<HHIIHH', fmt[:16]) == (1, 2, 48000, 192000, 4, 16)
             and (n == 16 or fmt[16:] == b'\0\0'), 'unsupported PCM format')
        chunk, n = struct.unpack('<4sI', read(8))
        need(chunk == b'data' and n == size and w.tell() + n == riff_size + 8, 'data length or trailing chunk mismatch')
        remaining = n
        while remaining:
            count = min(remaining, BLOCK)
            a, b = r.read(count), read(count)
            need(len(a) == count and a == b, 'PCM payload mismatch or truncated raw')
            rh.update(a)
            remaining -= count
        need(not r.read(1) and not w.read(1), 'trailing bytes')
    return rh.hexdigest(), wh.hexdigest()


def witness(recorder_path, conversion_path, speech_path, envelope_path):
    rec, rec_hash, _ = load(recorder_path, 4 * 1024 * 1024)
    conv, conv_hash, _ = load(conversion_path, 65536)
    speech, speech_hash, _ = load(speech_path, 65536)
    envelope, envelope_hash, envelope_size = load(envelope_path, LIMIT)
    need(rec.get('schema') == 'usb-audio-capture-direct-v3' and rec.get('toolVersion') == '1.4.0-packet-trace-overlay', 'recorder schema/version')
    trace = rec['packetTrace']
    need(trace.get('schema') == 'usb-audio-packet-trace-v1' and trace.get('complete') is True
         and trace.get('outcome') == 'COMPLETE-RECORDED-ROWS' and type(trace.get('overflow_packets')) is int
         and trace['overflow_packets'] == 0 and 'error' in trace and trace['error'] is None
         and 'error' in rec and rec['error'] is None, 'incomplete recorder trace')
    need(conv.get('schema') == 'usb-audio-trace-normalization-v1' and conv.get('outcome') == 'NORMALIZED-ROWS-ONLY'
         and conv.get('physical') == 'HOLD' and conv.get('recorder_receipt_sha256') == rec_hash, 'conversion receipt binding')
    need(conv['original_strict_outcome'] == rec['strictOutcome'] and conv['original_recording_disposition'] == rec['recordingDisposition'], 'original recorder verdict mismatch')
    need(type(rec['capturedFrames']) is int and rec['capturedFrames'] > 0
         and type(conv['frames']) is int and conv['frames'] == rec['capturedFrames']
         and type(rec['bytesWritten']) is int and rec['bytesWritten'] == 4 * rec['capturedFrames'], 'frame accounting mismatch')
    fmt = rec['waveFormat']
    need(fmt.get('encoding') == 'Pcm' and all(type(fmt.get(k)) is int and fmt[k] == v for k,v in
         {'sampleRate':48000,'channels':2,'bitsPerSample':16,'blockAlign':4}.items()), 'recorder format mismatch')
    root = recorder_path.parent
    raw = member(root, rec['rawPath'])
    original = member(root, trace['trace_file'])
    original_hash, _ = hash_file(original, 256 * 1024 * 1024)
    need(original_hash == trace['trace_sha256'] == conv['original_trace_sha256'], 'original trace hash mismatch')
    evidence = speech['evidence']
    wav = member(speech_path.parent, evidence['capture-wav']['file'])
    log = member(speech_path.parent, evidence['host-capture-log']['file'])
    cdc = member(speech_path.parent, evidence['cdc-transcript']['file'])
    need(len({p.resolve() for p in (raw, original, wav, log, cdc)}) == 5, 'aliased evidence paths')
    log_hash, log_size = hash_file(log, LIMIT)
    cdc_hash, cdc_size = hash_file(cdc, LIMIT)
    need(log_hash == evidence['host-capture-log']['sha256'] == conv['normalized_sha256'] == envelope['capture_log_sha256']
         and cdc_hash == evidence['cdc-transcript']['sha256'] == envelope['transcript_sha256'], 'normalized source hash mismatch')
    need(envelope['specimen'] == speech['specimen'] and all(envelope[k] == speech['identity'][k] for k in
         ('candidate','vid','pid','artifact')), 'envelope identity mismatch')
    raw_hash, wav_hash = compare_payload(raw, wav, rec['bytesWritten'])
    need(raw_hash == rec['rawSha256'] == trace['raw_sha256'] == conv['raw_pcm_sha256'], 'raw PCM hash mismatch')
    need(wav_hash == evidence['capture-wav']['sha256'], 'WAV hash mismatch')
    return dict(result='PAYLOAD-EQUALITY-ONLY', physical='HOLD', specimen=speech['specimen'],
                recorder_receipt_sha256=rec_hash, conversion_receipt_sha256=conv_hash,
                speech_receipt_sha256=speech_hash, normalized_sha256=envelope_hash,
                raw_pcm_sha256=raw_hash, wav_sha256=wav_hash, frames=rec['capturedFrames'],
                original_strict_outcome=rec['strictOutcome'], envelope_bytes=envelope_size,
                envelope_limit=LIMIT, packet_log_bytes=log_size, cdc_bytes=cdc_size,
                limitations='Exact submitted PCM payload equality and bounded actual envelope only; separately execute pinned normalizer, intake, binder, semantic and trust gates. No USB provenance, continuity, clock alignment, firmware identity or physical acceptance.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('recorder', 'conversion', 'speech', 'envelope'):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(witness(a.recorder, a.conversion, a.speech, a.envelope), indent=2))
    except (ValueError, OSError, KeyError, TypeError, RecursionError, struct.error) as e:
        print('REJECTED/HOLD: ' + str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
