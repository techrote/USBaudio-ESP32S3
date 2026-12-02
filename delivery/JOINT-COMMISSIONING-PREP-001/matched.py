#!/usr/bin/env python3
"""Generate one optional in-place audition page; no WAV copying or firmware changes."""
import argparse
import hashlib
import html
import json
import zipfile
from pathlib import Path

PIN = '83ba31a110740296c90d54cf88a43cb3ef76398afaf88a2ce45d0ed27558d795'
IDS = 'hello-world machine-voice seashells pangram signal-statement signal-question count-one-ten word-music vowel-words consonant-words punctuation long-phrase phoneme-vowels phoneme-consonants phoneme-diphthongs pitched-vowels-high pitched-vowels-low'.split()
PRIMARY = [('MICROVOX','base/microvox-cmp-'), ('LPC-SPEAK','base/lpc-cmp-'), ('NEUROVOX contextual (firmware mode)','neurovox/0-'), ('POLYGLOT base','polyglot/')]
CONTROLS = [('NEUROVOX small','neurovox/1-'), ('NEUROVOX static','neurovox/2-'), ('NEUROVOX randomized','neurovox/3-')]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def page(raw):
    require(sha(raw) == PIN, 'wrong frozen speech input')
    import io
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        receipt = json.loads(z.read('receipt.json'))
        rows = {r['preview']: r for r in receipt['native_wavs']}
        require(len(rows) == len(receipt['native_wavs']) == 150, 'preview inventory mismatch')
        def table(columns):
            head = '<th scope="col">Stimulus</th>' + ''.join('<th scope="col">'+html.escape(label)+'</th>' for label,_ in columns)
            body = []
            for stimulus in IDS:
                cells = []
                for label,prefix in columns:
                    path = 'audio-preview/' + prefix + stimulus + '.wav'
                    row = rows[path]
                    require(sha(z.read(path)) == row['preview_sha256'], 'preview digest mismatch: '+path)
                    title = html.escape(label+' / '+stimulus, quote=True)
                    cells.append(f'<td><audio controls preload="none" aria-label="{title}" src="{path}"></audio><small>{row["frames"]/48000:.2f} s</small></td>')
                body.append('<tr><th scope="row">'+html.escape(stimulus)+'</th>'+''.join(cells)+'</tr>')
            return '<div class="scroll"><table><thead><tr>'+head+'</tr></thead><tbody>'+''.join(body)+'</tbody></table></div>'
        primary, controls = table(PRIMARY), table(CONTROLS)
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Conditioned speech comparison — HOLD</title><style>body{font:16px system-ui;margin:24px;line-height:1.5;background:#f7f8fa;color:#17212b}main{max-width:1280px;margin:auto}.scroll{overflow-x:auto}table{border-collapse:collapse;background:white;width:100%}th,td{padding:10px;border-bottom:1px solid #d8dfe6;text-align:left;vertical-align:top}thead{background:#e6ebf1}audio{width:180px;display:block}small{color:#475569}summary{cursor:pointer;font-weight:bold;margin:16px 0}a{color:#174a84}</style><main><p><a href="index.html">All speech recordings</a> · <a href="receipt.json">Source receipt</a></p><h1>Four-engine conditioned speech comparison</h1><p>Draft/HOLD. Start at low system volume. Every control plays an existing 1/8-amplitude preview, with no loudness normalization or autoplay. Compare the same stimulus horizontally. Durations and phoneme mapping may differ. Native renders are not physical capture or listening acceptance.</p><h2>Primary engines — 17 common stimuli</h2>'+primary+'<details><summary>NEUROVOX research controls (not separate firmware profiles)</summary>'+controls+'</details><p>POLYGLOT is the frozen qualified baseline; custom live commands remain HOLD. NEUROVOX mode 0 is the conditioned firmware mode. No hardware access, deployment or release.</p></main><script>document.addEventListener("play",e=>{if(e.target.tagName==="AUDIO")document.querySelectorAll("audio").forEach(a=>{if(a!==e.target)a.pause()})},true)</script></html>')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path, help='new HTML file to place at extracted speech root')
    a = p.parse_args()
    require(a.output.suffix.lower() == '.html' and not a.output.exists(), 'output must be a new HTML file')
    data = page(a.input.read_bytes()).encode('utf-8')
    with a.output.open('xb') as f:
        f.write(data)
    print('PASS: 68 primary + 51 research controls; HTML SHA256', sha(data))

if __name__ == '__main__':
    main()
