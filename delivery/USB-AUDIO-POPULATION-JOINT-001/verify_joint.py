"""Verify extraction and new preview behavior without executing firmware."""
import hashlib, io, json, re, struct, tempfile, wave, zipfile, sys
from pathlib import Path
from html.parser import HTMLParser
from population_assembler import members, require, sha
class Links(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs); require('autoplay' not in d,'autoplay'); self.links.extend(d[k] for k in ('src','href') if k in d)
def check(p):
    with zipfile.ZipFile(p) as z, tempfile.TemporaryDirectory(prefix='USB audio clean ') as tmp:
        names=members(z); rows={}; root=Path(tmp)
        for l in z.read('SHA256SUMS').decode().splitlines():
            h,n=l.split('  ',1); require(n in names and n not in rows,'manifest entry'); rows[n]=h
        require(set(rows)|{'SHA256SUMS'}==names and 'SHA256SUMS' not in rows,'coverage'); rows['SHA256SUMS']=sha(z.read('SHA256SUMS'))
        for n,h in rows.items():
            data=z.read(n); target=root/n; target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(data); require(sha(target.read_bytes())==h,'extracted hash '+n)
        require({x.relative_to(root).as_posix() for x in root.rglob('*') if x.is_file()}==names,'extracted file set')
        print('extracted',len(names),flush=True)
        count=0; peak=0
        for n in sorted(names):
            if not n.startswith('quiet/') or not n.endswith('.wav'): continue
            with wave.open(str(root/n),'rb') as q,wave.open(str(root/('population/'+n[6:])),'rb') as o:
                require(q.getparams()==o.getparams(),'format'); nframes=q.getnframes(); fmt='<%dh'%(nframes*2); a=struct.unpack(fmt,o.readframes(nframes)); b=struct.unpack(fmt,q.readframes(nframes)); require(all(y==int(x/8) for x,y in zip(a,b)),'preview attenuation'); peak=max(peak,max(map(abs,b))); count+=1
        require(count==103,'preview count'); parser=Links(); parser.feed((root/'index.html').read_text()); require(all(x in names for x in parser.links),'missing gallery link'); require(len(parser.links)==209,'gallery count')
        r=json.loads((root/'joint-receipt.json').read_text()); r.update(package_sha256=sha(p.read_bytes()),package_bytes=p.stat().st_size,clean_extract_files=len(names),max_relative_path=max(map(len,names)),new_preview_sample_checks=count,new_preview_max_peak=peak,root_gallery_links=len(parser.links)); p.with_suffix('.json').write_text(json.dumps(r,indent=2)+'\n'); print('PASS',count,'preview pairs',len(parser.links),'links',len(names),'extracted files',flush=True)
if __name__=='__main__': check(Path(sys.argv[1]))
