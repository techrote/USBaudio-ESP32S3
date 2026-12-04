#!/usr/bin/env python3
"""Package an offline, browser-openable audition collection with original WAVs."""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import shutil
import zipfile
from pathlib import Path

DESCRIPTIONS={
 'SYN-01A':'Dual polyBLEP oscillators, resonant filtering, two envelopes and eight voices. Bass, lead, pad and plucked colors.',
 'SYN-01B':'Four original harmonic shapes across seven bandlimited banks. Fixed-point phases, interpolation and evolving waveform morphs.',
 'SYN-02A':'Four operators, four phase-modulation routings and six voices. Electric keys, bells, bass, metallic percussion and slow clouds.',
 'SYN-03A':'Four resonant objects with up to sixteen modes each. Glass, copper, wood, wire and imaginary plates.',
 'SYN-03B':'Six passive fractional-delay strings with different pick positions, loss filters and body colors. No sample playback.',
 'SYN-04A':'A seeded sixteen-cell population organizes eight three-partial voices. Controllable density, disturbance, scale and stereo spread.'}
COLORS=['#edb47b','#a9b8ff','#d5a0df','#8bd2dc','#a3cc9b','#e1be80']


def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--zip',type=Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r=json.loads((a.input/'receipt.json').read_text());cards=[]
    audit=json.loads((a.input/'audio-analysis.json').read_text())
    if r['status']!='PASS' or audit['status']!='PASS' or audit['source_commit']!=r['source_commit']:
        raise ValueError('audition requires passing source-matched render and independent PCM receipts')
    audited={(row['specimen'],row['preset']):row['sha256'] for row in audit['renders'] if row['status']=='PASS'}
    for index,spec in enumerate(r['specimens']):
        dest=a.out/spec['id'];dest.mkdir(exist_ok=True)
        options=[];tracks=[]
        for item in spec['audio']:
            original=a.input/item['path'];target=dest/original.name;shutil.copy2(original,target)
            if hashlib.sha256(target.read_bytes()).hexdigest()!=item['sha256'] or audited.get((spec['id'],item['preset']))!=item['sha256']:
                raise ValueError('audition audio hash lacks matching independent audit')
            relative=target.relative_to(a.out).as_posix()
            options.append(f'<option value="{html.escape(relative)}">{item["preset"]+1:02d} · {html.escape(item["name"])}</option>')
            tracks.append(f'<a href="{html.escape(relative)}" download>{html.escape(item["name"])}</a>')
        if not options:
            raise ValueError('each specimen requires at least one audition')
        first=spec['audio'][0]['path']
        cards.append(f'''<article style="--accent:{COLORS[index]}" data-id="{spec['id']}">
<div class="label">{spec['id']} <span>{html.escape(spec['family'])}</span></div>
<h2>{html.escape(spec['name'])}</h2><p>{DESCRIPTIONS[spec['id']]}</p>
<label for="p{index}">Choose a patch</label><select id="p{index}">{''.join(options)}</select>
<audio controls preload="none" src="{html.escape(first)}"></audio>
<div class="track-meta">{spec['audio'][0]['frames']/48000:g} seconds · original levels · stereo PCM16</div>
<details><summary>Download individual WAVs</summary><div class="downloads">{''.join(tracks)}</div></details>
</article>''')
    page='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Small Machines / USB Instrument Audition</title><style>
:root{color-scheme:dark;font-family:Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;background:#101318;color:#ebedf2}*{box-sizing:border-box}body{margin:0}main{max-width:1280px;margin:auto;padding:52px 32px 56px}header{max-width:980px;margin-bottom:36px}.eyebrow{text-transform:uppercase;letter-spacing:.18em;color:#94a4bb;font-size:12px;font-weight:700}h1{font-size:clamp(36px,5vw,64px);line-height:1.05;letter-spacing:-.045em;margin:18px 0}header p{font-size:17px;line-height:1.65;color:#b8c2d0;max-width:760px}.badge{display:inline-block;border:1px solid #425064;border-radius:100px;padding:6px 12px;font-size:12px;color:#c1cfdd;margin-right:6px}.toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:18px;margin-top:24px}button{border:1px solid #48586b;background:#202a36;color:#edf3fa;border-radius:8px;padding:10px 15px;cursor:pointer}button:hover{background:#324054}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}article{background:#1a2029;border:1px solid #323b47;border-top:3px solid var(--accent);border-radius:14px;padding:24px;min-width:0}.label{color:var(--accent);font-size:11px;font-weight:750;letter-spacing:.07em;display:flex;gap:8px;justify-content:space-between}.label span{color:#aeb9c6;font-weight:500;letter-spacing:0}h2{font-size:26px;letter-spacing:-.025em;margin:18px 0 10px}article p{font-size:14px;color:#afbac9;line-height:1.6;min-height:90px}label{display:block;color:#95a4b6;font-size:12px;margin:20px 0 8px}select{width:100%;color:#e7edf6;background:#111720;border:1px solid #455267;border-radius:7px;padding:10px;font-size:13px}audio{display:block;width:100%;height:38px;margin-top:17px}.track-meta{font-size:11px;color:#8d9caf;margin:10px 0 18px}summary{font-size:12px;color:var(--accent);cursor:pointer}.downloads{display:flex;flex-direction:column;gap:8px;margin-top:13px}a{color:#bcd4f3;text-decoration-thickness:1px;text-underline-offset:3px}.downloads a{font-size:12px}.notes{color:#a6b2c3;font-size:13px;line-height:1.7;margin-top:32px;padding-top:22px;border-top:1px solid #343f4b}.notes strong{color:#dde4ee}.source{overflow-wrap:anywhere;font-family:ui-monospace,monospace;font-size:11px;color:#8999ae}@media(max-width:1020px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:640px){main{padding:30px 18px}.grid{grid-template-columns:1fr}article p{min-height:auto}.label{font-size:10px}}
</style></head><body><main><header><div class="eyebrow">USBaudio–ESP32S3 / First instrument population</div>
<h1>Small machines.<br>Six different voices.</h1>
<p>A patch-by-patch audition of six independent embedded instruments. Choose a sound, press play and compare the synthesis families. All audio is generated by the actual portable instrument engines.</p>
<span class="badge">31 deterministic renders</span><span class="badge">48 kHz stereo</span><span class="badge">Draft / HOLD</span>
<div class="toolbar"><button id="stop">Stop all</button><span style="color:#95a4b6;font-size:12px">One instrument plays at a time. No autoplay.</span></div></header>
<section class="grid">'''+''.join(cards)+'''</section><section class="notes">
<strong>What you are hearing:</strong> native/offline PCM, with the original conservative instrument levels. These are not recordings from a USB-connected ESP32-S3. No subjective listening assessment is claimed. Level and waveform checks are available in <a href="audio-analysis.json">the independent audio audit</a>.<br>
<strong>Next physical gate:</strong> owner-selected firmware installation, Windows enumeration, uninterrupted capture and simultaneous MIDI/audio admission. No board was accessed for this collection.<br>
<strong>Replay:</strong> all patches use seed 20261128; see <a href="receipt.json">source identities, audio hashes and generation settings</a>. Each source specimen includes its own presets and note/control documentation.
<p class="source">Source: '''+html.escape(r['source_commit'])+'''</p></section></main>
<script>
const players=[...document.querySelectorAll('audio')];
players.forEach(player=>{player.volume=.65;player.addEventListener('play',()=>players.forEach(other=>{if(other!==player)other.pause()}))});
document.querySelectorAll('article').forEach(card=>{const player=card.querySelector('audio');card.querySelector('select').addEventListener('change',e=>{player.pause();player.src=e.target.value;player.load()})});
document.getElementById('stop').addEventListener('click',()=>players.forEach(p=>{p.pause();p.currentTime=0}));
</script></body></html>'''
    (a.out/'index.html').write_text(page)
    shutil.copy2(a.input/'receipt.json',a.out/'receipt.json')
    shutil.copy2(a.input/'audio-analysis.json',a.out/'audio-analysis.json')
    (a.out/'OPEN-ME.txt').write_text('Extract the entire folder, then open index.html in Firefox, Edge or Chrome. WAV files also open directly in an ordinary media player. These are native/offline renders, not physical USB captures.\n')
    files=[]
    for f in sorted(a.out.rglob('*')):
        if f.is_file() and f.name!='SHA256SUMS':files.append((hashlib.sha256(f.read_bytes()).hexdigest(),f.relative_to(a.out).as_posix()))
    (a.out/'SHA256SUMS').write_text(''.join(h+'  '+name+'\n' for h,name in files))
    if a.zip:
        a.zip.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(a.zip,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in sorted(a.out.rglob('*')):
                if f.is_file():z.write(f,'usb-synth-audition/'+f.relative_to(a.out).as_posix())
    print(json.dumps({'specimens':len(cards),'wav_count':sum(len(s['audio']) for s in r['specimens']),'out':str(a.out),'zip':str(a.zip) if a.zip else None}))


if __name__=='__main__':main()
