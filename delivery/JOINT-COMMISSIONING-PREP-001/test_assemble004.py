"""Synthetic end-to-end packaging, not actual donor or Windows evidence."""
import io, json, tempfile, unittest, wave, zipfile
from pathlib import Path
from unittest.mock import patch
import assemble004 as a
import commissioning_overlay as o
from test_commissioning_overlay import fixture, rehash


def wav(samples):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setparams((1,2,48000,0,'NONE','not compressed'))
        w.writeframes(b''.join(x.to_bytes(2,'little',signed=True) for x in samples))
    return buf.getvalue()


def zipmap(path, files):
    with zipfile.ZipFile(path,'x') as z:
        for k,v in files.items(): z.writestr(k,v)


def prepare(root):
    base, staged, candidates = fixture()
    old = {k[7:]:v for k,v in base.items() if k.startswith('speech/')}
    receipt = json.loads(old['receipt.json']); rows = []
    for i,p in enumerate(receipt['profiles']):
        name = p['specimen']; p['device_hex'] = (bytes.fromhex('12010002ef0201403a30') + (0x80c1+i).to_bytes(2, 'little') + bytes.fromhex('000101020301')).hex()
        key = f'firmware/{name}/flash/{o.IMAGES["app_sha256"]}'
        old[key] = bytes.fromhex(p['device_hex'])+old[key]; p['app_sha256'] = a.sha(old[key])
    for i in range(119):
        del old[f'audio-preview/{i}.wav']
        engine = 'polyglot' if i==118 else 'neurovox'
        x=f'audio-original/{engine}/{i}.wav'; y=x.replace('audio-original','audio-preview')
        old[x]=wav([800,-801]);old[y]=wav([100,-100]);rows.append(dict(original=x,preview=y,original_sha256=a.sha(old[x]),preview_sha256=a.sha(old[y]),frames=2))
    receipt['native_wavs']=rows;old['receipt.json']=json.dumps(receipt).encode()
    old['index.html'] = ('<h1>Speech</h1>'+''.join(f'<audio controls src="{r["preview"]}"></audio>' for r in rows)).encode()
    old['SHA256SUMS.txt']=a.manifest({k:v for k,v in old.items() if k!='SHA256SUMS.txt'})
    base={k:v for k,v in base.items() if not k.startswith('speech/')};base.update({'speech/'+k:v for k,v in old.items()})
    base['INPUTS.json']=b'{}'; base['population/receipt.json']=json.dumps(dict(profiles=[dict(vid='303A',pid=f'{i:04X}') for i in range(18)])).encode()
    base['index.html']=b'<h1>conditioned joint evaluator 003</h1>'+b'<audio controls src="population/index.html"></audio>'*103
    rehash(base)
    speech=dict(old); r=json.loads(speech['receipt.json']); p=r['profiles'][3];p['source']='d'*40
    key=f'firmware/{p["specimen"]}/flash/{o.IMAGES["app_sha256"]}';speech[key]+=b'corrected';p['app_sha256']=a.sha(speech[key])
    row=r['native_wavs'][-1];speech[row['original']]=wav([1600,-1601]);speech[row['preview']]=wav([200,-200]);row['original_sha256']=a.sha(speech[row['original']]);row['preview_sha256']=a.sha(speech[row['preview']])
    speech['receipt.json']=json.dumps(r).encode();speech['SHA256SUMS.txt']=a.manifest({k:v for k,v in speech.items() if k!='SHA256SUMS.txt'})
    staged['matched.html']=speech['index.html']
    staged['PHYSICAL-EVALUATION.md']='\n'.join(f"## {p['specimen']} — {p['vid']}:{p['pid']}\n"+' '.join(f'`{p[k]}`' for k in ('source','overlay_commit','artifact',*o.IMAGES)) for p in r['profiles']).encode()
    templates={p['specimen']:dict(specimen=p['specimen'],identity=dict(candidate=candidates[p['specimen']],**{k:p[k] for k in ('source','overlay_commit','vid','pid','artifact',*o.IMAGES)})) for p in r['profiles']}
    staged['tools/receipt/validate.py']=('import sys,json\nprint(json.dumps('+repr(templates)+'[sys.argv[2]]))\n').encode()
    stage=root/'stage';stage.mkdir()
    for k,v in staged.items():
        path=stage/k;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(v)
    bp=root/'base.zip';sp=root/'speech.zip';zipmap(bp,base);zipmap(sp,speech)
    pins=dict(candidate='USB-AUDIO-JOINT-COMMISSIONING-004',base_sha256=a.digest(bp),speech_sha256=a.digest(sp),speech_files=len(speech),speech_pairs=119,staged_sha256={k:a.sha(v) for k,v in staged.items()},profile_candidates=candidates,speech_changes={k:[a.sha(old[k]),a.sha(speech[k])] for k in old if old[k]!=speech[k]})
    return bp,sp,stage,pins,base,speech


class Assembly(unittest.TestCase):
    def test_cold_archive_and_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);bp,sp,stage,pins,base,speech=prepare(root);pin=root/'pins.json';out=root/'out.zip'
            def run(pins,out=out):
                pin.write_text(json.dumps(pins));return a.assemble(bp,sp,stage,pin,a.digest(pin),out)
            with patch.multiple(a,BASE_SHA=a.digest(bp),BASE_COUNT=len(base)):
                result=run(pins);self.assertEqual(result['archive_sha256'],a.digest(out));self.assertEqual(result['windows'],'NOT-RUN')
                with zipfile.ZipFile(out) as z:
                    files={n:z.read(n) for n in z.namelist()};a.verify(files,'SHA256SUMS')
                    self.assertEqual(files['windows/recorder.dll'],base['windows/recorder.dll'])
                    self.assertIn(b'joint commissioning evaluator 004',files['index.html'])
                    self.assertEqual(files['speech/receipt.json'],speech['receipt.json'])
                with self.assertRaisesRegex(ValueError,'output exists'):run(pins)
                for field,value,err in [('speech_sha256','0'*64,'archive pin'),('speech_changes',{},'unreviewed speech differential'),('profile_candidates',{},'candidate inventory')]:
                    bad=dict(pins);bad[field]=value;dest=root/'refused.zip'
                    with self.subTest(field=field),self.assertRaisesRegex(ValueError,err):run(bad,dest)
                    self.assertFalse(dest.exists())
                with self.assertRaisesRegex(ValueError,'handoff pin digest'):a.assemble(bp,sp,stage,pin,'0'*64,root/'refused.zip')

    def test_ordinary_speech_gallery(self):
        for kind in ('original-download', 'full-level', 'duplicate', 'encoded-duplicate', 'duplicate-src-attribute'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                bp, sp, stage, pins, base, speech = prepare(root)
                rows = json.loads(speech['receipt.json'])['native_wavs']
                first, second = rows[0]['preview'], rows[1]['preview']
                original = rows[0]['original']
                def src(path):
                    return ('src="'+path+'"').encode()
                page = speech['index.html']
                if kind == 'original-download':
                    page += ('<a href="'+original+'" download>Original WAV</a>').encode()
                elif kind == 'full-level':
                    page = page.replace(src(first), src(original), 1)
                elif kind == 'duplicate':
                    page = page.replace(src(second), src(first), 1)
                elif kind == 'duplicate-src-attribute':
                    page = page.replace(src(first), src(original)+b' '+src(first), 1)
                else:
                    page = page.replace(src(second), src(first.replace('audio-preview', '%61udio-preview')), 1)
                speech['index.html'] = page
                speech['SHA256SUMS.txt'] = a.manifest({k:v for k,v in speech.items() if k != 'SHA256SUMS.txt'})
                old = {k[7:]:v for k,v in base.items() if k.startswith('speech/')}
                pins['speech_changes'] = {k:[a.sha(old[k]) if k in old else None, a.sha(speech[k]) if k in speech else None] for k in old.keys() | speech.keys() if old.get(k) != speech.get(k)}
                sp.unlink(); zipmap(sp, speech); pins['speech_sha256'] = a.digest(sp)
                pin = root/'pins.json'; pin.write_text(json.dumps(pins)); out = root/'out.zip'
                with patch.multiple(a, BASE_SHA=a.digest(bp), BASE_COUNT=len(base)):
                    if kind == 'original-download':
                        a.assemble(bp, sp, stage, pin, a.digest(pin), out)
                        with zipfile.ZipFile(out) as z:
                            self.assertIn(('href="'+original+'" download').encode(), z.read('speech/index.html'))
                    else:
                        error = ('duplicate audio attributes' if kind == 'duplicate-src-attribute' else
                                 'speech gallery must reference each attenuated preview exactly once')
                        with self.assertRaisesRegex(ValueError, error):
                            a.assemble(bp, sp, stage, pin, a.digest(pin), out)
                        self.assertFalse(out.exists())

    def test_windows_path_aliases(self):
        for names in [['A/x','a/y'],['x/y','x'],['x','x/y'],['COM¹.bin'],['../bad']]:
            with self.subTest(names=names),self.assertRaises(ValueError):a.namesafe(names)

if __name__=='__main__':unittest.main()
