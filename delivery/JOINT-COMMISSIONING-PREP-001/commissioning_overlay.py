"""Add authenticated commissioning assets to a validated joint file map.
No archive publication, device access, or qualification promotion.
The caller must pin the staging digests and per-profile candidate commits
from the independently reviewed donor, not derive them from untrusted input.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

STAGED = frozenset(('PHYSICAL-EVALUATION.md', 'matched.html',
    'tools/tts/tts_serial.py', 'tools/tts/requirements.txt',
    'tools/tts/SESSION.md', 'tools/tts/test_session.py',
    'tools/receipt/validate.py', 'tools/receipt/README.md',
    'tools/receipt/test_validate.py', 'tools/receipt/test_capture_formats.py'))
IMAGES = {'app_sha256': '00010000-tts_specimen.bin',
          'bootloader_sha256': '00000000-bootloader.bin',
          'partition_sha256': '00008000-partition-table.bin'}
PROFILES = ('TTS-01-microvox', 'TTS-02-lpc-speak', 'TTS-03-neurovox', 'TTS-04-polyglot')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def manifest(files):
    return ''.join(f'{sha(v)}  {k}\n' for k, v in sorted(files.items())).encode()


class Audition(HTMLParser):
    def __init__(self):
        super().__init__()
        self.audio = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'audio':
            require(len(attrs) == len({name for name, _ in attrs}), 'duplicate audio attributes')
        attrs = dict(attrs)
        if tag == 'audio':
            require('controls' in attrs and 'autoplay' not in attrs, 'unsafe audition control')
            self.audio.append(attrs.get('src'))
        self.links.extend(attrs[k] for k in ('href', 'src') if k in attrs)


def link_page(data, prefix):
    marker = b'</h1>'
    require(data.count(marker) == 1, 'gallery navigation boundary')
    links = (f'<p><a href="{prefix}matched.html">Matched speech audition</a> · '
             f'<a href="{prefix}PHYSICAL-EVALUATION.md">Speech commissioning guide</a></p>').encode()
    return data.replace(marker, marker + links)


def apply(base, staged, expected_digests, candidates):
    """Return a new map; base and staged are untouched, even on rejection."""
    require(set(staged) == set(expected_digests) == STAGED, 'staging inventory')
    require(all(sha(staged[k]) == expected_digests[k] for k in STAGED), 'staging digest')
    require(set(candidates) == set(PROFILES), 'candidate inventory')
    require(base['SHA256SUMS'] == manifest({k:v for k,v in base.items() if k != 'SHA256SUMS'}), 'root manifest')
    speech = {k[7:]:v for k,v in base.items() if k.startswith('speech/')}
    require(speech['SHA256SUMS.txt'] == manifest({k:v for k,v in speech.items() if k != 'SHA256SUMS.txt'}), 'speech manifest')
    folded = {k.casefold() for k in base}
    require(len(folded) == len(base), 'case-insensitive base collision')
    for path in STAGED:
        full = 'speech/' + path
        require(full.casefold() not in folded and not any(p.startswith(full.casefold()+'/') for p in folded), 'staging collision: '+path)
        require(not any('/'.join(full.casefold().split('/')[:i]) in folded for i in range(1,len(full.split('/')))), 'staging parent collision: '+path)
    profiles = json.loads(speech['receipt.json'])['profiles']
    require(tuple(p['specimen'] for p in profiles) == PROFILES, 'speech profile order')
    guide = staged['PHYSICAL-EVALUATION.md'].decode()
    # Execute only the digest-authenticated validator's hardware-free template CLI.
    with tempfile.TemporaryDirectory(prefix='speech pin check ') as tmp:
        validator = Path(tmp) / 'validate.py'
        validator.write_bytes(staged['tools/receipt/validate.py'])
        for p in profiles:
            name = p['specimen']
            run = subprocess.run([sys.executable, '-I', '-B', str(validator), 'template', name], capture_output=True, timeout=15, check=True)
            template = json.loads(run.stdout)
            expected = {k:p[k] for k in ('source','overlay_commit','vid','pid','artifact',*IMAGES)}
            expected['candidate'] = candidates[name]
            require(template['specimen'] == name and template['identity'] == expected, 'stale validator identity: '+name)
            heading = f"## {name} — {p['vid']}:{p['pid']}"
            require(guide.count(heading) == 1, 'guide profile: '+name)
            block = guide.split(heading,1)[1].split('\n## ',1)[0]
            require(all(f'`{p[k]}`' in block for k in ('source','overlay_commit','artifact',*IMAGES)), 'stale guide identity: '+name)
            for key, filename in IMAGES.items():
                require(sha(speech[f'firmware/{name}/flash/{filename}']) == p[key], 'firmware mismatch: '+name+'/'+key)
    page = Audition()
    page.feed(staged['matched.html'].decode())
    require(len(page.audio) == 119 and len(set(page.audio)) == 119, 'matched audition inventory')
    require(all(isinstance(p,str) and p.startswith('audio-preview/') and p.endswith('.wav') for p in page.audio), 'non-preview audio')
    require(all(p in speech for p in page.links), 'missing matched gallery link')
    result = dict(base)
    result.update({'speech/'+k:v for k,v in staged.items()})
    result['index.html'] = link_page(base['index.html'], 'speech/')
    result['speech/index.html'] = link_page(base['speech/index.html'], '')
    result['START-HERE.txt'] += b'\nSpeech: open speech/matched.html for matched previews and speech/PHYSICAL-EVALUATION.md for offline checks and separately authorized commissioning. Physical, deployment and release remain HOLD.\n'
    result['speech/SHA256SUMS.txt'] = manifest({k[7:]:v for k,v in result.items() if k.startswith('speech/') and k != 'speech/SHA256SUMS.txt'})
    result['SHA256SUMS'] = manifest({k:v for k,v in result.items() if k != 'SHA256SUMS'})
    return result
