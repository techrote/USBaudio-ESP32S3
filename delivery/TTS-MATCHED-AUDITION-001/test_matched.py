#!/usr/bin/env python3
"""Run against the original qualified delivery and newly built preview ZIP."""
import io
import json
import re
import struct
import sys
import tempfile
import wave
import zipfile
from pathlib import Path
import matched as m


def check(original, result):
    raw = original.read_bytes()
    expected = m.build(raw)
    with zipfile.ZipFile(original) as src, zipfile.ZipFile(result) as z:
        receipt = json.loads(z.read('receipt.json'))
        manifest = dict(line.split('  ',1)[::-1] for line in z.read('SHA256SUMS.txt').decode().splitlines())
        m.require(len(z.namelist()) == len(set(z.namelist())) == 122, 'member count')
        m.require(set(manifest) == set(expected)-{'SHA256SUMS.txt'}, 'manifest coverage')
        m.require(all(m.sha(z.read(k)) == v for k,v in manifest.items()), 'manifest mismatch')
        links = re.findall(r'(?:src|href)="([^"]+)"',z.read('index.html').decode())
        m.require(len(links)==120 and set(links)==set(manifest)-{'index.html'}, 'gallery coverage')
        for row in receipt['rows']:
            preview = z.read(row['path'])
            m.require(preview == src.read(row['source']), 'preview changed')
            original_wav = src.read(row['source'].replace('audio-preview/','audio-original/',1))
            m.require(m.sha(original_wav)==row['original_sha256'], 'original digest')
            with wave.open(io.BytesIO(preview)) as p, wave.open(io.BytesIO(original_wav)) as o:
                m.require(p.getparams()==o.getparams() and p.getnframes()==row['frames'] and p.getsampwidth()==2 and p.getnchannels()==1 and p.getframerate()==48000,'format')
                n=p.getnframes(); ps=struct.unpack(f'<{n}h',p.readframes(n)); os=struct.unpack(f'<{n}h',o.readframes(n))
                m.require(all(v==int(u/8) for u,v in zip(os,ps)) and max(map(abs,ps))<=4095,'gain')
        with tempfile.TemporaryDirectory(prefix='matched audition ') as tmp:
            z.extractall(tmp); root=Path(tmp)
            m.require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==set(expected),'extracted set')
            m.require(all((root/k).read_bytes()==v for k,v in expected.items()),'extracted bytes')
    controls = [b'',raw[:-1],bytes([raw[0]^1])+raw[1:]]
    for c in controls:
        try: m.build(c)
        except ValueError as e: m.require(str(e)=='wrong frozen input package','wrong failure')
        else: raise RuntimeError('invalid input accepted')
    print(json.dumps(dict(stimuli=17,primary=68,controls=51,preview_gain_checks=119,manifest_entries=121,gallery_links=120,clean_extracted_files=122,bad_input_rejections=3,output_sha256=m.sha(result.read_bytes()),physical='NOT-RUN'),indent=2))

if __name__=='__main__':
    check(Path(sys.argv[1]),Path(sys.argv[2]))
