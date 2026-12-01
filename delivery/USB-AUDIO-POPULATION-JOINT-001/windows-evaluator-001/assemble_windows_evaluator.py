#!/usr/bin/env python3
"""Assemble the pinned private offline evaluator; never execute device code."""
import argparse, hashlib, io, json, tarfile, zipfile
from pathlib import Path, PurePosixPath

PINS = {
    '15536399605': ('replay', '8f88a5f5ea3103b2a0759d98f4c29115b01e790fe36927c8c63abc70abda4a6f'),
    '15541714030': ('recorder', '0c34f457dd1fbadf53246a061232f4327b7f0a2f8d7bfbd4aa78eb89678672e1'),
    '15539192475': ('speech', '4673b1e3f99953cd637947bad49540e9c7aebb7b21368fdeedd252105dc3513b'),
}
GALLERY_SHA = '536a9952b7c37813bca82861b1429a6a5f44515d47f55b6a3a836b246a964955'

def sha(data): return hashlib.sha256(data).hexdigest()
def require(ok, why):
    if not ok: raise ValueError(why)
def path_ok(s):
    p=PurePosixPath(s)
    require(not p.is_absolute() and str(p)==s and all(x not in ('.','..') and not x.endswith(('.', ' ')) and not any(c in x for c in '\\:<>"|?*') for x in p.parts), f'unsafe path {s!r}')
    return s

def read_artifact(path, pin):
    raw=path.read_bytes(); require(sha(raw)==pin, f'archive mismatch: {path.name}')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members={}
        for info in z.infolist():
            name=path_ok(info.filename)
            require(not info.is_dir() and name.casefold() not in {k.casefold() for k in members}, 'unexpected directory or duplicate')
            members[name]=z.read(info)
        sums={}
        for line in members['SHA256SUMS'].decode('utf-8').splitlines():
            digest, name=line.split(maxsplit=1); name=name.lstrip('*'); name=name.removeprefix('./')
            require(name not in sums and len(digest)==64, 'duplicate/invalid manifest entry'); sums[name]=digest
        require(set(sums)==set(members)-{'SHA256SUMS'}, 'manifest coverage mismatch')
        for name,digest in sums.items(): require(sha(members[name])==digest, f'inner checksum mismatch {name}')
    return raw,members

def assemble(inputs, output, gallery=None):
    files={}; records={}; artifacts={}
    for ident,(kind,pin) in PINS.items():
        raw,members=read_artifact(inputs/f'github-actions-artifact-{ident}.zip', pin)
        artifacts[kind]=members; files[f'evidence/{kind}-{ident}.zip']=raw
        records[kind]={'artifact':ident,'sha256':pin,'files':len(members)}
    r=artifacts['recorder']; s=artifacts['speech']; p=artifacts['replay']
    require(r['source-commit.txt'].strip()==p['source.txt'].strip()==b'ea93e190af561bb8da392eec797ddfd7b70a2ed4', 'source mismatch')
    require(r['workflow-head.txt'].strip()==b'7465ba9b2385052c6ee8477da8e289460b2c1f01', 'recorder workflow mismatch')
    require(s['source.txt'].strip()==b'86b1051ea1350a701f9db2e8610179b3af1d10cd','speech source mismatch')
    receipt=json.loads(r['receipt.json']); require(receipt['outcome']=='PASS' and receipt['hardwareAccessed'] is False and receipt['physical']=='HOLD','recorder receipt mismatch')
    require(sha(r['native-build/NAudio.Core.dll'])=='fcf493fc47a2f478a65303886b975fbdbf714cbb1f2d79f7fce97e4bb16b01a8','NAudio identity mismatch')
    for name,data in r.items():
        if name.startswith('native-build/'): files['recorder/'+name.removeprefix('native-build/')]=data
    with tarfile.open(fileobj=io.BytesIO(p['exact-source.tar']),mode='r:') as t:
        for info in t:
            if info.isdir(): continue
            require(info.isfile(),'non-file source member'); name=path_ok(info.name)
            require(name.startswith('delivery/USB-AUDIO-POPULATION-JOINT-001/'),'unexpected source path')
            dest='tools/'+name.removeprefix('delivery/USB-AUDIO-POPULATION-JOINT-001/')
            require(dest not in files,'duplicate source'); files[dest]=t.extractfile(info).read()
    # Original archive retains all source and logs; shortcuts do not replace it.
    files['evidence/recorder-self-check.json']=r['self-check.json']
    files['evidence/speech-result.json']=s['result.json']
    files['evidence/replay-receipt.json']=p['replay-002/receipt.json']
    files['evidence/speech-003.json']=p['speech-003.json']
    if gallery:
        raw=gallery.read_bytes(); require(sha(raw)==GALLERY_SHA,'gallery archive mismatch'); files['USBaudio-joint-HOLD.zip']=raw
    files['START-HERE.md']=Path(__file__).with_name('START-HERE.md').read_bytes()
    files['source/assemble_windows_evaluator.py']=Path(__file__).read_bytes()
    files['source/START-HERE.md']=files['START-HERE.md']
    files['evidence/assembly.json']=(json.dumps({'schema':'population-windows-evaluator-001','inputs':records,'galleryIncluded':bool(gallery),'gallerySha256':GALLERY_SHA,'physical':'HOLD','nativeExecutionByAssembler':False},indent=2,sort_keys=True)+'\n').encode()
    files['SHA256SUMS']=''.join(f'{sha(data)}  {name}\n' for name,data in sorted(files.items())).encode()
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,(2026,12,1,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED; info.external_attr=0o100644<<16; z.writestr(info,data,compresslevel=6)
    print(json.dumps({'files':len(files),'sha256':sha(output.read_bytes()),'bytes':output.stat().st_size,'galleryIncluded':bool(gallery)}))

if __name__=='__main__':
    a=argparse.ArgumentParser(); a.add_argument('inputs',type=Path); a.add_argument('output',type=Path); a.add_argument('--gallery',type=Path); x=a.parse_args(); assemble(x.inputs,x.output,x.gallery)
