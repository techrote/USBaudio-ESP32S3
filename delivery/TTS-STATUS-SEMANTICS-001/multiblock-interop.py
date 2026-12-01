#!/usr/bin/env python3
"""Exact-pinned normalization -> WAV custody CLI regression; synthetic, no USB."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import wave

PINS = ('c1cfe9e16560753de7a64ff8bdbff3d34d50cb48',
        '061e3c03eafb7ce8e7d18b2be5333ea6f26dda08')
PROFILES = [('TTS-01-microvox', '80C1', 15375585996),
            ('TTS-02-lpc-speak', '80C2', 15374352385),
            ('TTS-03-neurovox', '80C3', 15374292590),
            ('TTS-04-polyglot', '80C4', 15375211324)]
BLOCK = 1048576


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(path):
    data = path.read_bytes()
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def enc(obj):
    return (json.dumps(obj, separators=(',', ':')) + '\n').encode()


def run(tool, *args, refusal=None):
    p = subprocess.run([sys.executable, str(tool), *map(str, args)],
                       capture_output=True, text=True, timeout=30)
    if refusal:
        need(p.returncode == 2 and not p.stdout and refusal in p.stderr,
             'unexpected refusal: ' + p.stdout + p.stderr)
        return
    need(p.returncode == 0, 'CLI failed: ' + p.stderr)
    return json.loads(p.stdout)


def fixture(adapter, witness):
    need(tuple(map(blob, (adapter, witness))) == PINS, 'input blob mismatch')
    results = []
    with tempfile.TemporaryDirectory(prefix='tts-multiblock-') as tmp:
        for (specimen, pid, artifact), size in zip(PROFILES, (BLOCK-4, BLOCK, BLOCK+4, 2*BLOCK+4)):
            d = Path(tmp) / (pid + '-' + str(size))
            d.mkdir()
            frames = size // 4
            pcm = b''.join(struct.pack('<hh', n % 30001, -(n % 30001)) for n in range(frames))
            (d/'capture.raw').write_bytes(pcm)
            rows = [dict(sequence=i+1, device_position=pos, qpc_position=pos,
                         frames=min(480, frames-pos), flag_mask=int(i == 0),
                         acquisition_ticks=pos*100, raw_frame_offset=pos)
                    for i, pos in enumerate(range(0, frames, 480))]
            trace = b''.join(map(enc, rows))
            (d/'capture.packets.jsonl').write_bytes(trace)
            rec = dict(schema='usb-audio-capture-direct-v3', toolVersion='1.4.0-packet-trace-overlay',
                       error=None, packetCount=len(rows), capturedFrames=frames, bytesWritten=size,
                       rawPath='capture.raw', wavPath='capture.wav', rawSha256=sha(pcm),
                       discontinuityPacketCount=1, silentPacketCount=0, timestampErrorPacketCount=0,
                       strictOutcome='FAIL', recordingDisposition='SYNTHETIC',
                       waveFormat=dict(encoding='Pcm', sampleRate=48000, channels=2,
                                       bitsPerSample=16, blockAlign=4), packetTrace=dict(
                       schema='usb-audio-packet-trace-v1', complete=True, outcome='COMPLETE-RECORDED-ROWS',
                       error=None, capacity=len(rows), observed_packets=len(rows), stored_packets=len(rows),
                       overflow_packets=0, stored_frames=frames, capture_packets=len(rows),
                       capture_frames=frames, stopwatch_frequency=4800000, trace_file='capture.packets.jsonl',
                       raw_sha256=sha(pcm), trace_sha256=sha(trace)))
            rp = d/'recorder.json'
            rp.write_bytes(enc(rec))
            a = run(adapter, rp, d/'normalized')
            cp = d/'normalized'/'normalization-receipt.json'
            log = (d/'normalized'/'host-capture-log.jsonl').read_bytes()
            need(a == json.loads(cp.read_bytes()) and a['frames'] == frames and a['rows'] == len(rows)
                 and a['normalized_sha256'] == sha(log) and a['original_strict_outcome'] == 'FAIL',
                 'adapter output mismatch')
            (d/'log.jsonl').write_bytes(log)
            cdc = b'SYNTHETIC NOT A STATUS TRANSCRIPT\n'
            (d/'cdc.jsonl').write_bytes(cdc)
            identity = dict(candidate='749df2948312c275be0d911df18d62a3a3a61b3e', vid='303A',
                            pid=pid, artifact=artifact)
            speech = dict(specimen=specimen, identity=identity, evidence={})
            for role, name in [('host-capture-log', 'log.jsonl'), ('cdc-transcript', 'cdc.jsonl')]:
                speech['evidence'][role] = dict(file=name, sha256=sha((d/name).read_bytes()))
            sp, ep, wp = d/'speech.json', d/'envelope.json', d/'capture.wav'
            ep.write_bytes(enc(dict(identity, specimen=specimen, capture_log_sha256=sha(log),
                                    transcript_sha256=sha(cdc), packets=list(map(json.loads, log.splitlines())),
                                    status=[])))

            def wav(data):
                with wave.open(str(wp), 'wb') as w:
                    w.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                    w.writeframes(data)
                with wave.open(str(wp), 'rb') as w:
                    need(w.readframes(frames) == data, 'independent wave readback mismatch')
                speech['evidence']['capture-wav'] = dict(file=wp.name, sha256=sha(wp.read_bytes()))
                sp.write_bytes(enc(speech))

            wav(pcm)
            q = run(witness, rp, cp, sp, ep)
            need(q['result'] == 'PAYLOAD-EQUALITY-ONLY' and q['physical'] == 'HOLD'
                 and q['frames'] == frames and q['original_strict_outcome'] == 'FAIL'
                 and q['raw_pcm_sha256'] == sha(pcm) and q['wav_sha256'] == sha(wp.read_bytes()),
                 'custody result mismatch')
            offsets = sorted({0, min(size-1, BLOCK-1), min(size-1, BLOCK), size-1})
            for offset in offsets:
                bad = bytearray(pcm)
                bad[offset] ^= 1
                wav(bytes(bad))  # rehash independently; require payload mismatch, not hash mismatch
                run(witness, rp, cp, sp, ep, refusal='PCM payload mismatch')
            results.append(dict(specimen=specimen, pcm_bytes=size, packet_rows=len(rows),
                                raw_sha256=sha(pcm), mutations_refused=offsets))
    return dict(result='PASS', scope='synthetic native adapter and custody CLIs only', physical='HOLD',
                python=sys.version.split()[0], dependency_blobs=list(PINS), cases=len(results),
                substitutions_refused=sum(len(r['mutations_refused']) for r in results), results=results)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('adapter', type=Path)
    p.add_argument('witness', type=Path)
    a = p.parse_args()
    print(json.dumps(fixture(a.adapter.resolve(), a.witness.resolve()), indent=2))
