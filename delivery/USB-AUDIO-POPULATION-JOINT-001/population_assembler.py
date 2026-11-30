"""Exact #38 integrated-head collection, offline; no hardware operations."""
import collections, hashlib, html, io, json, re, shutil, stat, struct, sys, tempfile, wave, zipfile
from pathlib import Path, PurePosixPath
HEAD='a2a1e172adaf7cc57eb27d408bbe761743f9bc58'
TREE='31ed1ad3b6e9aa83257ab7b7f6e8ef9d20e2913a'
IDF='880a203ae603d08a94d06aa01e0d6761958e5e9e'
ART='''15374099281 audition 8d9dfb2078b2effce61e37d8273568984c06c54e14df6d1cd65998d4b7466b9c
15376040519 effects 82000041373a6387ae08f9cd3d59e97bfb713f36cf974d0403e338ba59de2c34
15373984745 SYN-01A-uac 30103b0069dca85f5103cc218e5146bac208e72bd3bebeb009bbbd42e5bb6348
15374616258 SYN-01A-midi 684fb1e50884e53639afa5c3903f828569b84949f818679857ff6ab990945e70
15374421415 SYN-01B-uac f2985994d23352695ac66c100a0bf8e3f783cf6374a23930711f416b70099b96
15375605328 SYN-01B-midi e47b7831cc788a3a6a4b2fc7704fc1d8141a11794ed7e8991ab49bd33a314ee3
15374271853 SYN-02A-uac b83ce4454ffec49eed351f3323d9045fae19ae9f485cd4afe661a9bafe7608c7
15375910009 SYN-02A-midi c2cb5d1c4f95a04d9e9410a3fd8d0c31a072d76a015d86d8d710d58c10b9b05a
15374461791 SYN-03A-uac c9c63788c014894720e57d8bdfde620b7e78d0329543932ae2891448820637b2
15375411139 SYN-03A-midi 96673d2e708bfb2b716daac60c7086bd219eb7abf703d3539ed124f647fb8ee5
15375390911 SYN-03B-uac c601653f174baf9414525276a6979798da4737f6ad925f545ffa248c8d72a6fe
15375715704 SYN-03B-midi 2bbf858cbcba05597f0346be8d98a7e003b1bee5e95423261379db4b4849b47b
15374636855 SYN-04A-uac 72ede9a610cff960b386c28ada1192850c0c313eb932592a9870e95c56696652
15374267006 SYN-04A-midi 8cc075c983b7a3bfceaea5a75398d668c60ec8292211a4502e4f0f6ef8801fc5
15374301381 FX-05 b0c14661d2a9dd80d2787ceb75ae4a79d2fa8b3f18bf9aadad3dffe450709b0b
15374661408 FX-06 df03b66ff79fc1f123829a84611a33e1060689fa60cdee32910a6aaab544a629
15375455588 FX-07 300f6ba8f3571f6d933454281428c65f24621e5e7700107844421986c724ae10
15374537029 FX-08 08a3bfaf708128e24477567e2a91351e8ff4c230c8de87a26f4a1d3a6576d8eb
15375620715 FX-09 e8a8c328d8bb4983f3e19aa3d78e513a23ad60b31d51fd0613bb902b39f07d6b
15374591760 FX-10 6558b8d079a04345842fabff3fcd4750f334a3d491d19549faa12b01d5f3510a
15374431211 rag-recovery 0280477d2b9483f200abafe4b552861084beddaa38231050e70d0b2261c1dcb9
15374099148 rag-computational 2af446f7d8d82e7d3ffa251c56b0cc4f86b63f6f868823e88a9f3843eb1a5e49
15374044334 synth-comparisons 7e87be428d876ed68a034345e8ffa3bc29277e684710f92e19c3962bbe74bccf'''

def require(v,msg):
    if not v: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def members(z):
    names=set(); dirs={}
    for i in z.infolist():
        n=i.filename;p=PurePosixPath(n)
        require(not i.is_dir() and p.as_posix()==n and not p.is_absolute() and all(x not in ('','.','..') and not x.endswith((' ','.')) and not re.search(r'[<>:"\\|?*\x00-\x1f]',x) and not re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\..*)?',x) for x in p.parts),'unsafe path '+n)
        require(stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG),'nonregular '+n)
        require(n.casefold() not in names,'duplicate '+n);names.add(n.casefold())
        for parent in p.parents:
            if str(parent)=='.':continue
            key=str(parent).casefold();require(key not in dirs or dirs[key]==str(parent),'directory case collision');dirs[key]=str(parent)
    require(not names.intersection(dirs),'file/directory collision')
    require(sum(i.file_size for i in z.infolist())<=2*1024**3,'expanded size limit')
    return set(z.namelist())
def manifest(z,prefix='',extra=(),full=True):
    names=members(z); covered=set();m=prefix+'SHA256SUMS'
    for line in z.read(m).decode().splitlines():
        h,n=line.split(maxsplit=1);n=prefix+n.lstrip('*');require(n in names and n not in covered and sha(z.read(n))==h,'manifest '+n);covered.add(n)
    if full:require(names==covered|{m}|{prefix+x for x in extra},'manifest coverage')
    return len(covered)
def extract(z,root):
    for n in sorted(members(z)):
        p=root/n;p.parent.mkdir(parents=True,exist_ok=True)
        with z.open(n) as a,p.open('xb') as b:shutil.copyfileobj(a,b)
def descriptor(d,b,expected):
    dev=bytes.fromhex(d['device_hex']);cfg=bytes.fromhex(d['configuration_hex'])
    require(len(dev)==18 and dev[:2]==b'\x12\x01' and b.count(dev)==1 and b.count(cfg)==1,'binary descriptors')
    vid,pid=struct.unpack_from('<HH',dev,8);require((vid,pid)==(0x303a,expected),'VID/PID')
    require(cfg[:2]==b'\x09\x02' and len(cfg)==int.from_bytes(cfg[2:4],'little')==d['configuration_bytes'],'config length')
    p=0; endpoints=[];alt=None
    while p<len(cfg):
        n,t=cfg[p:p+2];require(n>=2 and p+n<=len(cfg),'descriptor boundary')
        if t==4:require(n==9,'interface shape');alt=tuple(cfg[p+2:p+4])
        if t==5:require(n>=7 and alt is not None,'endpoint shape');endpoints.append([*alt,cfg[p+2],cfg[p+3],int.from_bytes(cfg[p+4:p+6],'little'),cfg[p+6]])
        p+=n
    return dict(pid=f'{pid:04X}',vid=f'{vid:04X}',device_hex=dev.hex(),configuration_sha256=sha(cfg),configuration_bytes=len(cfg),app_sha256=sha(b),app_bytes=len(b),endpoints=endpoints)
def main(src,out):
    require(not out.exists(),'output exists'); rows=[];records=[]; raw={}; count=0
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)/'collection';root.mkdir();(root/'targets').mkdir();(root/'evidence').mkdir()
        for line in ART.splitlines():
            aid,label,h=line.split();p=src/f'population-{aid}.zip';b=p.read_bytes();require(sha(b)==h,'outer digest '+aid);raw[label]=p
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                members(z);require(z.testzip() is None,'CRC '+aid);n=0
                if label=='effects':
                    inner=z.read('USB-FX-POPULATION-001.zip');require(sha(inner)=='1f1f4b6472ef7874644602c86b96a634698f9af33f35f56dc6a41c816b620b48','inner digest');require(z.read('USB-FX-POPULATION-001.zip.sha256').decode().split()[0]==sha(inner),'inner sidecar')
                    with zipfile.ZipFile(io.BytesIO(inner)) as f:n=manifest(f,'USB-FX-POPULATION-001/');extract(f,root)
                elif label=='audition':
                    n=manifest(z);r=json.loads(z.read('receipt.json'));require(r['source_commit']==HEAD and not r['tracked_dirty'],'audition source');extract(z,root/'synth-audition')
                elif label.startswith('SYN-'):
                    n=manifest(z,extra=('receipt.json',));r=json.loads(z.read('receipt.json'));sp,profile=label.rsplit('-',1)
                    require((r['source_commit'],r['source_tree'],r['idf_commit'],r['specimen'],r['profile'])==(HEAD,TREE,IDF,sp,profile) and r['status']==r['build']==r['descriptor_validation']=='PASS' and r['physical_usb']=='NOT-RUN' and not r['tracked_dirty'],'synth receipt')
                    for f in r['files']:
                        data=z.read(f['path']);require(len(data)==f['bytes'] and sha(data)==f['sha256'],'receipt file')
                    app=[x for x in z.namelist() if re.fullmatch(r'syn_.*\.bin',x)];require(len(app)==1,'app selection');d=json.loads(z.read('descriptor-evidence.json'));require(d['status']=='PASS' and d['source_commit']==HEAD and json.loads(z.read('descriptor-negative-tests.json'))['status']=='PASS','descriptor evidence')
                    k=['SYN-01A','SYN-01B','SYN-02A','SYN-03A','SYN-03B','SYN-04A'].index(sp)+1
                    rows.append(dict(label=label,artifact=int(aid),**descriptor(d,z.read(app[0]),(0x80a0 if profile=='uac' else 0x80b0)+k)))
                    shutil.copyfile(p,root/'targets'/f'{label}.zip')
                elif label.startswith('FX-'):
                    n=manifest(z,full=False);d=json.loads(z.read('target-audit.json'));require(d['source_commit']==HEAD and d['specimen']==label and d['status']=='PASS' and not d['source_files_modified'] and d['physical_usb_streaming']=='NOT-RUN','FX receipt')
                    k=int(label[-2:]);app=f'fx{k:02}_uac.bin';data=z.read(app);require(d['application']==dict(bytes=len(data),sha256=sha(data)),'FX app receipt');require(sha(z.read('dependencies.lock'))==d['dependency_lock_sha256'],'FX lock');require(IDF in z.read('idf.txt').decode(),'FX IDF')
                    rows.append(dict(label=label,artifact=int(aid),**descriptor(d,data,0x80f0+k)))
                    for name in [app,'bootloader.bin','partition-table.bin',f'fx{k:02}_uac.elf','target-audit.json']:
                        target={'bootloader.bin':'bootloader/bootloader.bin','partition-table.bin':'partition_table/partition-table.bin'}.get(name,name)
                        require(z.read(name)==(root/'USB-FX-POPULATION-001'/label/'firmware'/target).read_bytes(),'FX delivery differs '+label+'/'+name)
                    shutil.copyfile(p,root/'targets'/f'{label}.zip')
                else:
                    if label.startswith('rag-'):require(z.read('source.txt').decode().strip()==HEAD and (label=='rag-recovery' or z.read('tree.txt').decode().strip()==TREE),'RAG source')
                    else:require(json.loads(z.read('native-audio/receipt.json'))['source_commit']==HEAD,'comparison source')
                    shutil.copyfile(p,root/'evidence'/f'{label}.zip')
                count+=n;records.append(dict(id=int(aid),label=label,sha256=h,manifest_entries=n))
        require(len(rows)==18 and len({r['pid'] for r in rows})==18,'identity uniqueness')
        wavs=[]
        for folder,expected in [('synth-audition',31),('USB-FX-POPULATION-001',72)]:
            files=sorted((root/folder).rglob('*.wav'));require(len(files)==expected,'WAV count')
            for p in files:
                with wave.open(str(p),'rb') as w:require((w.getnchannels(),w.getsampwidth(),w.getframerate())==(2,2,48000) and w.getnframes()>0 and len(w.readframes(w.getnframes()))==4*w.getnframes(),'WAV format')
                wavs.append(p.relative_to(root).as_posix())
        receipt=dict(source=HEAD,tree=TREE,artifacts=records,original_manifest_entries=count,profiles=rows,wavs=len(wavs),physical='NOT-RUN',disposition='Draft/HOLD',tts='Excluded: #39 handoff pending')
        (root/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        (root/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>USBaudio cumulative HOLD</title><h1>USBaudio — cumulative 12-specimen evaluation</h1><p>Offline renders only. Start with low listening volume. No firmware installation permission. Physical USB NOT-RUN.</p><ul><li><a href="synth-audition/index.html">Synths — 31 WAVs</a></li><li><a href="USB-FX-POPULATION-001/index.html">Effects — 72 WAVs</a></li><li><a href="receipt.json">Exact evidence</a></li></ul><h2>Independent firmware profiles (HOLD)</h2><ul>'+''.join(f'<li><a href="targets/{r["label"]}.zip">{r["label"]}</a> {r["vid"]}:{r["pid"]}</li>' for r in rows)+'</ul><p>See OPERATING.txt. No autoplay or device operation.</p>',encoding='utf-8')
        (root/'OPERATING.txt').write_text('DRAFT/HOLD. Extract to a short Windows path; open index.html. Start with low listening volume. These WAVs are native renders, not USB captures. No driver installation, flash, reset or board operation. See each original target archive and specimen guide for build pins, board assumptions and separate authorized recovery/test procedure. All population physical enumeration, MIDI, streaming, timing, latency and release gates remain NOT-RUN. TTS excluded until exact handoff. Source: '+HEAD+'\n',encoding='utf-8')
        (root/'SHA256SUMS').write_text(''.join(f'{sha(p.read_bytes())}  {p.relative_to(root).as_posix()}\n' for p in sorted(root.rglob('*')) if p.is_file()),encoding='utf-8')
        with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for p in sorted(root.rglob('*')):
                if p.is_file():z.write(p,p.relative_to(root).as_posix())
        with zipfile.ZipFile(out) as z:
            receipt['collection_manifest_entries']=manifest(z);dest=Path(td)/'clean extracted with spaces';extract(z,dest)
            for p in root.rglob('*'):
                if p.is_file():require(sha(p.read_bytes())==sha((dest/p.relative_to(root)).read_bytes()),'clean extraction')
        receipt['package_sha256']=sha(out.read_bytes());receipt['package_bytes']=out.stat().st_size;return receipt
if __name__=='__main__':
    r=main(Path(sys.argv[1]),Path(sys.argv[2]));Path(sys.argv[3]).write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k not in ('artifacts','profiles')},indent=2))
