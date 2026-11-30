import io,json,zipfile,posixpath,sys,hashlib
from html.parser import HTMLParser
from urllib.parse import unquote,urlsplit
from pathlib import Path
from assemble import members,manifest,descriptor
class Links(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.autoplay=0
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k=='autoplay':self.autoplay+=1
            if k in ('href','src') and v:self.links.append(v)
def sha(b):return hashlib.sha256(b).hexdigest()
root=Path(__file__).parent;r=json.loads((root/'receipt.json').read_text());prior=json.loads(Path(sys.argv[1]).read_text());old={x['pid']:x for x in prior['rows'] if x['lane']!='tts'}
assert len(old)==18
for x in r['profiles']:
    p=old[x['pid']];assert p['hex']==x['device_hex'] and p['configuration']['sha256']==x['configuration_sha256']
negative=[]
for title,paths in [('traversal',['../evil']),('drive',['C:/evil']),('device',['COM¹.txt']),('directory-case',['a/one','A/two']),('file-directory',['a','a/b']),('file-case',['a','A']),('trailing-dot',['bad.'])]:
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for p in paths:z.writestr(p,b'x')
    try:
        with zipfile.ZipFile(b) as z:members(z)
    except ValueError:negative.append(title)
    else:raise AssertionError(title)
for title,m in [('wrong-digest','0'*64+'  a\n'),('uncovered',''),('duplicate-manifest',sha(b'x')+'  a\n'+sha(b'x')+'  a\n')]:
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('a',b'x');z.writestr('SHA256SUMS',m)
    try:
        with zipfile.ZipFile(b) as z:manifest(z)
    except ValueError:negative.append(title)
    else:raise AssertionError(title)
with zipfile.ZipFile(root/'USBaudio-cumulative-HOLD.zip') as z:
    names=set(z.namelist());links=0;external=[]
    for n in ['index.html','synth-audition/index.html','USB-FX-POPULATION-001/index.html']:
        parser=Links();parser.feed(z.read(n).decode());assert not parser.autoplay
        for l in parser.links:
            u=urlsplit(l)
            if u.scheme or u.netloc:external.append(l);continue
            if not u.path:continue
            target=posixpath.normpath(posixpath.join(posixpath.dirname(n),unquote(u.path)));assert target in names,(n,l,target);links+=1
    for n in ['USB-FX-POPULATION-001/qualification/fx-native-'+x+'/native-receipt.json' for x in ['clang-o3','gcc-o2','sanitizers']]:
        d=json.loads(z.read(n));print(n, str(d)[:250])
res=dict(old_descriptor_matches=18,local_gallery_links=links,external_gallery_links=external,autoplay=0,negative_cases=negative,physical='NOT-RUN',browser_playback='NOT-RUN')
(root/'additional-checks.json').write_text(json.dumps(res,indent=2)+'\n');print(res)
