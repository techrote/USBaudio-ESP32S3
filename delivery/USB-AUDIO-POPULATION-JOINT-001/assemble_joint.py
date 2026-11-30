"""Offline exact #38/#39 package join. No hardware or network."""
import html, io, json, re, shutil, struct, sys, tempfile, wave, zipfile
from pathlib import Path
from population_assembler import members, descriptor, require, sha
PINS=('beba2ec29bf2f75518e4585b80cbf94a408630b31a5a1ebd8f6f99648b9cc476','17c330d2b4bb92c768b234131be7769d2ee5ec9d6e33d3b07c707ac12ddb3994')
HEADS=('a2a1e172adaf7cc57eb27d408bbe761743f9bc58','749df2948312c275be0d911df18d62a3a3a61b3e')
def verify(z,m):
    names=members(z); rows={}
    for line in z.read(m).decode().splitlines():
        h,n=line.split('  ',1); require(n in names and n not in rows and sha(z.read(n))==h,'manifest '+n); rows[n]=h
    require(set(rows)|{m}==names and m not in rows,'manifest coverage'); rows[m]=sha(z.read(m)); return rows

def quiet(b):
    with wave.open(io.BytesIO(b)) as w:
        n=w.getnframes(); raw=w.readframes(n); require((w.getnchannels(),w.getsampwidth(),w.getframerate())==(2,2,48000) and n>0 and len(raw)==n*4,'PCM format'); samples=struct.unpack('<%dh'%(n*2),raw); buf=io.BytesIO()
        with wave.open(buf,'wb') as v: v.setparams(w.getparams()); v.writeframes(struct.pack('<%dh'%len(samples),*(int(s/8) for s in samples)))
    return buf.getvalue()

def build(pop,speech,out):
    require(not out.exists(),'output exists'); out.parent.mkdir(parents=True,exist_ok=True)
    for p,h in zip((pop,speech),PINS): require(sha(p.read_bytes())==h,'input package pin')
    rows=[]; gallery=[]; hashes={}
    with zipfile.ZipFile(pop) as a, zipfile.ZipFile(speech) as b, zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        def put(n,data):
            require(n not in hashes,'duplicate output'); info=zipfile.ZipInfo(n,(2026,11,30,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED; info._compresslevel=1; z.writestr(info,data); hashes[n]=sha(data)
        for group,src,m in [('population',a,'SHA256SUMS'),('speech',b,'SHA256SUMS.txt')]:
            for n in sorted(verify(src,m)): put(group+'/'+n,src.read(n))
        pr=json.loads(a.read('receipt.json')); sr=json.loads(b.read('receipt.json')); require(pr['source']==HEADS[0] and sr['candidate']==HEADS[1] and sr['population_source']==HEADS[0],'source pins'); require(len(pr['profiles'])==18 and len(sr['profiles'])==4,'profile count')
        for r in pr['profiles']:
            label=r['label']; outer=a.read('targets/'+label+'.zip'); expected=next(x['sha256'] for x in pr['artifacts'] if x['id']==r['artifact']); require(sha(outer)==expected,'target archive')
            with zipfile.ZipFile(io.BytesIO(outer)) as t:
                app=[n for n in members(t) if re.fullmatch(r'(syn_.*|fx\d+_uac)\.bin',n)]; require(len(app)==1,'app selection'); d=json.loads(t.read('descriptor-evidence.json' if label.startswith('SYN') else 'target-audit.json')); row=descriptor(d,t.read(app[0]),int(r['pid'],16)); require(all(row[k]==r[k] for k in row),'population descriptor receipt'); rows.append(dict(label=label,artifact=r['artifact'],**row))
        for r in sr['profiles']:
            label=r['specimen']; prefix='firmware/'+label+'/'; outer=b.read('original-ci/successor-'+str(r['artifact'])+'.zip'); require(sha(outer)==r['archive_sha256'],'speech archive')
            with zipfile.ZipFile(io.BytesIO(outer)) as t:
                members(t); app='flash/00010000-tts_specimen.bin'; data=t.read(app); require(data==b.read(prefix+app),'speech payload equality'); d=json.loads(t.read('identity-receipt.json')); offset=d['configuration_offset']; cfg=data[offset:offset+d['configuration_length']]; row=descriptor(dict(device_hex=d['device_hex'],configuration_hex=cfg.hex(),configuration_bytes=len(cfg)),data,int(r['pid'],16)); require(all(row[k]==r[k] for k in row if k in r),'speech descriptor receipt'); rows.append(dict(label=label,artifact=r['artifact'],**row))
        require(len({(r['vid'],r['pid']) for r in rows})==22,'combined collision')
        for n in sorted(a.namelist()):
            if n.endswith('.wav'):
                target='quiet/'+n; put(target,quiet(a.read(n))); gallery.append((n,target,'population/'+n))
        require(len(gallery)==103 and len(sr['native_wavs'])==150,'WAV count')
        for r in sr['native_wavs']: require(sha(b.read(r['original']))==r['original_sha256'] and sha(b.read(r['preview']))==r['preview_sha256'],'speech audio identity')
        receipt=dict(source_heads=HEADS,input_sha256=PINS,profiles=rows,population_original_wavs=103,new_quiet_previews=103,speech_original_wavs=150,speech_existing_quiet_previews=150,physical='NOT-RUN',disposition='Draft/HOLD',external_usb_allocation='HOLD',windows_browser='NOT-RUN')
        put('joint-receipt.json',(json.dumps(receipt,indent=2)+'\n').encode())
        put('index.html',('''<!doctype html><html lang="en"><meta charset="utf-8"><title>USB audio population — HOLD</title><style>body{font:16px system-ui;max-width:1000px;margin:2em auto;padding:1em}td{padding:8px;border-bottom:1px solid #ddd}audio{width:250px}</style><h1>USB audio: 16 independent specimens</h1><p>Offline only. Start with low system volume. New synth/FX previews are fixed 1/8 amplitude (−18 dB), not normalized. No autoplay. Originals and original galleries are retained and may be loud. No flash, driver or device operation.</p><p><a href="speech/index.html">Four speech engines — quiet previews</a> · <a href="population/index.html">Original synth/FX gallery (full level)</a> · <a href="joint-receipt.json">Exact identity ledger</a></p><p>All population physical gates, Windows browser playback, external USB ID allocation, independent acceptance, deployment and release remain HOLD or NOT-RUN. Extract to a short local path; do not flatten folders.</p><table>'''+''.join(f'<tr><td>{html.escape(n)}</td><td><audio controls preload="none" src="{html.escape(q,quote=True)}"></audio></td><td><a href="{html.escape(o,quote=True)}">Original (full level)</a></td></tr>' for n,q,o in gallery)+'</table></html>').encode()); put('SHA256SUMS',''.join(f'{h}  {n}\n' for n,h in sorted(hashes.items())).encode())
    with zipfile.ZipFile(out) as z, tempfile.TemporaryDirectory(prefix='USB audio clean ') as tmp:
        require(verify(z,'SHA256SUMS')==hashes,'final manifest'); root=Path(tmp)
        for n in sorted(hashes):
            p=root/n; p.parent.mkdir(parents=True,exist_ok=True)
            with z.open(n) as src,p.open('xb') as dst: shutil.copyfileobj(src,dst)
            require(sha(p.read_bytes())==hashes[n],'extracted hash')
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==set(hashes),'extracted file set')
    receipt.update(package_sha256=sha(out.read_bytes()),package_bytes=out.stat().st_size,clean_extract_files=len(hashes),max_relative_path=max(map(len,hashes)))
    out.with_suffix('.json').write_text(json.dumps(receipt,indent=2)+'\n'); print('PASS',len(rows),'distinct identities;',len(hashes),'clean-extracted files')
if __name__=='__main__': build(*map(Path,sys.argv[1:]))
