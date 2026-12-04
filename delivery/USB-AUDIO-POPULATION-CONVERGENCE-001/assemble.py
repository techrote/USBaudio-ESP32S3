"""Reassemble frozen USBaudio population artifacts; no device operations."""
import argparse, hashlib, html, io, json, re, shutil, stat, tempfile, wave, zipfile
from pathlib import Path, PurePosixPath

SYNTH='7da4c083b1c7027466520576e4293f1cbc12585b'
TREE='1f3687a6343365bd62a0d345b09770b5ba197189'
IDF='880a203ae603d08a94d06aa01e0d6761958e5e9e'
FX_INNER='4a3fdb99296d1a538d90478e0214d5456a1ce4d4248052b2e49fe535c68fb11b'
ARTIFACTS='''15248113075 audition 55c604321ddb53c787d0b563b0d10b34fdf316720d9608adae3a510c3d6afccc
15247854715 effects 1b41a1e19721a953f9d151ef4492e7cfbf05bc93ad472616e0bb3a411d12f7d7
15248660804 SYN-01A-uac a4d5f81524ee6c7b973e1d7e660bededc6af9a679668d45232595751fdadcd51
15248765335 SYN-01A-midi ea87f9654b8e890a18d503d76dc8177c546f93211812b009e3ed8cf0bb3cba2b
15247848713 SYN-01B-uac c336d436d696d8a0b3acca73316613eca7aca399e2c99f0ec82235c164941cf6
15248192885 SYN-01B-midi 6767ffd81ce7642a8f6f48e752d0bd23eb2232ae0c7b47c923c07c801ed3f3b8
15248417413 SYN-02A-uac dcae7a392ce4ac5bd85eda342df79eaee20ce27d87e54266d1c0a47f879c0aa2
15248840235 SYN-02A-midi 47b7ee0d77bd86408707a1cebb0372c53c5f90a00020a41b5180c41cab152a93
15248044301 SYN-03A-uac cb92aaa16499c1567c4ee57bc5812825c0253751e9e5941958b32cb241d8ceec
15248686070 SYN-03A-midi 5cf04c2b42087c849add71f1b82e99fa484bbca5783398a1e8046228d15e69ec
15248955087 SYN-03B-uac 9f550579b63ac6c32ca7ce28a5736d16fc7cc9d64497093a3526a98d50b8860f
15247639793 SYN-03B-midi 13eec2099ac1b35de972e5a035857c9a989fa00313e9b5127f52b319bac40ba6
15248630805 SYN-04A-uac 42f911908e90bfd633ba1448d567ba145f65b9dd0f5d54a06453d207ef25d59a
15248253195 SYN-04A-midi 4318b0a8132eb763289696f0e7f9b236fcb0d4865a7f620dc38c0b5030342239'''

def check(ok, msg):
    if not ok: raise ValueError(msg)

def sha(data): return hashlib.sha256(data).hexdigest()

def members(z):
    names={}; folded=set()
    for i in z.infolist():
        n=i.filename; p=PurePosixPath(n)
        check(not i.is_dir() and p.as_posix()==n and not p.is_absolute() and all(x not in ('','.','..') and not x.endswith((' ','.')) and not re.search(r'[<>:"\\|?*\x00-\x1f]',x) and not re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?',x) for x in p.parts), 'unsafe member '+n)
        check(stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG), 'nonregular member '+n)
        check(n.casefold() not in folded,'duplicate/case collision '+n)
        names[n]=i; folded.add(n.casefold())
    for n in names:
        check(not any(str(p).casefold() in folded for p in PurePosixPath(n).parents if str(p)!='.'),'file/directory collision '+n)
    return names

def verify(z,prefix='',extra=()):
    names=members(z); manifest=prefix+'SHA256SUMS'; covered=set()
    for line in z.read(manifest).decode().splitlines():
        digest,rel=line.split('  ',1); n=prefix+rel
        check(n in names and n not in covered and sha(z.read(n))==digest,'manifest mismatch '+n); covered.add(n)
    check(set(names)==covered|{manifest}|{prefix+x for x in extra},'manifest coverage')
    return len(covered)

def extract(z,root):
    for n in members(z):
        p=root/n; p.parent.mkdir(parents=True,exist_ok=True)
        with z.open(n) as src,p.open('xb') as dst: shutil.copyfileobj(src,dst)

def assemble(source,out):
    check(not out.exists(),'output already exists')
    records=[]; checks=0
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'USBaudio-Population';root.mkdir(); targets=root/'synth-targets'; targets.mkdir()
        for row in ARTIFACTS.splitlines():
            aid,label,digest=row.split(); p=source/f'population-{aid}.zip'; data=p.read_bytes()
            check(sha(data)==digest,'outer digest mismatch '+aid)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if label=='effects':
                    check(set(members(z))=={'USB-FX-POPULATION-001.zip','USB-FX-POPULATION-001.zip.sha256'},'FX wrapper layout')
                    inner=z.read('USB-FX-POPULATION-001.zip'); check(sha(inner)==FX_INNER,'FX inner digest')
                    with zipfile.ZipFile(io.BytesIO(inner)) as f: count=verify(f,'USB-FX-POPULATION-001/'); extract(f,root)
                elif label=='audition':
                    count=verify(z); extract(z,root/'synth-audition')
                else:
                    count=verify(z,extra=('receipt.json',)); r=json.loads(z.read('receipt.json')); specimen,profile=label.rsplit('-',1)
                    check(r['source_commit']==SYNTH and r['source_tree']==TREE and r['idf_commit']==IDF and r['specimen']==specimen and r['profile']==profile and r['status']==r['build']==r['descriptor_validation']=='PASS' and r['physical_usb']=='NOT-RUN' and r['tracked_dirty'] is False,'target identity '+label)
                    for f in r['files']:
                        b=z.read(f['path']);check(len(b)==f['bytes'] and sha(b)==f['sha256'],'target receipt '+f['path'])
                    (targets/f'{label}.zip').write_bytes(data)
                checks+=count; records.append({'artifact':int(aid),'label':label,'sha256':digest,'manifest_entries':count})
        wavs=[]
        for folder,n in [('synth-audition',31),('USB-FX-POPULATION-001',72)]:
            files=sorted((root/folder).rglob('*.wav'));check(len(files)==n,'WAV count '+folder)
            for p in files:
                with wave.open(str(p),'rb') as w:
                    check((w.getnchannels(),w.getsampwidth(),w.getframerate())==(2,2,48000) and w.getnframes()>0,'WAV format '+str(p));check(len(w.readframes(w.getnframes()))==4*w.getnframes(),'truncated PCM')
                wavs.append(p.relative_to(root).as_posix())
        rows=''.join(f'<li><a href="synth-targets/{html.escape(p.name)}">{html.escape(p.stem)}</a> — build only, HOLD</li>' for p in sorted(targets.glob('*.zip')))
        (root/'index.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>USBaudio population — HOLD</title><style>body{font:18px system-ui;max-width:800px;margin:40px auto;padding:20px;line-height:1.6}a{color:#174d91}</style><h1>USBaudio — 12-specimen audition</h1><p>Offline native renders only. Start with low system volume. No autoplay. No physical acceptance or permission to flash.</p><h2>Audition</h2><ul><li><a href="synth-audition/index.html">Six synths · 31 WAVs</a> (capture-only UAC or separate MIDI profile)</li><li><a href="USB-FX-POPULATION-001/index.html">Six effects · 72 WAVs</a> (stereo duplex UAC; firmware inside)</li></ul><h2>Frozen synth target archives</h2><ul>'+rows+'</ul><p>Do not install any firmware without separately authorized board identification, recovery and exact image review. See OPERATING.txt and receipt.json.</p></html>',encoding='utf-8')
        (root/'OPERATING.txt').write_text('DRAFT/HOLD. Extract the entire collection to a short Windows path and open index.html. Keep volume low; the WAVs are original unmodified native renders, not USB recordings. Stop playback before comparing specimens. No driver installation, reset, flashing or device action is required. FX archives include source, documentation and target evidence. Synth target ZIPs retain original firmware and receipts; source is PR #26 at '+SYNTH+'. Physical gates remain NOT-RUN for all 12 population specimens. The transport PR #23 and physical PR #28 demonstrate separate bounded configurations, not these specimens. See their exact-head qualification records before any separate authorized hardware work. Never infer board identity from COM number. Begin with one positively identified board, owner-approved backup/recovery procedure, read-only identification, exact artifact/partition review and low-level capture/identity tests. Only after explicit authorization: evaluate enumeration, format, controls, continuity, deadlines/heap/stack, latency, lifecycle and recovery per original specimen guide. Retain failure receipts. No release or merge authorization.\n',encoding='utf-8')
        receipt={'disposition':'Draft/HOLD','original_artifacts':records,'manifest_entries':checks,'wav_count':len(wavs),'synth_targets':12,'fx_targets':6,'physical_population':'NOT-RUN','transport_head':'51a83f96494b3936511a38d2ad83b84cc4ea8d61','physical_head':'12741dfa614b7adc75fc99dfcdf9fa002698ad8e','physical_consumer_pin':'1b9ca62e6976fb25a965fb335f6b0c3b090c404a'}
        (root/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
        files=sorted(p for p in root.rglob('*') if p.is_file()); (root/'SHA256SUMS').write_text(''.join(f'{sha(p.read_bytes())}  {p.relative_to(root).as_posix()}\n' for p in files),encoding='utf-8')
        with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for p in sorted(root.rglob('*')):
                if p.is_file(): z.write(p,p.relative_to(root).as_posix())
        with zipfile.ZipFile(out) as z:
            receipt['collection_manifest_entries']=verify(z); destination=Path(tmp)/'clean extraction with spaces';extract(z,destination)
            for p in root.rglob('*'):
                if p.is_file(): check(sha(p.read_bytes())==sha((destination/p.relative_to(root)).read_bytes()),'extraction mismatch')
        print(json.dumps(receipt,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args();assemble(a.input,a.output)
