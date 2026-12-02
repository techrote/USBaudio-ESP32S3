#!/usr/bin/env python3
"""Replace the active NEUROVOX profile in a separate four-engine evaluator. Never flashes."""
import argparse, array, hashlib, html, io, json, pathlib, re, shutil, stat, sys, tempfile, wave, zipfile
P=pathlib.Path
JOINT='fa1c95473d5319ac65bd74708f46ff915b287278360e2a4560cc38e419536e6c'
WRAPPER='6a1b1683973c2866084216caa51dac47df7cc42b40fb3a4bf0529e4f66c97dc2'
SPEECH_MANIFEST='1bfc3a6ac5f73029b776d202c81a56c4ae64eb242fa98b1b6ea9cc2926fb22fb'
PINS={15421127860:'879cc0e037c7fa701d163d0034cfadeae3ec76ce1617cc0bee4a1fc226196716',15419174674:'1738eac82da938525d14518c7647374fede400577660204f71e3e3d683dd1e14',15569085250:'fdcf315129f9c72e904cc3d98c10f8ee43624892e3710130dfaefe497adf30ac'}
CANDIDATE='f57f61dd077ce084133f0e49010b3aacda2429ee'
DONOR='2000f4209cae74401e2f833df6547ef75ee58357'
APP='f445ae469acf6af3ec3dcc8494216b98071db05c472c19a7272ae2791066f553'
SPEC='TTS-03-neurovox'
CFG='918b4a7d89575c4a1673396d743c60487177a1209163377ff772e4ab17695ec0'
def req(ok,msg):
 if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def fd(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def namesafe(names):
 seen={}; leaves=set()
 for n in names:
  parts=n.split('/');req(all(re.fullmatch(r'[A-Za-z0-9_.-]+',p) and p not in ('.','..') and not p.endswith('.') and not re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',p) for p in parts),'unsafe path '+n)
  for i in range(1,len(parts)+1):
   s='/'.join(parts[:i]);k=s.lower();req(k not in seen or seen[k]==s,'case collision');seen[k]=s
   if i<len(parts):req(k not in leaves,'file-directory collision')
  k=n.lower();req(k not in leaves and not any(s.startswith(k+'/') for s in seen),'duplicate/file-directory collision');leaves.add(k)
def readzip(z):
 namesafe(z.namelist());req(all(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) for i in z.infolist()),'non-file ZIP entry');return {n:z.read(n) for n in z.namelist()}
def manifest(d):return ''.join(f'{sha(v)}  {k}\n' for k,v in sorted(d.items())).encode()
def checked_manifest(d):
 m=d['SHA256SUMS.txt']; req(m==manifest({k:v for k,v in d.items() if k!='SHA256SUMS.txt'}),'manifest mismatch')
def load_speech(joint):
 req(fd(joint)==JOINT,'wrong joint archive')
 with zipfile.ZipFile(joint) as z:
  entries=[i for i in z.infolist() if i.filename.startswith('speech/')];req(len(entries)==359,'speech inventory');namesafe([i.filename for i in entries]);req(all(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) for i in entries),'non-file speech entry');d={i.filename[7:]:z.read(i) for i in entries}
 req(sha(d['SHA256SUMS.txt'])==SPEECH_MANIFEST,'speech manifest pin');checked_manifest(d);return d
def artifact(root,id):
 p=root/f'github-actions-artifact-{id}.zip';req(fd(p)==PINS[id],'artifact pin '+str(id));b=p.read_bytes()
 with zipfile.ZipFile(io.BytesIO(b)) as z:return b,readzip(z)
def flash(d,source,pid):
 r=json.loads(d[SPEC+'-target-receipt.json']);req(r['source_sha']==source and r['specimen']==SPEC and r['target']=='esp32s3' and r['no_psram'] is True,'target receipt');req(d['idf-commit.txt'].decode().strip()=='880a203ae603d08a94d06aa01e0d6761958e5e9e','IDF');f={}
 for x in r['flash_tuple']:
  off=int(x['offset'],0);b=d[x['artifact_path']];req(off not in f and sha(b)==x['sha256'] and len(b)==x['bytes'],'flash tuple');f[off]=b
 req(set(f)=={0,0x8000,0x10000},'offsets');app=f[0x10000];dev=bytes.fromhex('12010002ef0201403a30')+pid.to_bytes(2,'little')+bytes.fromhex('000101020301');req(app.count(dev)==1,'device identity');req(sum(sha(app[m.start():m.start()+211])==CFG for m in re.finditer(bytes.fromhex('0902d3000401008032'),app))==1,'configuration');return f,dev.hex()
def preview(b):
 with wave.open(io.BytesIO(b),'rb') as w:
  p=w.getparams();req(p[:3]==(1,2,48000) and p.comptype=='NONE','WAV format');a=array.array('h');a.frombytes(w.readframes(p.nframes));req(len(a)==p.nframes,'WAV length')
 if sys.byteorder!='little':a.byteswap()
 peak=max(map(abs,a));req(0<peak<32767,'silent/clipped WAV');a=array.array('h',(int(x/8) for x in a))
 if sys.byteorder!='little':a.byteswap()
 out=io.BytesIO()
 with wave.open(out,'wb') as w:w.setparams(p);w.writeframes(a.tobytes())
 return out.getvalue(),peak,p.nframes
def main(joint,inputs,out):
 req(not out.exists(),'output already exists');old=load_speech(joint);d=dict(old);receipt=json.loads(d['receipt.json']);req(len(receipt['profiles'])==4 and receipt['unique_profiles_including_population']==22 and len(receipt['native_wavs'])==150,'baseline counts');previous=receipt['profiles'][2];req(previous['specimen']==SPEC and previous['pid']=='80C3' and previous['artifact']==15374292590,'baseline profile')
 target_raw,target=artifact(inputs,15569085250);donor_raw,donor=artifact(inputs,15421127860);native_raw,native=artifact(inputs,15419174674);overlay=json.loads(target['overlay.json']);identity=json.loads(target['identity-receipt.json']);req(target['candidate-commit.txt'].decode().strip()==CANDIDATE and overlay['original_source']==DONOR and overlay['original_artifact']==15421127860 and identity['overlay']==overlay and identity['result']=='PASS','identity overlay');f,dev=flash(target,overlay['overlay_commit_local'],0x80c3);of,_=flash(donor,DONOR,0x80b3);req(sha(f[0x10000])==APP and f[0x8000]==of[0x8000] and identity['application_sha256']==APP and identity['device_hex']==dev,'app/partition identity')
 prefix='firmware/'+SPEC+'/';removed={k for k in d if k.startswith(prefix)};req(len(removed)==len(target),'firmware inventory');req({k[len(prefix):] for k in removed}==set(target),'firmware path mismatch');d.update({prefix+k:v for k,v in target.items()});old_wrappers=['original-ci/target-15316805976.zip','original-ci/successor-15374292590.zip','original-ci/native-15316221122.zip'];new_wrappers=['original-ci/target-15421127860.zip','original-ci/successor-15569085250.zip','original-ci/native-15419174674.zip']
 for k in old_wrappers:del d[k]
 for k,v in zip(new_wrappers,[donor_raw,target_raw,native_raw]):d[k]=v
 nr=json.loads(native['receipt.json']);rows={f'{mode}-{x["id"]}.wav':x for mode,g in nr.items() for x in g['rows']};req(set(nr)=={'0','1','2','3'} and len(rows)==76 and set(rows)=={k for k in native if k.endswith('.wav')},'native receipt coverage');replaced=[];newrows=[]
 for row in receipt['native_wavs']:
  k=row['original'];p=row['preview'];req(sha(d[k])==row['original_sha256'] and sha(d[p])==row['preview_sha256'],'baseline PCM provenance')
  if k.startswith('audio-original/neurovox/'):
   name=k.rsplit('/',1)[1];b=native[name];r=rows[name];v,peak,frames=preview(b);req(sha(b)==r['sha256'] and r['clipped']==0 and abs(peak/32768-r['peak'])<1e-12 and frames==row['frames'],'conditioned WAV receipt');d[k]=b;d[p]=v;replaced.append(name);row=dict(original=k,preview=p,original_sha256=sha(b),preview_sha256=sha(v),peak=peak,frames=frames)
  newrows.append(row)
 req(set(replaced)==set(rows) and len(replaced)==76,'replacement coverage')
 receipt['profiles'][2]=dict(specimen=SPEC,source=DONOR,artifact=15569085250,archive_sha256=PINS[15569085250],original_artifact=15421127860,overlay_commit=overlay['overlay_commit_local'],overlay_tree=overlay['overlay_tree'],vid='303A',pid='80C3',device_hex=dev,configuration_sha256=CFG,app_sha256=APP,app_bytes=len(f[0x10000]),bootloader_sha256=sha(f[0]),partition_sha256=sha(f[0x8000]),bootloader_comparison={'original_sha256':sha(of[0]),'successor_sha256':sha(f[0]),'byte_equal':of[0]==f[0],'scope':'independent #40 target adjudication at #38 comment 7336136059; no whole-image equivalence claim'})
 receipt.update(candidate='TTS-CONDITIONED-EVALUATOR-001',predecessor_candidate=receipt['candidate'],conditioned_candidate=CANDIDATE,conditioned_run=46805251615,conditioned_native_artifact=15419174674,predecessor_joint_sha256=JOINT,predecessor_speech_manifest_sha256=SPEECH_MANIFEST,previous_neurovox_profile=previous,native_wavs=newrows,independent_target_acceptance='bounded PASS at #38 comment 7336136059; successor package independent review pending',disposition='Draft/HOLD; physical, deployment, release and merge HOLD')
 d['receipt.json']=(json.dumps(receipt,indent=2)+'\n').encode();d['README.txt']=b'Offline four-engine speech evaluation; open index.html. Start at low system volume. Preview WAVs are fixed 1/8 amplitude. NEUROVOX at 303A:80C3 now uses conditioned #40; previous 80C3 is a mutually exclusive alternative in frozen joint 002, not a second device identity. Other three engines unchanged. No automatic flashing. Native PCM is not physical ESP32 capture or human intelligibility evidence. POLYGLOT custom live commands remain HOLD. All deployment/release/merge HOLD.\n'
 esc=html.escape;gallery=''.join(f'<tr><td>{esc(r["original"].removeprefix("audio-original/"))}</td><td><audio controls preload="none" src="{r["preview"]}"></audio></td><td><a href="{r["original"]}">Original WAV (full level)</a></td></tr>' for r in newrows)
 d['index.html']=('''<!doctype html><html lang="en"><meta charset="utf-8"><title>Conditioned four-engine speech — HOLD</title><style>body{font:16px system-ui;max-width:1000px;margin:2em auto;padding:1em}td{padding:8px;border-bottom:1px solid #ddd}audio{width:250px}a{color:#24588a}</style><h1>Four speech instruments — conditioned evaluator 001</h1><p>NEUROVOX now uses conditioned #40 at 80C3; the other three firmware profiles are unchanged. Start with low system volume. Preview tracks use fixed 1/8 amplitude; original WAVs may be loud. No autoplay. No physical or installation approval.</p><p><a href="README.txt">Instructions</a> · <a href="receipt.json">Exact artifact ledger</a></p><table><tr><th>Specimen / stimulus</th><th>Attenuated preview</th><th>Original</th></tr>'''+gallery+'</table></html>').encode()
 allowed=set(removed)|set(old_wrappers)|{'README.txt','receipt.json','index.html','SHA256SUMS.txt'}|{r[k] for r in newrows if r['original'].startswith('audio-original/neurovox/') for k in ('original','preview')};preserved=set(old)-allowed;req(all(d[k]==old[k] for k in preserved),'non-NEUROVOX drift');req(set(d)-set(old)==set(new_wrappers) and set(old)-set(d)==set(old_wrappers),'unexpected path changes');req(len(d)==359,'successor inventory');req(len({(p['vid'],p['pid']) for p in receipt['profiles']})==4,'duplicate speech identity');del d['SHA256SUMS.txt'];d['SHA256SUMS.txt']=manifest(d);namesafe(list(d));checked_manifest(d)
 links=re.findall(rb'(?:href|src)="([^"]+)"',d['index.html']);req(len(links)==302 and all(x.decode() in d for x in links),'gallery links');req(d['index.html'].count(b'<audio controls preload="none"')==150 and b'autoplay=' not in d['index.html'],'manual playback')
 out.parent.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  for k,v in sorted(d.items()):
   i=zipfile.ZipInfo(k,(2026,12,2,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,v,compresslevel=5)
 with tempfile.TemporaryDirectory(prefix='conditioned speech clean ') as tmp:
  root=P(tmp)
  with zipfile.ZipFile(out) as z:req(z.testzip() is None,'CRC');z.extractall(root)
  req({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==set(d),'extract inventory');req(all((root/k).read_bytes()==v for k,v in d.items()),'extraction bytes')
 result=dict(candidate=receipt['candidate'],archive_sha256=fd(out),archive_bytes=out.stat().st_size,source_joint_sha256=JOINT,inputs=PINS,unchanged_non_neurovox_files=len(preserved),unchanged_non_neurovox_wav_pairs=74,conditioned_wav_pairs=76,firmware_profiles=4,manifest_entries=358,extracted_files=359,gallery_links=len(links),outcome='PASS',physical='NOT-RUN',independent_package_acceptance='HOLD');out.with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('joint',type=P);p.add_argument('inputs',type=P);p.add_argument('output',type=P);a=p.parse_args();main(a.joint,a.inputs,a.output)
