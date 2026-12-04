"""Synthetic package fixtures; never a device or accepted distribution."""
import copy
import json
import unittest
import commissioning_overlay as m


def fixture():
    speech = {'index.html': b'<h1>Speech</h1>', 'README.txt': b'fixture'}
    profiles, candidates, templates, blocks = [], {}, {}, []
    for i, name in enumerate(m.PROFILES):
        p = dict(specimen=name, source='a'*40, overlay_commit='b'*40,
                 vid='303A', pid=f'80C{i+1}', artifact=i+1)
        for key, path in m.IMAGES.items():
            data = (name+path).encode()
            speech[f'firmware/{name}/flash/{path}'] = data
            p[key] = m.sha(data)
        candidates[name] = 'c'*40
        templates[name] = dict(specimen=name, identity=dict(candidate=candidates[name], **{k:v for k,v in p.items() if k != 'specimen'}))
        blocks.append(f"## {name} — {p['vid']}:{p['pid']}\n"+' '.join(f'`{p[k]}`' for k in ('source','overlay_commit','artifact',*m.IMAGES)))
        profiles.append(p)
    controls = []
    for i in range(119):
        path = f'audio-preview/{i}.wav'
        speech[path] = b'fixture only'
        controls.append(f'<audio controls src="{path}"></audio>')
    speech['receipt.json'] = json.dumps(dict(profiles=profiles)).encode()
    speech['SHA256SUMS.txt'] = m.manifest(speech)
    base = {'speech/'+k:v for k,v in speech.items()}
    base.update({'index.html': b'<h1>Joint</h1>', 'START-HERE.txt': b'fixture', 'windows/recorder.dll': b'unchanged', 'population/index.html': b'unchanged'})
    base['SHA256SUMS'] = m.manifest(base)
    staged = dict.fromkeys(m.STAGED, b'fixture')
    staged.update({'PHYSICAL-EVALUATION.md': '\n'.join(blocks).encode(),
                   'matched.html': ''.join(controls).encode(),
                   'tools/receipt/validate.py': ('import sys,json\nprint(json.dumps('+repr(templates)+'[sys.argv[2]]))\n').encode()})
    return base, staged, candidates


def rehash(base):
    base['speech/SHA256SUMS.txt'] = m.manifest({k[7:]:v for k,v in base.items() if k.startswith('speech/') and k != 'speech/SHA256SUMS.txt'})
    base['SHA256SUMS'] = m.manifest({k:v for k,v in base.items() if k != 'SHA256SUMS'})


def run(base, staged, candidates):
    return m.apply(base, staged, {k:m.sha(v) for k,v in staged.items()}, candidates)


class OverlayTests(unittest.TestCase):
    def test_additive_navigation_and_manifests(self):
        base, staged, candidates = fixture()
        before = copy.deepcopy(base)
        result = run(base, staged, candidates)
        self.assertEqual(base, before)
        self.assertEqual(set(result)-set(base), {'speech/'+k for k in m.STAGED})
        self.assertEqual({k for k in base if base[k]!=result[k]}, {'index.html','START-HERE.txt','speech/index.html','speech/SHA256SUMS.txt','SHA256SUMS'})
        self.assertIn(b'speech/matched.html',result['index.html'])
        self.assertIn(b'href="matched.html"',result['speech/index.html'])
        copy_result = dict(result); rehash(copy_result); self.assertEqual(copy_result,result)

    def test_stale_pins_and_payload(self):
        for kind in ('candidate','profile','guide','firmware'):
            base, staged, candidates = fixture()
            if kind == 'candidate': candidates[m.PROFILES[3]] = 'd'*40
            elif kind == 'profile':
                r = json.loads(base['speech/receipt.json']); r['profiles'][3]['artifact'] = 999
                base['speech/receipt.json'] = json.dumps(r).encode(); rehash(base)
            elif kind == 'guide': staged['PHYSICAL-EVALUATION.md'] = staged['PHYSICAL-EVALUATION.md'].replace(b'`4`', b'`999`')
            else: base['speech/firmware/'+m.PROFILES[3]+'/flash/'+m.IMAGES['app_sha256']] = b'wrong'; rehash(base)
            with self.subTest(kind=kind), self.assertRaises(ValueError): run(base,staged,candidates)

    def test_archive_collision_and_audition_controls(self):
        for kind in ('collision','parent','digest','autoplay','missing','manifest'):
            base, staged, candidates = fixture()
            pins = {k:m.sha(v) for k,v in staged.items()}
            if kind == 'collision': base['speech/MATCHED.HTML'] = b'old'; rehash(base)
            elif kind == 'parent': base['speech/tools'] = b'old'; rehash(base)
            elif kind == 'digest': staged['matched.html'] += b'changed'
            elif kind == 'autoplay': staged['matched.html'] = staged['matched.html'].replace(b'controls',b'controls autoplay'); pins['matched.html'] = m.sha(staged['matched.html'])
            elif kind == 'missing': del base['speech/audio-preview/0.wav']; rehash(base)
            else: base['population/index.html'] = b'changed'
            with self.subTest(kind=kind), self.assertRaises(ValueError): m.apply(base,staged,pins,candidates)

if __name__ == '__main__': unittest.main()
