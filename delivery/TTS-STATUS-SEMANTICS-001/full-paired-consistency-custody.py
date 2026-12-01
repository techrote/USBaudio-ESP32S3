#!/usr/bin/env python3
"""Synthetic full paired CLI witness with coherent recorder consistency and PCM/WAV custody."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

HERE = Path(__file__).resolve().parent
INTAKE = HERE.parent / 'TTS-CAPTURE-RECEIPT-001' / 'validate.py'
BINDER = HERE / 'bind_receipt.py'
SEMANTIC = HERE / 'semantics.cjs'
TRUST = HERE / 'position-trust.cjs'
FIXTURE = HERE / 'paired-fixture.cjs'
WITNESS = HERE / 'wav_payload_witness.py'
HELPER = HERE / 'coherent_paired_recorder.py'
CONSISTENCY = 'bc1a042bb083385c62d69c6f14204557e6a338eb'
PINS = {INTAKE: '504aec4ce95e0042c8ac395eb108415a75f984c9',
        BINDER: '7630c0e4f74843d56e32638cb7a7caa8d730b770',
        SEMANTIC: '4ccfd427cb895c15389fce5ceed55d803fc52d3e',
        TRUST: 'c33127fd8293a8fa99bdc33657ecccb0b88111ac',
        FIXTURE: '73739d51ca5ca696a4e57ac3ea5d90a533446fff',
        WITNESS: '061e3c03eafb7ce8e7d18b2be5333ea6f26dda08',
        HELPER: 'f36c02bdffe179356668d798b010cc3122a11acd'}
ADAPTER = 'c1cfe9e16560753de7a64ff8bdbff3d34d50cb48'
SPECIMENS = ('TTS-01-microvox', 'TTS-02-lpc-speak', 'TTS-03-neurovox', 'TTS-04-polyglot')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(path):
    b = path.read_bytes()
    return hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()


def encoded(obj):
    return (json.dumps(obj, separators=(',', ':')) + '\n').encode()


def run(args, expected=0, diagnostic=None):
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, timeout=30)
    need(p.returncode == expected, f'unexpected exit {p.returncode}: {p.stderr}')
    if expected:
        need(not p.stdout and diagnostic in p.stderr, 'wrong refusal: ' + p.stderr)
        return
    return json.loads(p.stdout)


def main(adapter):
    consistency = adapter.with_name('recorder_consistency.py')
    for path, pin in {**PINS, adapter: ADAPTER, consistency: CONSISTENCY}.items():
        need(blob(path) == pin, 'source blob mismatch: ' + str(path))
    from coherent_paired_recorder import make_adverse, write_recording, COUNTERS, ORIGIN
    results = []
    py = sys.executable
    def passed(specimen, case, **details):
        results.append(dict(specimen=specimen, case=case, result='PASS', **details))
    with tempfile.TemporaryDirectory(prefix='tts-interop-') as td:
        root = Path(td)
        for specimen in SPECIMENS:
            d = root / specimen
            d.mkdir()
            pcm, rows, receipt = make_adverse(specimen)
            trace = d / 'capture.packets.jsonl'
            recorder = d / 'recorder.json'
            origin = ORIGIN
            def write_recorder():
                write_recording(d, pcm, rows, receipt)
            write_recorder()
            out = d / 'normalized'
            a = run([py, adapter, recorder, out])
            capture = (out / 'host-capture-log.jsonl').read_bytes()
            packet_rows = [json.loads(line) for line in capture.splitlines()]
            consistency_result = run([py, consistency, recorder])
            need(consistency_result['outcome'] == 'CONSISTENT-SUBMITTED-BYTES-ONLY'
                 and consistency_result['physical'] == 'HOLD' and consistency_result['frames'] == 48
                 and consistency_result['silent_zero_frames'] == 10
                 and consistency_result['historical_position_counters'] == COUNTERS
                 and consistency_result['original_strict_outcome'] == 'FAIL'
                 and consistency_result['recorder_receipt_sha256'] == a['recorder_receipt_sha256']
                 and consistency_result['raw_pcm_sha256'] == a['raw_pcm_sha256']
                 and consistency_result['normalized_sha256'] == a['normalized_sha256']
                 and consistency_result['original_trace_sha256'] == a['original_trace_sha256'],
                 'recorder consistency/normalization mismatch')
            passed(specimen, 'coherent-adverse-recorder-consistency', counters=COUNTERS,
                   silent_zero_frames=10, original_strict_outcome='FAIL', physical='HOLD')
            need(a['normalized_sha256'] == sha(capture) and a['raw_pcm_sha256'] == sha(pcm)
                 and a['recorder_receipt_sha256'] == sha(recorder.read_bytes())
                 and a['original_trace_sha256'] == sha(trace.read_bytes())
                 and a['stopwatch_origin_ticks'] == str(origin) and a['original_strict_outcome'] == 'FAIL'
                 and a['physical'] == 'HOLD', 'normalization custody or original FAIL')
            need([p['t_us'] for p in packet_rows] == [0, 0, 1, 1, 2, 3]
                 and [p['flags'] for p in packet_rows] == [[], ['DATA_DISCONTINUITY'], ['SILENT'],
                     ['TIMESTAMP_ERROR'], ['UNKNOWN_MASK_80000000'], []], 'clock or flags')
            speech = run([py, INTAKE, 'template', specimen])
            speech.update(board_alias='SYNTHETIC', host_os='SYNTHETIC', capture_api='SYNTHETIC',
                          endpoint_alias='SYNTHETIC', observation='OWNER-REPORTED-INCONCLUSIVE')
            code = ('const f=require(process.argv[1]),c=require("node:crypto");'
                    'console.log(JSON.stringify(f.fixture(process.argv[2],JSON.parse(process.argv[3]),'
                    'x=>c.createHash("sha256").update(x).digest("hex"))))')
            f = run(['node', '-e', code, FIXTURE, specimen, json.dumps(speech['identity'])])
            files = {'enumeration': b'SYNTHETIC NO DEVICE\n', 'firmware-custody': b'SYNTHETIC NO FIRMWARE\n',
                     'cdc-transcript': f['cdc'].encode(), 'host-capture-log': capture}
            for role, data in files.items():
                path = d / (role + '.txt')
                path.write_bytes(data)
                speech['evidence'][role] = dict(file=path.name, sha256=sha(data))
            wav = d / 'capture.wav'
            rp, np = d / 'speech.json', d / 'speech-normalized.json'
            def write_wav(data):
                with wave.open(str(wav), 'wb') as w:
                    w.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                    w.writeframes(data)
                speech['evidence']['capture-wav'] = dict(file=wav.name, sha256=sha(wav.read_bytes()))
                rp.write_bytes(encoded(speech))
            write_wav(pcm)
            norm = f['normalized']
            norm.update(packets=packet_rows, capture_log_sha256=sha(capture))
            np.write_bytes(encoded(norm))
            intake = run([py, INTAKE, 'validate', rp])
            need(intake['result'] == 'INTAKE-VALID' and intake['physical'] == 'HOLD'
                 and intake['frames'] == 48, 'intake mismatch')
            b = run([py, BINDER, rp, np])
            s = run(['node', SEMANTIC, np])
            t = run(['node', TRUST, np])
            need(s['status_samples'] == 3 and len(s['intervals']) == 2
                 and s['intervals'][0]['generation_changed'] and s['intervals'][1]['session_changed']
                 and any(f.get('counter') == 'underflows' and f.get('delta') == 2 for f in s['findings'])
                 and any(f.get('kind') == 'histogram_snapshot_mismatch' for f in s['findings'])
                 and any(f.get('kind') == 'heap_snapshot_inconsistent' for f in s['findings']),
                 'valid adverse STATUS evidence missing')
            c = b['coverage']
            need(b['physical'] == s['physical'] == t['physical'] == 'HOLD' and b['wav_frames'] == 48
                 and b['normalized_sha256'] == sha(np.read_bytes()) and b['packet_sum_minus_wav_frames'] == 0
                 and b['evidence_sha256']['host-capture-log'] == a['normalized_sha256']
                 == s['source_hashes']['capture_log'] == t['source_hashes']['capture_log'], 'paired identity')
            need(c['unique_position_frames'] == 43 and c['repeated_position_frames'] == 5
                 and c['final_internal_gap_frames'] == 9 and c['arrival_forward_gap_frames'] == 19
                 and s['host_positions']['overlap_frames'] == 15, 'coverage mismatch')
            need(t['included_position_frames'] == 34 and t['excluded_position_frames'] == 14
                 and [(v['first_row'], v['last_row']) for v in t['runs']] == [(0, 2), (5, 5)]
                 and [v['reason'] for v in t['omitted_rows']] == ['timestamp-error', 'unclassified-flags'],
                 'position-confidence mismatch')
            passed(specimen, 'native-adapter-binder-semantic-trust', normalized_capture_sha256=sha(capture),
                   bound_normalized_sha256=b['normalized_sha256'], raw_arrival_gap=19, final_union_gap=9,
                   trusted_frames=34, excluded_position_frames=14)
            cp = out / 'normalization-receipt.json'
            q = run([py, WITNESS, recorder, cp, rp, np])
            need(q['result'] == 'PAYLOAD-EQUALITY-ONLY' and q['physical'] == 'HOLD'
                 and q['original_strict_outcome'] == 'FAIL' and q['frames'] == 48
                 and q['recorder_receipt_sha256'] == a['recorder_receipt_sha256']
                 and q['conversion_receipt_sha256'] == sha(cp.read_bytes())
                 and q['speech_receipt_sha256'] == b['receipt_sha256']
                 and q['normalized_sha256'] == b['normalized_sha256']
                 and q['raw_pcm_sha256'] == a['raw_pcm_sha256'] == sha(pcm)
                 and q['wav_sha256'] == b['evidence_sha256']['capture-wav']
                 and q['envelope_bytes'] == np.stat().st_size, 'joined custody mismatch')
            passed(specimen, 'full-paired-pcm-custody', raw_pcm_sha256=q['raw_pcm_sha256'],
                   wav_sha256=q['wav_sha256'], envelope_bytes=q['envelope_bytes'],
                   original_strict_outcome=q['original_strict_outcome'], physical='HOLD')
            need(q['raw_pcm_sha256'] == consistency_result['raw_pcm_sha256']
                 and q['recorder_receipt_sha256'] == consistency_result['recorder_receipt_sha256'],
                 'consistency/custody source mismatch')
            receipt['strictOutcome'] = 'PASS'
            write_recorder()
            run([py, consistency, recorder], 2, 'strict verdict contradicts')
            passed(specimen, 'forged-strict-PASS-refused-by-consistency')
            receipt['strictOutcome'] = 'FAIL'
            receipt['devicePositionGapFrames'] += 1
            write_recorder()
            run([py, consistency, recorder], 2, 'historical recorder counter mismatch')
            passed(specimen, 'forged-historical-counter-refused-by-consistency')
            receipt['devicePositionGapFrames'] -= 1
            altered = pcm[:80] + bytes([1]) + pcm[81:]
            write_recording(d, altered, rows, receipt)
            changed_out = d / 'nonzero-silent'
            changed = run([py, adapter, recorder, changed_out])
            changed_capture = (changed_out / 'host-capture-log.jsonl').read_bytes()
            need(changed_capture == capture, 'PCM-only mutation changed trace')
            write_wav(altered)
            admitted = run([py, WITNESS, recorder, changed_out / 'normalization-receipt.json', rp, np])
            need(admitted['raw_pcm_sha256'] == changed['raw_pcm_sha256'] == sha(altered)
                 and admitted['physical'] == 'HOLD', 'custody should preserve matching adverse bytes')
            run([py, consistency, recorder], 2, 'SILENT packet contains nonzero')
            passed(specimen, 'matching-rehashed-nonzero-SILENT-refused-by-consistency')
            write_recorder()
            write_wav(pcm)
            need(sha(recorder.read_bytes()) == a['recorder_receipt_sha256'], 'baseline not restored')
            # Existing tools intentionally make no raw PCM ↔ WAV custody assertion.
            swapped = b'\0' * len(pcm)
            need(sha(swapped) != sha(pcm), 'fixture audio must differ')
            write_wav(swapped)
            mismatch = run([py, BINDER, rp, np])
            need(mismatch['packet_sum_minus_wav_frames'] == 0 and mismatch['physical'] == 'HOLD'
                 and mismatch['result'] == 'TRACE-BINDING-ONLY', 'unexpected custody claim')
            passed(specimen, 'same-length-substituted-wav-limitation-witness',
                   raw_pcm_sha256=sha(pcm), substituted_pcm_sha256=sha(swapped), physical='HOLD')
            run([py, WITNESS, recorder, cp, rp, np], 2, 'PCM payload mismatch')
            passed(specimen, 'rehashed-substituted-wav-refused-by-custody')
            write_wav(pcm)
            bad_conversion = d / 'bad-conversion.json'
            forged = json.loads(cp.read_bytes())
            forged['original_strict_outcome'] = 'PASS'
            bad_conversion.write_bytes(encoded(forged))
            run([py, WITNESS, recorder, bad_conversion, rp, np], 2, 'original recorder verdict mismatch')
            passed(specimen, 'forged-recorder-verdict-refused-by-custody')
            # Mutate original rows and rehash to test semantic rather than hash rejection.
            for pos in (-1, 2**53):
                rows[3]['device_position'] = pos
                write_recorder()
                run([py, adapter, recorder, d / 'refused'], 2, 'cannot be represented losslessly')
                need(not (d / 'refused').exists(), 'refusal created output')
                passed(specimen, 'unrepresentable-position-refused', position=str(pos))
            rows[3]['device_position'] = 25
            receipt['packetTrace']['complete'] = False
            write_recorder()
            run([py, adapter, recorder, d / 'refused'], 2, 'incomplete or failed trace')
            need(not (d / 'refused').exists(), 'refusal created output')
            passed(specimen, 'incomplete-trace-refused')
    return dict(result='PASS', controls=len(results), scope='synthetic full paired recorder consistency, STATUS, trace, confidence and PCM custody CLI only', physical='HOLD',
                python=sys.version.split()[0], node=subprocess.check_output(['node', '--version'], text=True).strip(),
                adapter_blob=ADAPTER, consistency_blob=CONSISTENCY, helper_blob=PINS[HELPER], witness_blob=PINS[WITNESS], results=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('adapter', type=Path)
    print(json.dumps(main(parser.parse_args().adapter.resolve()), indent=2))
