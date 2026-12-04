"""Pinned joint evaluator successor; no hardware access. Python 3.11+."""
import hashlib,json,zipfile,sys,re,wave,io,array,tempfile,stat
from pathlib import Path,PurePosixPath
from html.parser import HTMLParser
from urllib.parse import unquote

JOINT='fa1c95473d5319ac65bd74708f46ff915b287278360e2a4560cc38e419536e6c'
SPEECH='83ba31a110740296c90d54cf88a43cb3ef76398afaf88a2ce45d0ed27558d795'
APP='f445ae469acf6af3ec3dcc8494216b98071db05c472c19a7272ae2791066f553'
sha=lambda b:hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def fd(p):
    with open(p,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def manifest(d): return ''.join(f'{sha(v)}  {k}\n' for k,v in sorted(d.items())).encode()
def check_names(names):
    seen=set()
    for n in names:
        parts=n.split('/')
        require(n and all(p and p not in ('.','..') and not p.endswith((' ','.')) and not re.search(r'[<>:"\\|?*\x00-\x1f]',p) and not re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',p) for p in parts),'unsafe path: '+n)
        require(n.casefold() not in seen,'duplicate path: '+n);seen.add(n.casefold())
    require(not any('/'.join(n.split('/')[:i]) in seen for n in seen for i in range(1,len(n.split('/')))),'file/directory conflict')
def load(path,digest,mname,count):
    require(fd(path)==digest,'archive digest: '+str(path))
    with zipfile.ZipFile(path) as z:
        names=z.namelist();check_names(names);require(len(names)==count,'inventory')
        require(all(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) for i in z.infolist()),'not regular files')
        d={n:z.read(n) for n in names}
    verify(d,mname);return d
def verify(d,mname):
    rows=d[mname].decode().splitlines();m={}
    for line in rows:
        require(bool(re.fullmatch(r'[0-9a-f]{64}  .+',line)),'manifest row');h,n=line.split('  ',1);require(n not in m,'duplicate manifest row');m[n]=h
    require(set(m)==set(d)-{mname},'manifest inventory');require(all(sha(d[n])==h for n,h in m.items()),'manifest content')
class Links(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.audio=0
    def handle_starttag(self,t,a):
        a=dict(a)
        if t=='audio':require('controls' in a and 'autoplay' not in a,'audio controls');self.audio+=1
        self.links.extend(unquote(a[k]) for k in ('href','src') if k in a)
def gallery(d,n,count):
    p=Links();p.feed(d[n].decode());require(p.audio==count,'audio count');base=PurePosixPath(n).parent
    require(all(str(base/x) in d for x in p.links),'gallery broken link')
def pcm(b):
    with wave.open(io.BytesIO(b),'rb') as w:
        p=w.getparams();a=array.array('h');a.frombytes(w.readframes(p.nframes));require(p[:3]==(1,2,48000) and p.comptype=='NONE' and len(a)==p.nframes,'speech WAV format')
    if sys.byteorder!='little':a.byteswap()
    return p,a

def main(joint,speech,out):
    require(not out.exists(),'output exists');d=load(joint,JOINT,'SHA256SUMS',1669);s=load(speech,SPEECH,'SHA256SUMS.txt',359)
    old={k[7:]:v for k,v in d.items() if k.startswith('speech/')};verify(old,'SHA256SUMS.txt')
    removed={'original-ci/target-15316805976.zip','original-ci/native-15316221122.zip','original-ci/successor-15374292590.zip'};added={'original-ci/target-15421127860.zip','original-ci/native-15419174674.zip','original-ci/successor-15569085250.zip'}
    require(set(old)-set(s)==removed and set(s)-set(old)==added,'speech path differential')
    allowed={'README.txt','index.html','receipt.json','SHA256SUMS.txt'};prefixes=('firmware/TTS-03-neurovox/','audio-original/neurovox/','audio-preview/neurovox/')
    changed={k for k in set(old)&set(s) if old[k]!=s[k]};require(all(k in allowed or k.startswith(prefixes) for k in changed),'unrelated speech drift')
    r=json.loads(s['receipt.json']);prev=json.loads(old['receipt.json']);profiles=r['profiles'];require(len(profiles)==4 and all(profiles[i]==prev['profiles'][i] for i in (0,1,3)),'other profile drift')
    n=profiles[2];require(n['pid']=='80C3' and n['artifact']==15569085250 and n['app_sha256']==APP,'conditioned identity')
    for key,name in [('app_sha256','00010000-tts_specimen.bin'),('bootloader_sha256','00000000-bootloader.bin'),('partition_sha256','00008000-partition-table.bin')]:
        b=s['firmware/TTS-03-neurovox/flash/'+name];require(sha(b)==n[key],'firmware hash')
        if key=='app_sha256':require(b.count(bytes.fromhex(n['device_hex']))==1,'compiled descriptor')
    population=json.loads(d['population/receipt.json'])['profiles'];ids=[(p['vid'],p['pid']) for p in population+profiles];require(len(ids)==len(set(ids))==22,'profile collision')
    samples=0;replaced=0
    for row in r['native_wavs']:
        k,q=row['original'],row['preview'];require(sha(s[k])==row['original_sha256'] and sha(s[q])==row['preview_sha256'],'PCM receipt');p,a=pcm(s[k]);pp,b=pcm(s[q]);require(p==pp and p.nframes==row['frames'] and all((x//8 if x>=0 else -((-x)//8))==y for x,y in zip(a,b)),'preview transform');samples+=len(a)
        if k.startswith('audio-original/neurovox/'):
            require(k in changed and q in changed and pcm(old[k])[0]==p,'conditioned frame/differential');replaced+=1
    require(len(r['native_wavs'])==150 and replaced==76,'speech pairs');gallery(s,'index.html',150)
    for k in list(d):
        if k.startswith('speech/'):del d[k]
    d.update({'speech/'+k:v for k,v in s.items()});del d['SHA256SUMS'];d['predecessor-INPUTS.json']=d['INPUTS.json'];d['predecessor-assemble.py']=d.pop('assemble.py')
    old_index=d['index.html'].decode();d['index.html']=old_index.replace('recovered evaluator 002','conditioned joint evaluator 003').replace('recovered evaluator — HOLD','conditioned evaluator — HOLD').replace('This is a distinct recovered-input distribution, not the historical joint archive.','Includes conditioned NEUROVOX at 303A:80C3. All synth/FX and recorder bytes are unchanged from joint 002.').replace('Four-engine speech gallery (150 original and 150 attenuated previews)','Four-engine speech gallery (conditioned NEUROVOX, 150 original and 150 attenuated previews)').replace('<a href="windows/START-HERE.md">Windows offline recorder and production replay instructions</a>','<a href="START-HERE.txt">Windows quick start and physical evaluation boundaries</a> · <a href="windows/START-HERE.md">Original recorder and replay guide</a>').encode()
    d['START-HERE.txt']=b'''USB AUDIO - CONDITIONED JOINT EVALUATOR 003 - DRAFT/HOLD\nExtract to a fresh short path, e.g. C:\\USB003. Verify the archive SHA256 against the delivery checkpoint. Open index.html for attenuated offline audition; start at low volume. 6 synths, 6 effects, 4 speech engines, 22 independent firmware profiles. NEUROVOX 80C3 replaces the former 80C3; do not use both as separate identities. No autoplay. Full-level sequence diagnostics must not be monitored audibly.\nWindows offline recorder: from extraction root, run the commands in windows/START-HERE.md from the windows subdirectory, with .NET 8 x64 Desktop Runtime already installed. Use --self-check only for hardware-free verification. Write outputs outside the extraction. The original guide's gallery references are historical; use this package's index.html instead. Optional production replay instructions and exact prior evidence remain in windows/.\nPhysical evaluation: NOT RUN. Only after separate owner approval and verified board/profile identity, follow the per-profile instructions in population/ and speech/ and physical ledger #34. Keep raw PCM, WAV, packet trace, receipt and exact firmware identity together. No automated flash, driver installation, enumeration or streaming. Release and merge HOLD.\n'''
    record={'candidate':'USB-AUDIO-JOINT-CONDITIONED-003','predecessor_sha256':JOINT,'speech_sha256':SPEECH,'conditioned_source':'f57f61dd077ce084133f0e49010b3aacda2429ee','speech_assembly_source':'ebfbcb9bc35cc6c8580eaf06f2fc32d434299345','profile_count':22,'speech_pairs':150,'conditioned_pairs':76,'speech_preview_samples':samples,'unchanged_speech_files':len(set(old)&set(s)-changed),'physical':'NOT-RUN','windows_successor':'NOT-RUN','independent_joint_acceptance':'HOLD','release':'HOLD'}
    d['INPUTS.json']=(json.dumps(record,indent=2)+'\n').encode();d['assemble003.py']=Path(__file__).read_bytes();check_names(list(d));d['SHA256SUMS']=manifest(d);gallery(d,'index.html',103);gallery(d,'speech/index.html',150)
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for k,v in sorted(d.items()):
            i=zipfile.ZipInfo(k,(2026,12,2,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,v,compresslevel=5)
    with tempfile.TemporaryDirectory(prefix='joint 003 clean ') as tmp:
        root=Path(tmp)
        with zipfile.ZipFile(out) as z:z.extractall(root)
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==set(d),'extraction inventory');require(all(sha((root/k).read_bytes())==sha(v) for k,v in d.items()),'extraction hash')
    record.update(archive_sha256=fd(out),archive_bytes=out.stat().st_size,extracted_files=len(d),manifest_entries=len(d)-1,manifest_sha256=sha(d['SHA256SUMS']),outcome='PASS');out.with_suffix('.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
