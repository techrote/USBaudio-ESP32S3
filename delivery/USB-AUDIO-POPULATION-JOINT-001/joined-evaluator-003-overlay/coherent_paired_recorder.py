#!/usr/bin/env python3
"""Recorder-side input for the adverse valid-STATUS paired speech fixture (synthetic only)."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

SPECIMENS = ('TTS-01-microvox', 'TTS-02-lpc-speak', 'TTS-03-neurovox', 'TTS-04-polyglot')
ORIGIN = 2**63 - 101
COUNTERS = dict(devicePositionDiscontinuityCount=4, devicePositionGapFrames=34,
                devicePositionOverlapFrames=20, firstDevicePosition=0, lastDevicePositionEnd=52)
PINS = {'normalize_trace.py': 'c1cfe9e16560753de7a64ff8bdbff3d34d50cb48',
        'recorder_consistency.py': 'bc1a042bb083385c62d69c6f14204557e6a338eb'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(path):
    data = path.read_bytes()
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, separators=(',', ':')) + '\n').encode()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def make_adverse(specimen):
    index = SPECIMENS.index(specimen) + 1
    rows, chunks, offset = [], [], 0
    for i, (pos, frames, delta, mask) in enumerate(zip(
            (0, 20, 10, 25, 40, 48), (10, 10, 10, 10, 4, 4),
            (0, 1, 3, 5, 7, 10), (0, 1, 2, 4, 0x80000000, 0))):
        rows.append(dict(sequence=i+1, device_position=pos, qpc_position=2**63-1-i,
                         frames=frames, flag_mask=mask, acquisition_ticks=ORIGIN+delta,
                         raw_frame_offset=offset))
        chunks.append(bytes(frames*4) if mask & 2 else b''.join(
            struct.pack('<hh', index*100+n+1, -index*100-n-1) for n in range(offset, offset+frames)))
        offset += frames
    pcm = b''.join(chunks)
    receipt = dict(schema='usb-audio-capture-direct-v3', toolVersion='1.4.0-packet-trace-overlay',
                   error=None, packetCount=6, capturedFrames=48, bytesWritten=len(pcm),
                   rawPath='capture.raw', rawSha256=sha(pcm), discontinuityPacketCount=1,
                   silentPacketCount=1, timestampErrorPacketCount=1, strictOutcome='FAIL',
                   recordingDisposition='PASS', **COUNTERS,
                   waveFormat=dict(encoding='Pcm', sampleRate=48000, channels=2, bitsPerSample=16, blockAlign=4),
                   packetTrace=dict(schema='usb-audio-packet-trace-v1', complete=True,
                   outcome='COMPLETE-RECORDED-ROWS', error=None, capacity=6, observed_packets=6,
                   stored_packets=6, overflow_packets=0, stored_frames=48, capture_packets=6,
                   capture_frames=48, stopwatch_frequency=3000000, trace_file='capture.packets.jsonl',
                   raw_sha256=sha(pcm), trace_sha256=sha(b''.join(map(encoded, rows)))))
    return pcm, rows, receipt


def write_recording(root, pcm, rows, receipt):
    trace = b''.join(map(encoded, rows))
    receipt['rawSha256'] = receipt['packetTrace']['raw_sha256'] = sha(pcm)
    receipt['packetTrace']['trace_sha256'] = sha(trace)
    (root / 'capture.raw').write_bytes(pcm)
    (root / 'capture.packets.jsonl').write_bytes(trace)
    (root / 'recorder.json').write_bytes(encoded(receipt))


def self_check(population):
    for name, pin in PINS.items():
        need(blob(population / name) == pin, 'source pin mismatch: ' + name)
    results = []
    def run(name, *args, refusal=None):
        p = subprocess.run([sys.executable, str(population / name), *map(str, args)],
                           capture_output=True, text=True, timeout=30)
        if refusal:
            need(p.returncode == 2 and not p.stdout and refusal in p.stderr, 'wrong refusal: ' + p.stderr)
            return None
        need(p.returncode == 0, p.stderr)
        return json.loads(p.stdout)
    with tempfile.TemporaryDirectory(prefix='coherent-paired-') as td:
        for specimen in SPECIMENS:
            root = Path(td) / specimen
            root.mkdir()
            pcm, rows, receipt = make_adverse(specimen)
            rp = root / 'recorder.json'
            def record(case):
                results.append(dict(specimen=specimen, case=case, result='PASS'))
            write_recording(root, pcm, rows, receipt)
            a = run('normalize_trace.py', rp, root / 'normalized')
            c = run('recorder_consistency.py', rp)
            normalized = (root / 'normalized' / 'host-capture-log.jsonl').read_bytes()
            packets = [json.loads(line) for line in normalized.splitlines()]
            need(c['outcome'] == 'CONSISTENT-SUBMITTED-BYTES-ONLY' and c['physical'] == a['physical'] == 'HOLD'
                 and c['historical_position_counters'] == COUNTERS and c['silent_zero_frames'] == 10
                 and c['frames'] == a['frames'] == 48 and c['original_strict_outcome'] == a['original_strict_outcome'] == 'FAIL'
                 and c['raw_pcm_sha256'] == a['raw_pcm_sha256'] == sha(pcm)
                 and c['normalized_sha256'] == a['normalized_sha256'] == sha(normalized)
                 and c['recorder_receipt_sha256'] == a['recorder_receipt_sha256'] == sha(rp.read_bytes())
                 and [p['t_us'] for p in packets] == [0, 0, 1, 1, 2, 3]
                 and [p['flags'] for p in packets] == [[], ['DATA_DISCONTINUITY'], ['SILENT'],
                     ['TIMESTAMP_ERROR'], ['UNKNOWN_MASK_80000000'], []], 'coherent baseline mismatch')
            record('coherent-adverse-normalization-and-consistency')
            receipt['strictOutcome'] = 'PASS'
            write_recording(root, pcm, rows, receipt)
            run('recorder_consistency.py', rp, refusal='strict verdict contradicts')
            record('forged-strict-PASS-refused')
            receipt['strictOutcome'] = 'FAIL'
            receipt['devicePositionGapFrames'] += 1
            write_recording(root, pcm, rows, receipt)
            run('recorder_consistency.py', rp, refusal='historical recorder counter mismatch')
            record('forged-counter-refused')
            receipt['devicePositionGapFrames'] -= 1
            altered = pcm[:80] + b'\x01' + pcm[81:]
            write_recording(root, altered, rows, receipt)
            run('normalize_trace.py', rp, root / 'altered')
            run('recorder_consistency.py', rp, refusal='SILENT packet contains nonzero')
            record('rehashed-nonzero-SILENT-refused')
            write_recording(root, pcm, rows, receipt)
            need(sha(rp.read_bytes()) == a['recorder_receipt_sha256'], 'restoration mismatch')
            record('byte-exact-baseline-restoration')
    return dict(result='PASS', scope='synthetic recorder-side CLI controls only; no STATUS, intake, binder, trust or custody execution',
                physical='HOLD', python=sys.version.split()[0], pins=PINS, controls=len(results), results=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('population', type=Path)
    print(json.dumps(self_check(parser.parse_args().population.resolve()), indent=2))
