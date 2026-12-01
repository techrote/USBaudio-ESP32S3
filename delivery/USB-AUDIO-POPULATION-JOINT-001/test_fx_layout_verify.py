"""Synthetic regression of the frozen FX layout witness; no hardware or downloads."""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import fx_layout_verify as v


def archive(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def sums(files):
    return ''.join(f'{v.sha(data)}  {name}\n' for name, data in files.items()).encode('ascii')


def fixture(n):
    app = f'fx{n:02d}_uac.bin'
    elf = f'fx{n:02d}_uac.elf'
    prefix = f'USB-FX-POPULATION-001/FX-{n:02d}/firmware/'
    flat = {'bootloader.bin': b'synthetic boot', 'partition-table.bin': b'synthetic partitions',
            app: f'synthetic application {n}'.encode(), elf: f'synthetic ELF {n}'.encode()}
    expanded = {'bootloader/bootloader.bin': flat['bootloader.bin'],
                'partition_table/partition-table.bin': flat['partition-table.bin'],
                app: flat[app], elf: flat[elf]}
    args = {'flash_files': {'0x0': 'bootloader/bootloader.bin',
                            '0x8000': 'partition_table/partition-table.bin', '0x10000': app},
            'extra_esptool_args': {'chip': 'esp32s3'},
            'bootloader': {'offset': '0x0', 'file': 'bootloader/bootloader.bin'},
            'partition-table': {'offset': '0x8000', 'file': 'partition_table/partition-table.bin'},
            'app': {'offset': '0x10000', 'file': app}}
    raw = json.dumps(args).encode()
    target = dict(flat, SHA256SUMS=sums(flat), **{'flasher_args.json': raw, 'source.txt': v.SOURCE})
    owner = dict(expanded, SHA256SUMS=sums(expanded), **{'flasher_args.json': raw})
    return target, owner, prefix, v.sha(flat[app])


def verify(n, target, owner, prefix, app_hash):
    with patch.object(v, 'PINS', {n: (0, '', app_hash)}):
        with zipfile.ZipFile(io.BytesIO(archive(target))) as t:
            with zipfile.ZipFile(io.BytesIO(archive({prefix+k: b for k, b in owner.items()}))) as e:
                return v.verify(n, t, e)


class FxLayoutTests(unittest.TestCase):
    def test_six_profile_temporary_layouts(self):
        for n in range(5, 11):
            with self.subTest(profile=n):
                t, e, p, h = fixture(n)
                result = verify(n, t, e, p, h)
                self.assertEqual(set(result), {'bootloader', 'partition-table', 'app'})
                self.assertEqual(result['app']['sha256'], h)
                self.assertEqual(result['bootloader']['declared'], 'bootloader/bootloader.bin')
                self.assertEqual(result['partition-table']['declared'], 'partition_table/partition-table.bin')
                self.assertNotIn('bootloader/bootloader.bin', t)

    def test_inner_rejections(self):
        cases = {
            'wrong source': ('source identity', lambda t,e: t.update({'source.txt':'wrong'})),
            'missing image': ('unexpected target layout', lambda t,e: t.pop('bootloader.bin')),
            'changed app': ('image mismatch: app', lambda t,e: t.update({'fx05_uac.bin':b'changed'})),
            'duplicate manifest': ('duplicate manifest path', lambda t,e: t.update(SHA256SUMS=t['SHA256SUMS']+t['SHA256SUMS'])),
            'changed expanded boot': ('image mismatch: bootloader', lambda t,e: e.update({'bootloader/bootloader.bin':b'changed'})),
            'changed ELF': ('ELF mismatch', lambda t,e: e.update({'fx05_uac.elf':b'changed'})),
            'case collision': ('duplicate/case collision', lambda t,e: t.update({'BOOTLOADER.BIN':b'collision'})),
            'unexpected nested target': ('unexpected target layout', lambda t,e: t.update({'bootloader/bootloader.bin':b'boot'})),
            'missing manifest row': ('flat manifest coverage', lambda t,e: t.update(SHA256SUMS=b'\n'.join(t['SHA256SUMS'].splitlines()[1:])+b'\n')),
            'argument disagreement': ('expanded arguments differ', lambda t,e: t.update({'flasher_args.json':b'{}'})),
        }
        for name, (message, mutate) in cases.items():
            with self.subTest(case=name):
                t, e, p, h = fixture(5)
                mutate(t,e)
                with self.assertRaisesRegex(ValueError, message):
                    verify(5,t,e,p,h)

    def test_both_argument_copies_mutated(self):
        for key, value, error in [('map', '0x9000', 'unexpected image map'),
                                  ('chip', 'esp32', 'unexpected chip'),
                                  ('role', '0x9000', 'role mismatch'),
                                  ('duplicate', None, 'duplicate JSON key')]:
            with self.subTest(case=key):
                t,e,p,h = fixture(5)
                args = json.loads(t['flasher_args.json'])
                if key == 'map': args['flash_files'][value] = args['flash_files'].pop('0x8000')
                if key == 'chip': args['extra_esptool_args']['chip'] = value
                if key == 'role': args['partition-table']['offset'] = value
                raw = json.dumps(args).encode()
                if key == 'duplicate': raw = b'{"app":{},'+raw[1:]
                t['flasher_args.json'] = e['flasher_args.json'] = raw
                with self.assertRaisesRegex(ValueError, error):
                    verify(5,t,e,p,h)

    def test_application_pin_independent_of_manifests(self):
        t,e,p,h = fixture(5)
        with self.assertRaisesRegex(ValueError, 'application pin'):
            verify(5,t,e,p,'0'*64)

    def test_outer_and_inner_archive_binding(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            t,e,p,h = fixture(5)
            target = archive(t)
            inner = archive({p+k:b for k,b in e.items()})
            name = 'USB-FX-POPULATION-001.zip'
            owner = archive({name:inner, name+'.sha256':sums({name:inner})})
            op = root/'github-actions-artifact-1.zip'
            tp = root/'github-actions-artifact-2.zip'
            op.write_bytes(owner)
            tp.write_bytes(target)
            with patch.object(v,'OWNER',(1,v.sha(owner))), patch.object(v,'PINS',{5:(2,v.sha(target),h)}):
                receipt = v.run(root)
                self.assertEqual(receipt['physical'],'HOLD')
                self.assertEqual(receipt['deployment'],'HOLD')
                self.assertEqual(receipt['profiles']['FX-05']['images']['app']['sha256'],h)
                tp.write_bytes(target+b'changed')
                with self.assertRaisesRegex(ValueError,'outer archive digest'):
                    v.run(root)
            tp.write_bytes(target)
            bad = archive({name:inner, name+'.sha256':sums({name:b'other'})})
            op.write_bytes(bad)
            with patch.object(v,'OWNER',(1,v.sha(bad))), patch.object(v,'PINS',{5:(2,v.sha(target),h)}):
                with self.assertRaisesRegex(ValueError,'inner archive digest'):
                    v.run(root)


if __name__ == '__main__':
    unittest.main()
