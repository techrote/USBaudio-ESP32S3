"""Distinct recovered-input owner evaluator; never substitutes historical archive pins."""
import argparse, array, hashlib, html, io, json, os, pathlib, re, shutil, sys, tempfile, wave, zipfile
from urllib.parse import quote, unquote
from html.parser import HTMLParser
P=pathlib.Path
INPUTS={
 'population':('ca23ab2431bd5979892a3f83df8ea101220bcfad2daaf0dea6e8c5f4d7c921c7','SHA256SUMS',1120),
 'speech':('17c330d2b4bb92c768b234131be7769d2ee5ec9d6e33d3b07c707ac12ddb3994','SHA256SUMS.txt',359),
 'windows':('eb336c0b93876afdba08a0952797bb2b8fd151bab49b24728eb37d86773bfc1b','SHA256SUMS',83)}
HISTORICAL={'population':'beba2ec29bf2f75518e4585b80cbf94a408630b31a5a1ebd8f6f99648b9cc476','joint':'536a9952b7c37813bca82861b1429a6a5f44515d47f55b6a3a836b246a964955'}
def digest(b): return hashlib.sha256(b).hexdigest()
def fd(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,msg):
 if not ok:raise ValueError(msg)
def safe(n):
 require(n and not n.startswith('/') and not re.search(r'[\\:\x00-\x1f<>|?*\"]',n) and all(x not in ('','.','..') and x[-1] not in ' .' and x.split('.')[0].upper() not in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]} for x in n.split('/')),f'unsafe Windows path: {n}')
 return n
def manifest(raw):
 d={}
 for row in raw.decode('utf-8').splitlines():
  m=re.fullmatch(r'([0-9a-f]{64})  (.+)',row);require(m is not None,'invalid manifest row');h,n=m.groups();safe(n);require(n not in d,'duplicate manifest path');d[n]=h
 return d
def check_names(names):
 require(len(names)==len(set(n.casefold() for n in names)),'duplicate/case collision')
 for n in names:safe(n)
def preview(data):
 with wave.open(io.BytesIO(data),'rb') as w:
  params=w.getparams();require(params[:3]==(2,2,48000) and params.comptype=='NONE','unexpected population audio format');a=array.array('h');a.frombytes(w.readframes(params.nframes));require(len(a)==params.nframes*2,'short PCM')
 if sys.byteorder!='little':a.byteswap()
 b=array.array('h',(int(x/8) for x in a));peak=max(map(abs,b),default=0);require(peak<=4096,'preview peak')
 if sys.byteorder!='little':b.byteswap()
 out=io.BytesIO()
 with wave.open(out,'wb') as w:w.setparams(params);w.writeframes(b.tobytes())
 return out.getvalue(),peak
class Links(HTMLParser):
 def __init__(self):super().__init__();self.links=[]
 def handle_starttag(self,t,a):
  self.links.extend(v for k,v in a if k in ('href','src') and v)
def build(paths,out):
 require(not out.exists(),'output already exists')
 with tempfile.TemporaryDirectory(prefix='USB joint build ') as tmp:
  root=P(tmp);donors={};preview_rows=[];peak=0
  for label,(expected,mname,count) in INPUTS.items():
   p=paths[label];require(fd(p)==expected,label+' archive identity')
   with zipfile.ZipFile(p) as z:
    names=z.namelist();check_names(names);require(len(names)==count,label+' count');m=manifest(z.read(mname));require(set(m)|{mname}==set(names) and mname not in m,label+' manifest coverage')
    for n in names:
     b=z.read(n);require(n==mname or digest(b)==m[n],label+'/'+n+' hash');dst=root/label/n;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(b)
     if label=='population' and n.endswith('.wav'):
      q='previews/'+n;v,pk=preview(b);peak=max(peak,pk);dst=root/q;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(v);preview_rows.append((n,q))
    donors[label]={'archive_sha256':expected,'files':count,'manifest_sha256':digest(z.read(mname))}
  require(len(preview_rows)==103,'population preview count')
  speech=sorted((root/'speech/audio-original').rglob('*.wav'));require(len(speech)==150,'speech original count')
  speech_previews=sorted(p for p in (root/'speech').rglob('*.wav') if not p.is_relative_to(root/'speech/audio-original'));require(len(speech_previews)==150,'speech preview count')
  # Preserve the speech gallery unchanged; new top-level gallery plays only attenuated population previews.
  esc=html.escape; rows=''.join(f'<tr><td>{esc(n)}</td><td><audio controls preload="none" src="{quote(q)}"></audio></td><td><a href="{quote("population/"+n)}">Original WAV (full level)</a></td></tr>' for n,q in sorted(preview_rows))
  (root/'index.html').write_text('''<!doctype html><meta charset="utf-8"><title>USB Audio recovered evaluator — HOLD</title><style>body{font:16px system-ui;max-width:1100px;margin:2rem auto;padding:0 1rem;background:#161b22;color:#e6edf3}a{color:#8cc8ff}td{padding:.5rem;border-bottom:1px solid #555}audio{width:280px}small{color:#aaa}</style><h1>USB Audio — recovered evaluator 002</h1><p><strong>Draft/HOLD · author evidence only.</strong> This is a distinct recovered-input distribution, not the historical joint archive. No physical enumeration, streaming, deployment or release acceptance.</p><p>Start with low listening volume. Population previews use fixed 1/8 amplitude (approximately −18 dB); no autoplay. Full-level originals include diagnostics; do not monitor them at high volume.</p><nav><p><a href="speech/index.html">Four-engine speech gallery (150 original and 150 attenuated previews)</a></p><p><a href="population/index.html">Original synth/FX gallery and firmware instructions</a></p><p><a href="windows/START-HERE.md">Windows offline recorder and production replay instructions</a> (historical archive references in this unchanged document remain historical; the present gallery is a separate candidate).</p><p><a href="INPUTS.json">Exact input pins and limitations</a> · <a href="SHA256SUMS">File hashes</a></p></nav><h2>103 synthesis and effects previews</h2><table><thead><tr><th>Specimen / stimulus</th><th>Attenuated preview</th><th>Original</th></tr></thead><tbody>'''+rows+'</tbody></table>',encoding='utf-8')
  record={'candidate':'USB-AUDIO-JOINT-RECOVERED-002','inputs':donors,'historical_unmodified_pins':HISTORICAL,'source_candidates':{'population':'a2a1e172adaf7cc57eb27d408bbe761743f9bc58','speech_identity':'749df2948312c275be0d911df18d62a3a3a61b3e','windows_adjudication':'4b989e0627b2325f84ddbf8da7f8e3b1e038ec4a'},'population_previews':103,'population_preview_peak_pcm16':peak,'speech_originals':150,'speech_previews':150,'independent_acceptance':'HOLD','physical_streaming':'NOT-RUN','release':'HOLD','historical_joint_recovery':'NOT-CLAIMED'}
  (root/'INPUTS.json').write_text(json.dumps(record,indent=2,sort_keys=True)+'\n',encoding='utf-8');(root/'assemble.py').write_bytes(P(__file__).read_bytes())
  files=sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file());check_names(files);(root/'SHA256SUMS').write_text(''.join(f'{fd(root/n)}  {n}\n' for n in files),encoding='utf-8')
  parser=Links();parser.feed((root/'index.html').read_text());require(all((root/unquote(n)).is_file() for n in parser.links),'broken root gallery link')
  with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
   for n in sorted(files+['SHA256SUMS']):
    i=zipfile.ZipInfo(n,(2000,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,(root/n).read_bytes(),compresslevel=1)
  return record

def verify(out):
 with tempfile.TemporaryDirectory(prefix='USB joint clean extraction ') as tmp:
  root=P(tmp)
  with zipfile.ZipFile(out) as z:
   names=z.namelist();check_names(names);m=manifest(z.read('SHA256SUMS'));require(set(m)|{'SHA256SUMS'}==set(names),'outer manifest coverage');z.extractall(root)
  require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==set(names),'extraction inventory')
  for n,h in m.items():require(fd(root/n)==h,'extraction hash '+n)
  for label,(_,mname,count) in INPUTS.items():
   d=manifest((root/label/mname).read_bytes());require(len(d)+1==count,'donor count');require(all(fd(root/label/n)==h for n,h in d.items()),'donor extraction hash')
  for p in (root/'previews').rglob('*.wav'):
   n=p.relative_to(root/'previews');expected,_=preview((root/'population'/n).read_bytes());require(p.read_bytes()==expected,'preview sample mismatch')
  parser=Links();parser.feed((root/'index.html').read_text());require(all((root/unquote(n)).is_file() for n in parser.links),'extracted gallery link')
  return {'files':len(names),'manifest_entries':len(m),'gallery_links':len(parser.links),'max_relative_path':max(map(len,names)),'sha256':fd(out),'bytes':out.stat().st_size,'clean_extraction':'PASS'}
if __name__=='__main__':
 a=argparse.ArgumentParser();[a.add_argument('--'+k,type=P,required=True) for k in INPUTS];a.add_argument('--out',type=P,required=True);args=a.parse_args();record=build(vars(args),args.out);record['verification']=verify(args.out);print(json.dumps(record,indent=2,sort_keys=True))
