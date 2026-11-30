#!/usr/bin/env python3
"""Fault injection and manifest/preview inspection for the corrected evaluation."""
import assemble as a
import pathlib, zipfile, json, re, io, wave, struct, hashlib, sys
root=pathlib.Path(sys.argv[1]); inputs=pathlib.Path(sys.argv[2]); z=zipfile.ZipFile(root/'TTS-corrected-HOLD.zip'); receipt=json.loads(z.read('receipt.json')); entries=dict(line.split('  ',1)[::-1] for line in z.read('SHA256SUMS.txt').decode().splitlines()); a.req(set(entries)==set(z.namelist())-{'SHA256SUMS.txt'},'manifest coverage'); a.req(all(a.sha(z.read(k))==v for k,v in entries.items()),'manifest hash'); links=re.findall(r'(?:src|href)="([^"]+)"',z.read('index.html').decode()); a.req(all(k in entries for k in links),'gallery links');
for row in receipt['native_wavs']:
    with wave.open(io.BytesIO(z.read(row['preview']))) as w, wave.open(io.BytesIO(z.read(row['original']))) as v:
        a.req(w.getparams()==v.getparams(),'preview format'); n=w.getnframes(); orig=struct.unpack('<%dh'%n,v.readframes(n)); pre=struct.unpack('<%dh'%n,w.readframes(n)); a.req(all(int(o/8)==p for o,p in zip(orig,pre)),'preview attenuation'); a.req(max(map(abs,pre))<=4095,'preview peak')
neg=[]
def reject(name,fn):
    try: fn()
    except ValueError: neg.append(name)
    else: raise RuntimeError(name+' unexpectedly passed')
for name,paths in [('traversal',['../bad']),('drive',['C:/bad']),('duplicate',['x','x']),('case',['x','X']),('file parent',['x','x/y']),('file child',['x/y','x']),('reserved',['NUL.txt']),('trailing dot',['bad.'])]: reject(name,lambda paths=paths:a.safe(paths))
for name,pin,oi,ni,d in a.ROWS:
    with zipfile.ZipFile(inputs/f'github-actions-artifact-{oi}.zip') as o,zipfile.ZipFile(inputs/f'github-actions-artifact-{ni}.zip') as n:
        x=o.read('flash/00000000-bootloader.bin'); y=n.read('flash/00000000-bootloader.bin'); a.boot_compare(x,y)
        bad=bytearray(y); bad[100]^=1; reject(name+' corrupt image',lambda:a.boot_compare(x,bytes(bad)))
        # Recalculate valid integrity trailer after unrelated payload mutation; still reject semantic drift.
        bad[-33]^=1; bad[-32:]=hashlib.sha256(bad[:-32]).digest(); a.esp_image(bad); reject(name+' valid but different boot payload',lambda:a.boot_compare(x,bytes(bad)))
        app=n.read('flash/00010000-tts_specimen.bin'); pid=int(json.loads(n.read('overlay.json'))['new_pid'],16); d,c=a.desc(app,pid); reject(name+' old PID',lambda:a.desc(app,pid-16)); reject(name+' duplicate descriptor',lambda:a.desc(app+d,pid))
result={'manifest_entries':len(entries),'gallery_links':len(links),'attenuation_pairs':len(receipt['native_wavs']),'negative_controls_passed':len(neg),'controls':neg}; (root/'additional-checks.json').write_text(json.dumps(result,indent=2)+'\n'); print(result)
