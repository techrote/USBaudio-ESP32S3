#!/usr/bin/env python3
"""Reconstruct corrected speech evaluation from pinned CI archives; never flashes."""
import argparse, hashlib, html, io, json, pathlib, re, stat, tempfile, wave, zipfile, struct
H='749df2948312c275be0d911df18d62a3a3a61b3e'
IDF='880a203ae603d08a94d06aa01e0d6761958e5e9e'
CFG='918b4a7d89575c4a1673396d743c60487177a1209163377ff772e4ab17695ec0'
ROWS=[('TTS-01-microvox','beb2ec2848fc8a38d6114e6a23272c74b08365f1',15310607513,15375585996,'112d61960061d9d546660fb3fbd53f9cd1e4a406c4d790303c0e3313dc0ef9a2'),('TTS-02-lpc-speak','beb2ec2848fc8a38d6114e6a23272c74b08365f1',15310722092,15374352385,'a4cb32d6d136bb9b6cf8928d9e359b68fdc4bdf3862fd0ddba90244195e8840c'),('TTS-03-neurovox','b0502f2906abd6c74510d47e343c95e3d074ce97',15316805976,15374292590,'b4d19da39a7153c83200f80b3aa38cce5cd1b3b9f8ea52b422239382f33d8b3f'),('TTS-04-polyglot','9c18ff8f18bda6f53c337afc8be6933c09f62b6d',15316641474,15375211324,'0e66f38a2603a521734a46084d225c06c0e00971983f6d8d5303367b407d2ab4')]
NATIVE=[('base',15310697923,'fd06e3633c37add2e82d33ad13d69d558cd73087eb327fa1d6847e06fe8fc736'),('neurovox',15316221122,'e64a94dae424cbff2537401b9ca769a258cf2b7efe3ddc566a27c2aee6326c64'),('polyglot',15316346674,'28487a1cd5e0fa4f1bf3101fed8e2967e18d7a3687ae4962f1303a69bfe64482')]
def req(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def safe(names):
    seen={}; files=set()
    for n in names:
        parts=n.split('/')
        req(all(re.fullmatch(r'[A-Za-z0-9_.-]+',p) and p not in ('.','..') and not p.endswith('.') and not re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',p) for p in parts),'unsafe archive path '+n)
        for i in range(1,len(parts)+1):
            s='/'.join(parts[:i]); k=s.lower(); req(k not in seen or seen[k]==s,'case collision'); seen[k]=s
            if i<len(parts): req(k not in files,'file-directory collision')
        k=n.lower(); req(k not in files and not any(s.startswith(k+'/') for s in seen),'duplicate/file-directory collision'); files.add(k)
def load(path,digest):
    raw=path.read_bytes(); req(sha(raw)==digest,'archive hash '+path.name)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        safe(z.namelist()); req(all(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),'non-file entry'); req(z.testzip() is None,'CRC')
        return {n:z.read(n) for n in z.namelist()}
def desc(data,pid):
    prefix=bytes.fromhex('12010002ef0201403a30'); suffix=bytes.fromhex('000101020301')
    hits=list(re.finditer(re.escape(prefix)+b'..'+re.escape(suffix),data,re.S)); req(len(hits)==1,'ambiguous device'); d=hits[0].group(); req(d==prefix+pid.to_bytes(2,'little')+suffix,'wrong PID')
    cfg=[data[m.start():m.start()+211] for m in re.finditer(bytes.fromhex('0902d3000401008032'),data) if sha(data[m.start():m.start()+211])==CFG]; req(len(cfg)==1,'configuration mismatch'); return d,cfg[0]
def esp_image(data):
    req(len(data)>=57 and data[0]==0xe9 and data[23]==1,'ESP image header'); req(hashlib.sha256(data[:-32]).digest()==data[-32:],'embedded image digest')
    pos=24; checksum=0xef
    for _ in range(data[1]):
        req(pos+8<=len(data)-33,'segment header'); _,size=struct.unpack_from('<II',data,pos); pos+=8; req(pos+size<=len(data)-33,'segment bounds')
        for byte in data[pos:pos+size]: checksum^=byte
        pos+=size
    req((pos+16)//16*16==len(data)-32 and checksum==data[-33],'image checksum/length')
def boot_compare(x,y):
    esp_image(x); esp_image(y)
    stamp=rb'[A-Z][a-z]{2} [ 0-9][0-9] [0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}'
    a=list(re.finditer(stamp,x[:-33])); b=list(re.finditer(stamp,y[:-33])); req(len(a)==len(b)==1 and a[0].span()==b[0].span(),'boot timestamp ambiguity')
    lo,hi=a[0].span(); req(x[:lo]==y[:lo] and x[hi:-33]==y[hi:-33],'non-timestamp boot change')
    return {'byte_equal':x==y,'original_timestamp':a[0].group().decode(),'successor_timestamp':b[0].group().decode(),'timestamp_offset':lo,'differing_bytes':sum(u!=v for u,v in zip(x,y)),'original_sha256':sha(x),'successor_sha256':sha(y),'image_checksums_and_digests_valid':True,'comparison_scope':'all bytes except verified timestamp and recomputed image integrity trailer'}
def flash(a,name,pin):
    t=json.loads(a[name+'-target-receipt.json']); req(t['source_sha']==pin and t['specimen']==name and t['target']=='esp32s3' and t['no_psram'] is True,'target provenance'); req(a['idf-commit.txt'].decode().strip()==IDF,'IDF pin'); fs={}
    for f in t['flash_tuple']:
        off=int(f['offset'],0); req(off not in fs,'duplicate flash offset'); b=a[f['artifact_path']]; req(len(b)==f['bytes'] and sha(b)==f['sha256'],'flash hash'); fs[off]=b
    req(set(fs)=={0,0x8000,0x10000},'flash tuple'); return fs,t

def main():
    p=argparse.ArgumentParser(); p.add_argument('inputs',type=pathlib.Path); p.add_argument('prior',type=pathlib.Path); p.add_argument('population',type=pathlib.Path); p.add_argument('output',type=pathlib.Path); a=p.parse_args()
    prior=json.loads(a.prior.read_text()); pop=json.loads(a.population.read_text()); req(sha(a.prior.read_bytes())=='f14b7fd4c8047548e2ae339babc027178c02544342b1a8329ebf9412c682b12e','prior receipt pin'); req(sha(a.population.read_bytes())=='88428dd387576dafbd6baecaf6a007de5d2f602a61d88f1407dc9f1e4aa1901c','population receipt pin')
    old={x['artifact']:x for x in prior['rows'] if x['lane']=='tts'}; out={}; results=[]; occupied={(x['vid'],x['pid']) for x in pop['profiles']}; req(len(occupied)==18,'population uniqueness')
    def get(i,d): return load(a.inputs/f'github-actions-artifact-{i}.zip',d)
    for idx,(name,pin,oi,ni,digest) in enumerate(ROWS,1):
        o=get(oi,old[oi]['archive_sha256']); n=get(ni,digest); overlay=json.loads(n['overlay.json']); ir=json.loads(n['identity-receipt.json']); req(n['candidate-commit.txt'].decode().strip()==H and overlay['original_source']==pin and overlay['original_artifact']==oi and overlay['specimen']==name and ir['overlay']==overlay and ir['result']=='PASS','overlay provenance'); req(len(overlay['changes'])==2 and {c['path'] for c in overlay['changes']}=={f'specimens/tts/{name}/firmware/main/CMakeLists.txt','support/tts-uac-cdc/usb_descriptors.c'},'overlay scope'); req('24 identity/overlay regression controls PASS' in n['regression.txt'].decode(),'regression receipt')
        of,_=flash(o,name,pin); nf,_=flash(n,name,overlay['overlay_commit_local']); od,oc=desc(of[0x10000],0x80b0+idx); nd,nc=desc(nf[0x10000],0x80c0+idx); req(oc==nc and od[:10]==nd[:10] and od[12:]==nd[12:],'descriptor drift'); req(sha(of[0x10000])==old[oi]['app_sha256'] and sha(nf[0x10000])==ir['application_sha256'] and ir['device_hex']==nd.hex(),'app provenance'); req(of[0x8000]==nf[0x8000],'partition changed'); boot=boot_compare(of[0],nf[0]); key=('303A',f'{0x80c0+idx:04X}'); req(key not in occupied,'cross population collision'); occupied.add(key)
        results.append(dict(specimen=name,source=pin,artifact=ni,archive_sha256=digest,original_artifact=oi,overlay_commit=overlay['overlay_commit_local'],overlay_tree=overlay['overlay_tree'],vid=key[0],pid=key[1],device_hex=nd.hex(),configuration_sha256=sha(nc),app_sha256=sha(nf[0x10000]),app_bytes=len(nf[0x10000]),bootloader_comparison=boot,bootloader_sha256=sha(nf[0]),partition_sha256=sha(nf[0x8000])))
        for k,v in n.items(): out[f'firmware/{name}/{k}']=v
        out[f'original-ci/target-{oi}.zip']=(a.inputs/f'github-actions-artifact-{oi}.zip').read_bytes(); out[f'original-ci/successor-{ni}.zip']=(a.inputs/f'github-actions-artifact-{ni}.zip').read_bytes()
    gallery=[]; wavs=[]
    for label,i,d in NATIVE:
        z=get(i,d); r=json.loads(z['receipt.json']); hashes=set()
        def walk(x):
            if isinstance(x,dict):
                if 'sha256' in x: hashes.add(x['sha256'])
                for v in x.values(): walk(v)
            elif isinstance(x,list):
                for v in x: walk(v)
        walk(r); out[f'original-ci/native-{i}.zip']=(a.inputs/f'github-actions-artifact-{i}.zip').read_bytes()
        for name,b in sorted(z.items()):
            if not name.endswith('.wav'): continue
            req(sha(b) in hashes,'unreceipted WAV'); w=wave.open(io.BytesIO(b)); req(w.getsampwidth()==2 and w.getframerate()==48000 and w.getnchannels()==1,'PCM format'); raw=w.readframes(w.getnframes()); req(len(raw)==w.getnframes()*2,'truncated WAV'); samples=struct.unpack('<%dh'%w.getnframes(),raw); peak=max(map(abs,samples)); req(0<peak<32767,'silence/clipping'); original=f'audio-original/{label}/{name}'; preview=f'audio-preview/{label}/{name}'; out[original]=b
            # Exact integer attenuation by 8, no normalization; originals remain unchanged.
            buf=io.BytesIO(); v=wave.open(buf,'wb'); v.setparams(w.getparams()); v.writeframes(struct.pack('<%dh'%len(samples),*(int(s/8) for s in samples))); v.close(); out[preview]=buf.getvalue(); w.close()
            wavs.append(dict(original=original,preview=preview,original_sha256=sha(b),preview_sha256=sha(out[preview]),peak=peak,frames=len(samples))); gallery.append(f'<tr><td>{html.escape(label+" / "+name)}</td><td><audio controls preload="none" src="{preview}"></audio></td><td><a href="{original}">Original WAV (full level)</a></td></tr>')
    req(len(wavs)==150 and len(occupied)==22,'population count'); receipt={'candidate':H,'run':46411881956,'population_source':pop['source'],'profiles':results,'unique_profiles_including_population':len(occupied),'native_wavs':wavs,'preview_gain':0.125,'physical':'NOT-RUN','disposition':'Draft/HOLD; independent acceptance and external VID/PID allocation pending'}
    out['receipt.json']=(json.dumps(receipt,indent=2)+'\n').encode(); out['README.txt']=b'Offline four-engine speech evaluation. Open index.html from the extracted folder. Start at low system volume. Preview WAVs are fixed 1/8 amplitude; originals are unmodified. Firmware folders contain corrected target binaries for review only, no installation or flashing authorization. Original CI archives preserved. Native Linux render evidence is not Windows or physical ESP32 audio. NEUROVOX uses synthetic teacher controls, not full neural TTS; intelligibility not established. POLYGLOT custom live profile CDC remains HOLD. Prior cross-host 1-LSB differences remain retained in original delivery evidence.\n'
    out['index.html']=('''<!doctype html><html lang="en"><meta charset="utf-8"><title>Speech evaluation — HOLD</title><style>body{font:16px system-ui;max-width:1000px;margin:2em auto;padding:1em}td{padding:8px;border-bottom:1px solid #ddd}audio{width:250px}a{color:#24588a}</style><h1>Four speech instruments — offline audition</h1><p>Start with low system volume. Preview tracks are fixed 1/8 amplitude (about −18 dB); original WAVs are unchanged and may be loud. No autoplay. Firmware installation and physical evaluation remain HOLD.</p><p><a href="README.txt">Instructions</a> · <a href="receipt.json">Exact artifact ledger</a></p><table><tr><th>Specimen / stimulus</th><th>Attenuated preview</th><th>Original</th></tr>'''+''.join(gallery)+'</table></html>').encode()
    out['SHA256SUMS.txt']=''.join(f'{sha(v)}  {k}\n' for k,v in sorted(out.items())).encode(); safe(list(out)); a.output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(a.output,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for k,v in sorted(out.items()):
            info=zipfile.ZipInfo(k,(2026,11,30,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED; z.writestr(info,v)
    with tempfile.TemporaryDirectory(prefix='speech evaluation ') as tmp:
        with zipfile.ZipFile(a.output) as z: req(z.testzip() is None,'package CRC'); z.extractall(tmp)
        root=pathlib.Path(tmp); req({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==set(out),'extract set'); req(all((root/k).read_bytes()==v for k,v in out.items()),'extract mismatch')
    a.output.with_suffix('.json').write_text(json.dumps(receipt|{'package_sha256':sha(a.output.read_bytes()),'package_bytes':a.output.stat().st_size,'clean_extract_files':len(out)},indent=2)+'\n'); print('PASS',len(results),'targets',len(occupied),'distinct IDs',len(wavs),'original and preview WAV pairs',len(out),'extracted files')
if __name__=='__main__': main()
