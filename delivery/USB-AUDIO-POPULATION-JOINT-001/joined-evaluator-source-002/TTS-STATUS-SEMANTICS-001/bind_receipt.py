#!/usr/bin/env python3
"""Bind strict trace exports to a corrected-PID intake; no physical admission."""
import argparse
import hashlib
import importlib.util
import json
import pathlib
import re
import random
import tempfile
import wave

LIMIT = 32 * 1024 * 1024
SAFE = 2**53 - 1
HERE = pathlib.Path(__file__).resolve().parent
INTAKE = HERE.parent / 'TTS-CAPTURE-RECEIPT-001' / 'validate.py'
INTAKE_SHA = 'd700c83df537d2026a05d9f07f4fae8bd8fb1ec1744042e4eaa2cf6549b2dbab'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_intake():
    need(digest(INTAKE.read_bytes()) == INTAKE_SHA, 'intake implementation pin')
    spec = importlib.util.spec_from_file_location('pinned_intake', INTAKE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pairs(items):
    result = {}
    for key, value in items:
        need(key not in result, 'duplicate JSON key: ' + key)
        result[key] = value
    return result


def bad_constant(value):
    raise ValueError('non-finite JSON constant: ' + value)


def decode(data):
    return json.loads(data.decode('utf-8'), object_pairs_hook=pairs, parse_constant=bad_constant)


def bounded(path, limit=LIMIT):
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    need(0 < len(data) <= limit, 'empty or oversized input')
    return data


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def uint(value):
    return type(value) is int and 0 <= value <= SAFE


def rows(data, maximum):
    # Strict UTF-8 JSONL export: no blank rows, no silently discarded records.
    lines = data.splitlines()
    need(0 < len(lines) <= maximum, 'trace row count')
    return [decode(line) for line in lines]


def status_rows(data):
    selected = []
    previous = -1
    for row in rows(data, 100000):
        need(type(row) is dict and set(row) == {'t_us', 'line'}, 'CDC row fields')
        t, line = row['t_us'], row['line']
        need(uint(t) and t >= previous and isinstance(line, str) and 0 < len(line) <= 4096 and '\n' not in line and '\r' not in line, 'CDC row value')
        previous = t
        if re.match(r'^OK id=[^\s]+ STATUS(?:\s|$)', line):
            need(not selected or t > selected[-1]['t_us'], 'STATUS timestamp not strictly increasing')
            selected.append(row)
    need(len(selected) >= 2, 'insufficient complete STATUS rows')
    return selected


def coverage(packets):
    groups = {}
    previous_t = previous_segment = -1
    high = None
    forward_events = forward_frames = late_rows = total = 0
    for p in packets:
        need(type(p) is dict and set(p) == {'t_us', 'segment', 'position', 'frames', 'flags'}, 'packet row fields')
        t, seg, pos, count, flags = (p[k] for k in ('t_us', 'segment', 'position', 'frames', 'flags'))
        need(all(uint(v) for v in (t, seg, pos, count)) and t >= previous_t and seg >= previous_segment and 0 < count <= 480000 and pos + count <= SAFE, 'packet row value/order')
        need(type(flags) is list and len(flags) <= 16 and all(isinstance(f, str) and re.fullmatch(r'[A-Z][A-Z0-9_]{0,39}', f) for f in flags) and len(flags) == len(set(flags)), 'packet flags')
        if seg != previous_segment:
            high = None
        if high is not None:
            if pos > high:
                forward_events += 1
                forward_frames += pos - high
            elif pos < high:
                late_rows += 1
        high = max(high if high is not None else pos, pos + count)
        groups.setdefault(seg, []).append((pos, pos + count))
        total += count
        previous_t, previous_segment = t, seg
    need(groups and len(packets) <= 1000000, 'packet row count')
    unique = missing = 0
    for intervals in groups.values():
        end = None
        for start, stop in sorted(intervals):
            if end is None or start > end:
                if end is not None:
                    missing += start - end
                unique += stop - start
            else:
                unique += max(0, stop - end)
            end = max(end if end is not None else start, stop)
    return dict(segments=len(groups), delivered_frame_sum=total, unique_position_frames=unique,
                repeated_position_frames=total - unique, final_internal_gap_frames=missing,
                arrival_forward_gap_events=forward_events, arrival_forward_gap_frames=forward_frames,
                arrival_below_high_water_rows=late_rows)


def bind(receipt_path, normalized_path):
    intake = load_intake()
    receipt_bytes = bounded(receipt_path, 65536)
    receipt = decode(receipt_bytes)
    result = intake.validate(receipt_path.parent, receipt)
    raw = {}
    for role in ('cdc-transcript', 'host-capture-log'):
        entry = receipt['evidence'][role]
        raw[role] = bounded(receipt_path.parent / entry['file'])
        need(digest(raw[role]) == entry['sha256'], 'trace hash changed: ' + role)
    data = bounded(normalized_path)
    norm = decode(data)
    expected = {k: receipt['identity'][k] for k in ('candidate', 'vid', 'pid', 'artifact')}
    expected.update(schema=1, specimen=receipt['specimen'], transcript_sha256=digest(raw['cdc-transcript']), capture_log_sha256=digest(raw['host-capture-log']))
    need(type(norm) is dict and set(norm) == set(expected) | {'status', 'packets'}, 'normalized fields')
    need(canonical({k: norm[k] for k in expected}) == canonical(expected), 'normalized identity/hash mismatch')
    statuses = status_rows(raw['cdc-transcript'])
    packets = rows(raw['host-capture-log'], 1000000)
    need(canonical(norm['status']) == canonical(statuses), 'normalized STATUS rows differ from raw export')
    need(canonical(norm['packets']) == canonical(packets), 'normalized packet rows differ from raw export')
    counts = coverage(packets)
    return dict(result='TRACE-BINDING-ONLY', physical='HOLD', specimen=result['specimen'],
                receipt_sha256=digest(receipt_bytes), normalized_sha256=digest(data),
                evidence_sha256={k: v['sha256'] for k, v in receipt['evidence'].items()},
                observation=result['observation'], status_rows=len(statuses), packet_rows=len(packets),
                coverage=counts, wav_frames=result['frames'],
                packet_sum_minus_wav_frames=counts['delivered_frame_sum'] - result['frames'],
                limitations='Strict submitted JSONL export only; not device provenance, STATUS field validation, real USB continuity, clock alignment or physical acceptance. A packet/WAV mismatch is a review finding, not automatically loss.')


def selftest():
    intake = load_intake()
    passed = 0
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        rp, np = root / 'receipt.json', root / 'normalized.json'
        for engine in intake.PINS:
            r = intake.template(engine)
            r.update(board_alias='synthetic', host_os='synthetic', capture_api='synthetic', endpoint_alias='synthetic', observation='OWNER-REPORTED-INCONCLUSIVE')
            status = [dict(t_us=1, line='OK id=1 STATUS synthetic=1'), dict(t_us=3, line='OK id=2 STATUS synthetic=2')]
            trace = [status[0], dict(t_us=2, line='STATUS'), status[1]]
            packets = [dict(t_us=i, segment=s, position=p, frames=n, flags=[]) for i, (s,p,n) in enumerate([(0,0,10),(0,20,10),(0,10,10),(0,25,10),(1,100,4),(1,108,4)])]
            for role in intake.ROLES:
                path = root / (role + ('.wav' if role == 'capture-wav' else '.txt'))
                if role == 'capture-wav':
                    with wave.open(str(path), 'wb') as w:
                        w.setparams((2,2,48000,0,'NONE','not compressed'))
                        w.writeframes(b'\0' * 4 * 48)
                elif role in ('cdc-transcript', 'host-capture-log'):
                    path.write_text(''.join(json.dumps(x)+'\n' for x in (trace if role == 'cdc-transcript' else packets)), encoding='utf-8')
                else:
                    path.write_bytes(b'synthetic evidence, not physical')
                r['evidence'][role] = dict(file=path.name, sha256=intake.sha_file(path))
            norm = {k:r['identity'][k] for k in ('candidate','vid','pid','artifact')}
            norm.update(schema=1,specimen=engine,transcript_sha256=r['evidence']['cdc-transcript']['sha256'],capture_log_sha256=r['evidence']['host-capture-log']['sha256'],status=status,packets=packets)
            rp.write_text(json.dumps(r), encoding='utf-8')
            np.write_text(json.dumps(norm), encoding='utf-8')
            out = bind(rp,np)
            need(out['coverage'] == dict(segments=2,delivered_frame_sum=48,unique_position_frames=43,repeated_position_frames=5,final_internal_gap_frames=4,arrival_forward_gap_events=2,arrival_forward_gap_frames=14,arrival_below_high_water_rows=2) and out['packet_sum_minus_wav_frames']==0 and out['physical']=='HOLD', 'coverage or identity fixture')
            passed += 1
        for mutation in (lambda n:n.update(pid='80B4'),lambda n:n.update(schema=True),lambda n:n.update(transcript_sha256='0'*64),lambda n:n['status'].pop(),lambda n:n['status'][0].update(t_us=0),lambda n:n['packets'].pop(),lambda n:n['packets'][0].update(flags=['X']),lambda n:n['packets'][0].update(position=True)):
            bad = json.loads(json.dumps(norm)); mutation(bad)
            np.write_text(json.dumps(bad), encoding='utf-8')
            try:
                bind(rp,np)
            except ValueError:
                passed += 1
            else:
                raise AssertionError('mutation admitted')
        np.write_text(json.dumps(norm), encoding='utf-8')
        (root/r['evidence']['host-capture-log']['file']).write_bytes(b'altered')
        try:
            bind(rp,np)
        except ValueError:
            passed += 1
        else:
            raise AssertionError('altered raw export admitted')
        for raw in (b'{"t_us":1,"t_us":2}', b'{"x":NaN}', b'\n'):
            try:
                rows(raw,10)
            except ValueError:
                passed += 1
            else:
                raise AssertionError('malformed raw row admitted')
    rng = random.Random(20261201)
    for _ in range(256):
        packets = []
        oracle = {}
        for seg in range(rng.randint(1, 4)):
            seen = set()
            for _ in range(rng.randint(1, 25)):
                pos, count = rng.randrange(50), rng.randint(1, 12)
                packets.append(dict(t_us=len(packets), segment=seg, position=pos, frames=count, flags=[]))
                seen.update(range(pos, pos + count))
            oracle[seg] = seen
        out = coverage(packets)
        total = sum(p['frames'] for p in packets)
        unique = sum(len(v) for v in oracle.values())
        missing = sum(max(v) - min(v) + 1 - len(v) for v in oracle.values())
        need((out['delivered_frame_sum'], out['unique_position_frames'], out['repeated_position_frames'], out['final_internal_gap_frames']) == (total, unique, total - unique, missing), 'interval union differs from frame-set oracle')
        passed += 1
    return dict(controls=passed,result='PASS',scope='synthetic binding and position accounting, no physical USB')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', nargs='?')
    parser.add_argument('normalized', nargs='?')
    args = parser.parse_args()
    try:
        if args.receipt == 'selftest' and args.normalized is None:
            out = selftest()
        else:
            need(args.receipt and args.normalized, 'provide receipt.json normalized.json or selftest')
            out = bind(pathlib.Path(args.receipt), pathlib.Path(args.normalized))
        print(json.dumps(out, indent=2))
    except (ValueError, KeyError, TypeError, OSError, EOFError, wave.Error) as exc:
        parser.exit(2, 'REJECTED: ' + str(exc) + '\n')
