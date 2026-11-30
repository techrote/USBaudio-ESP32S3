#!/usr/bin/env python3
"""Build a portable matched-stimulus preview collection from the frozen #39 delivery."""
import argparse
import hashlib
import html
import io
import json
import zipfile
from pathlib import Path

PIN = '17c330d2b4bb92c768b234131be7769d2ee5ec9d6e33d3b07c707ac12ddb3994'
CORPUS = '6148846e3682acaea86df306d147e44e06832924'
IDS = 'hello-world machine-voice seashells pangram signal-statement signal-question count-one-ten word-music vowel-words consonant-words punctuation long-phrase phoneme-vowels phoneme-consonants phoneme-diphthongs pitched-vowels-high pitched-vowels-low'.split()
COLS = [('MICROVOX','base/microvox-cmp-'), ('LPC-SPEAK','base/lpc-cmp-'), ('NEUROVOX contextual','neurovox/0-'), ('POLYGLOT base','polyglot/'), ('NEUROVOX small','neurovox/1-'), ('NEUROVOX static','neurovox/2-'), ('NEUROVOX randomized','neurovox/3-')]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def build(raw):
    require(sha(raw) == PIN, 'wrong frozen input package')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        receipt = json.loads(z.read('receipt.json'))
        rows = {r['preview']: r for r in receipt['native_wavs']}
        require(len(rows) == len(receipt['native_wavs']) == 150, 'duplicate or missing preview rows')
        out, table, ledger = {}, [], []
        for stimulus in IDS:
            cells = []
            for index, (label, prefix) in enumerate(COLS):
                source = 'audio-preview/' + prefix + stimulus + '.wav'
                row = rows[source]
                data = z.read(source)
                require(sha(data) == row['preview_sha256'], 'preview digest mismatch')
                name = f'audio/{stimulus}-{index}.wav'
                out[name] = data
                ledger.append(dict(stimulus=stimulus, engine=label, path=name, source=source, sha256=sha(data), original_sha256=row['original_sha256'], frames=row['frames']))
                cells.append(f'<td><audio controls preload="none" src="{name}"></audio></td>')
            table.append('<tr><th>'+html.escape(stimulus)+'</th>'+''.join(cells)+'</tr>')
    require(len(ledger) == 119, 'unexpected comparison size')
    out['receipt.json'] = (json.dumps(dict(input_sha256=PIN, corpus_git_blob=CORPUS, fixed_preview_gain=0.125, rows=ledger, physical='NOT-RUN'), indent=2)+'\n').encode()
    heads = ''.join('<th>'+html.escape(label)+'</th>' for label,_ in COLS)
    out['index.html'] = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Matched speech audition — HOLD</title><style>body{font:16px system-ui;margin:24px}th,td{padding:8px;border-bottom:1px solid #ccc}audio{width:180px}th{min-width:160px;text-align:left}table{border-collapse:collapse}</style><h1>Matched speech audition — HOLD</h1><p>Start at low volume. All files retain the original fixed 1/8 preview gain; no loudness matching, no autoplay. The final three columns are NEUROVOX research controls, not additional engines. Same stimulus ID does not imply identical phoneme timing or intelligibility. Native audio only; no physical or listening acceptance. <a href="receipt.json">Evidence ledger</a>.</p><table><thead><tr><th>Stimulus</th>'+heads+'</tr></thead><tbody>'+''.join(table)+'</tbody></table></html>').encode()
    out['SHA256SUMS.txt'] = ''.join(f'{sha(v)}  {k}\n' for k,v in sorted(out.items())).encode()
    return out

def main():
    p=argparse.ArgumentParser(); p.add_argument('input',type=Path); p.add_argument('output',type=Path); a=p.parse_args()
    require(a.input.resolve()!=a.output.resolve() and not a.output.exists(), 'output must be new')
    out=build(a.input.read_bytes())
    with zipfile.ZipFile(a.output,'x') as z:
        for k,v in sorted(out.items()):
            info=zipfile.ZipInfo(k,(2026,11,30,0,0,0)); z.writestr(info,v,compress_type=zipfile.ZIP_DEFLATED,compresslevel=5)
    with zipfile.ZipFile(a.output) as z:
        require(z.testzip() is None and set(z.namelist())==set(out) and all(z.read(k)==v for k,v in out.items()), 'output mismatch')
    print('PASS 17 matched stimuli, 68 primary and 51 control previews; output SHA256',sha(a.output.read_bytes()))

if __name__=='__main__':
    main()
