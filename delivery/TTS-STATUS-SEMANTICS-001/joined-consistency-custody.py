#!/usr/bin/env python3
"""Synthetic joint recorder consistency, intake and PCM custody CLI-entry-point regression; no USB."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import contextlib
import io
import runpy
import sys
import tempfile
import wave

PINS = dict(normalize_trace='c1cfe9e16560753de7a64ff8bdbff3d34d50cb48',
            recorder_consistency='bc1a042bb083385c62d69c6f14204557e6a338eb',
            validate='504aec4ce95e0042c8ac395eb108415a75f984c9',
            wav_payload_witness='061e3c03eafb7ce8e7d18b2be5333ea6f26dda08')
SPECIMENS = ('TTS-01-microvox', 'TTS-02-lpc-speak', 'TTS-03-neurovox', 'TTS-04-polyglot')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def blob(path):
    b = path.read_bytes()
    return hashlib.sha1(f'blob {len(b)}\0'.encode() + b).hexdigest()


def encoded(obj):
    return (json.dumps(obj, separators=(',', ':')) + '\n').encode()


def main(population, intake, witness):
    paths = dict(normalize_trace=population / 'normalize_trace.py',
                 recorder_consistency=population / 'recorder_consistency.py',
                 validate=intake, wav_payload_witness=witness)
    for name, path in paths.items():
        need(blob(path) == PINS[name], 'source blob mismatch: ' + name)
    results = []
    cli_calls = 0

    def run(name, *args, refusal=None):
        nonlocal cli_calls
        # Execute actual __main__ entry points in-process to avoid per-process startup cost.
        stdout, stderr = io.StringIO(), io.StringIO()
        old_argv, old_path = sys.argv, sys.path[:]
        status = 0
        try:
            sys.argv = [str(paths[name]), *map(str, args)]
            sys.path.insert(0, str(population))
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    runpy.run_path(str(paths[name]), run_name='__main__')
                except SystemExit as exc:
                    status = exc.code or 0
        finally:
            sys.argv, sys.path[:] = old_argv, old_path
        cli_calls += 1
        if refusal is not None:
            need(status == 2 and not stdout.getvalue() and refusal in stderr.getvalue(),
                 'wrong refusal: ' + name + ': ' + stderr.getvalue())
            return None
        need(status == 0, name + ': ' + stderr.getvalue())
        return json.loads(stdout.getvalue())

    with tempfile.TemporaryDirectory(prefix='synthetic-joint-') as td:
        for index, specimen in enumerate(SPECIMENS, 1):
            for adverse in (False, True):
                scenario = 'adverse' if adverse else 'clean'
                d = Path(td) / (specimen + '-' + scenario)
                d.mkdir()
                def record(case, **kw):
                    results.append(dict(specimen=specimen, scenario=scenario, case=case, result='PASS', **kw))
                sizes = (10, 10, 10, 10, 4, 4)
                positions = (0, 20, 10, 25, 40, 48) if adverse else (0, 10, 20, 30, 40, 44)
                masks = (0, 1, 2, 4, 0x80000000, 0) if adverse else (0,) * 6
                counters = dict(devicePositionDiscontinuityCount=4 if adverse else 0,
                                devicePositionGapFrames=34 if adverse else 0,
                                devicePositionOverlapFrames=20 if adverse else 0,
                                firstDevicePosition=0, lastDevicePositionEnd=52 if adverse else 48)
                verdict = 'FAIL' if adverse else 'PASS'
                rows, chunks, offset = [], [], 0
                for i, (pos, n, mask) in enumerate(zip(positions, sizes, masks), 1):
                    rows.append(dict(sequence=i, device_position=pos, qpc_position=2**63-1-i,
                                     frames=n, flag_mask=mask, acquisition_ticks=2**63-100+i,
                                     raw_frame_offset=offset))
                    chunks.append(bytes(n*4) if mask & 2 else b''.join(
                        struct.pack('<hh', index*100+j+1, -index*100-j-1) for j in range(offset, offset+n)))
                    offset += n
                pcm = b''.join(chunks)
                raw, trace, recorder = (d / x for x in ('capture.raw', 'capture.packets.jsonl', 'recorder.json'))
                trace.write_bytes(b''.join(map(encoded, rows)))
                receipt = dict(schema='usb-audio-capture-direct-v3', toolVersion='1.4.0-packet-trace-overlay',
                               error=None, packetCount=6, capturedFrames=48, bytesWritten=192,
                               rawPath=raw.name, discontinuityPacketCount=int(adverse),
                               silentPacketCount=int(adverse), timestampErrorPacketCount=int(adverse),
                               strictOutcome=verdict, recordingDisposition='PASS', **counters,
                               waveFormat=dict(encoding='Pcm', sampleRate=48000, channels=2, bitsPerSample=16, blockAlign=4),
                               packetTrace=dict(schema='usb-audio-packet-trace-v1', complete=True,
                               outcome='COMPLETE-RECORDED-ROWS', error=None, capacity=6, observed_packets=6,
                               stored_packets=6, overflow_packets=0, stored_frames=48, capture_packets=6,
                               capture_frames=48, stopwatch_frequency=3000000, trace_file=trace.name,
                               trace_sha256=sha(trace.read_bytes())))
                def write_raw(data):
                    raw.write_bytes(data)
                    receipt['rawSha256'] = receipt['packetTrace']['raw_sha256'] = sha(data)
                    recorder.write_bytes(encoded(receipt))
                write_raw(pcm)
                speech = run('validate', 'template', specimen)
                speech.update(board_alias='SYNTHETIC', host_os='SYNTHETIC', capture_api='SYNTHETIC',
                              endpoint_alias='SYNTHETIC', observation='OWNER-REPORTED-INCONCLUSIVE')
                rp, ep, wav = d / 'speech.json', d / 'envelope.json', d / 'capture.wav'
                cdc = b'SYNTHETIC NO DEVICE OR CDC STATUS\n'
                for role, data in [('enumeration', b'SYNTHETIC NO DEVICE\n'),
                                   ('firmware-custody', b'SYNTHETIC NO FIRMWARE\n'), ('cdc-transcript', cdc)]:
                    file = d / (role + '.txt')
                    file.write_bytes(data)
                    speech['evidence'][role] = dict(file=file.name, sha256=sha(data))
                def write_wav(data):
                    with wave.open(str(wav), 'wb') as w:
                        w.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                        w.writeframes(data)
                    speech['evidence']['capture-wav'] = dict(file=wav.name, sha256=sha(wav.read_bytes()))
                    rp.write_bytes(encoded(speech))
                def normalize(tag):
                    out = d / tag
                    a = run('normalize_trace', recorder, out)
                    capture = (out / 'host-capture-log.jsonl').read_bytes()
                    log = d / 'capture-log.jsonl'
                    log.write_bytes(capture)
                    speech['evidence']['host-capture-log'] = dict(file=log.name, sha256=sha(capture))
                    ep.write_bytes(encoded(dict(specimen=specimen, **{k:speech['identity'][k] for k in
                        ('candidate','vid','pid','artifact')}, capture_log_sha256=sha(capture), transcript_sha256=sha(cdc))))
                    return a, out / 'normalization-receipt.json'
                a, cp = normalize('base')
                write_wav(pcm)
                c = run('recorder_consistency', recorder)
                i = run('validate', 'validate', rp)
                q = run('wav_payload_witness', recorder, cp, rp, ep)
                need(c['outcome'] == 'CONSISTENT-SUBMITTED-BYTES-ONLY' and c['historical_position_counters'] == counters
                     and c['silent_zero_frames'] == (10 if adverse else 0) and i['result'] == 'INTAKE-VALID'
                     and q['result'] == 'PAYLOAD-EQUALITY-ONLY' and all(x['physical'] == 'HOLD' and x['frames'] == 48 for x in (a,c,i,q))
                     and a['original_strict_outcome'] == c['original_strict_outcome'] == q['original_strict_outcome'] == verdict
                     and a['recorder_receipt_sha256'] == c['recorder_receipt_sha256'] == q['recorder_receipt_sha256'] == sha(recorder.read_bytes())
                     and a['raw_pcm_sha256'] == c['raw_pcm_sha256'] == q['raw_pcm_sha256'] == sha(pcm)
                     and a['normalized_sha256'] == c['normalized_sha256'] == speech['evidence']['host-capture-log']['sha256']
                     and q['wav_sha256'] == speech['evidence']['capture-wav']['sha256'], 'joined positive evidence mismatch')
                record('all-four-gates', original_strict_outcome=verdict, silent_frames=c['silent_zero_frames'], counters=counters)
                write_wav(bytes([pcm[0] ^ 1]) + pcm[1:])
                run('recorder_consistency', recorder)
                run('validate', 'validate', rp)
                run('wav_payload_witness', recorder, cp, rp, ep, refusal='PCM payload mismatch')
                record('rehashed-WAV-substitution-intake-and-consistency-admit-custody-refuses')
                write_wav(pcm)
                if adverse:
                    receipt['strictOutcome'] = 'PASS'
                    write_raw(pcm)
                    run('recorder_consistency', recorder, refusal='strict verdict contradicts')
                    record('forged-strict-PASS-refused')
                    receipt['strictOutcome'] = verdict
                    receipt['devicePositionGapFrames'] += 1
                    write_raw(pcm)
                    run('recorder_consistency', recorder, refusal='historical recorder counter mismatch')
                    record('forged-historical-counter-refused')
                    receipt['devicePositionGapFrames'] -= 1
                    altered = pcm[:80] + b'\x01' + pcm[81:]
                    write_raw(altered)
                    _, changed_cp = normalize('nonzero-silent')
                    write_wav(altered)
                    run('validate', 'validate', rp)
                    run('wav_payload_witness', recorder, changed_cp, rp, ep)
                    run('recorder_consistency', recorder, refusal='SILENT packet contains nonzero')
                    record('rehashed-matching-nonzero-SILENT-custody-admits-consistency-refuses')
    return dict(result='PASS', physical='HOLD', scope='synthetic four-gate in-process CLI-entry-point interoperability only; no valid STATUS/binder/semantic/trust run',
                python=sys.version.split()[0], dependency_blobs=PINS, controls=len(results), cli_calls=cli_calls, results=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('population', type=Path)
    parser.add_argument('intake', type=Path)
    parser.add_argument('witness', type=Path)
    args = parser.parse_args()
    print(json.dumps(main(args.population.resolve(), args.intake.resolve(), args.witness.resolve()), indent=2))
