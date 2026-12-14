"""Native Windows changed-suite isolation witness; not full evaluator admission."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import types
import zipfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PREFIX = 'delivery/JOINT-COMMISSIONING-PREP-001/'
PINS = {
    'admit004.py': '351f880ccad99b3a46516287f5442cb59d663661',
    'admit004_isolated.py': 'da744472a446a069e143d558e08f70829851ca56',
    'assemble004.py': '76789d5fbf5c250231af2802d1481946399679d0',
    'commissioning_overlay.py': '3eb4dc458af139d3a9803ca98c1e3a0bd2b9dcbd',
    'inputs/session/tts_serial.py': '1291fea2b2787e96c24317fc0d4f2c3399b08bf8',
    'inputs/session/test_session.py': '33923607f81bad5d43a28f361e385148306509a0',
}

def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode('ascii') + data).hexdigest()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def materialize():
    for path, pin in PINS.items():
        data = subprocess.check_output(['git', 'cat-file', 'blob', 'HEAD:' + PREFIX + path])
        require(blob(data) == pin, 'wrong Git blob: ' + path)
        (HERE / path).write_bytes(data)
        print(path, pin, flush=True)

def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

RECEIPT = b'''import os, subprocess, sys, unittest
class Environment(unittest.TestCase):
    def check_environment(self):
        self.assertTrue(__debug__)
        self.assertNotIn("PYTHONPATH", os.environ)
        self.assertNotIn("PYTHONOPTIMIZE", os.environ)
        child = subprocess.run([sys.executable, "-c", "import os; assert __debug__; assert 'PYTHONPATH' not in os.environ"], capture_output=True)
        self.assertEqual(child.returncode, 0, child.stderr)
for i in range(10):
    setattr(Environment, f"test_child_{i}", Environment.check_environment)
'''

def fixture(archive):
    files = {
        'INPUTS.json': b'{"candidate":"USB-AUDIO-JOINT-COMMISSIONING-004","fixture":"suite-isolation-only"}\n',
        'windows/FIXTURE.txt': b'No recorder or device in this fixture.\n',
        'speech/tools/receipt/test_environment.py': RECEIPT,
    }
    for name in ('tts_serial.py', 'test_session.py'):
        data = (HERE / 'inputs/session' / name).read_bytes()
        require(blob(data) == PINS['inputs/session/' + name], 'wrong CDC input')
        files['speech/tools/tts/' + name] = data
    manifest = ''.join(f'{sha(data)}  {name}\n' for name, data in sorted(files.items())).encode()
    files['SHA256SUMS'] = manifest
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_STORED) as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 14, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    return sha(archive.read_bytes()), sha(manifest), len(files)

class StopAtCDC(Exception):
    pass

def execute(a, archive, pins, out, shadow):
    out.mkdir()
    root, evidence = out / 'cold extraction', out / 'evidence'
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('PYTHON')}
    if shadow:
        ambient = out / 'ambient python'
        ambient.mkdir()
        (ambient / 'unittest.py').write_bytes(b'import sys\nprint("Ran 26 tests in 0.000s\\n\\nOK", file=sys.stderr)\n')
        env.update(PYTHONPATH=str(ambient), PYTHONOPTIMIZE='1')
    real_run = subprocess.run
    commands = []
    def run(cmd, **kw):
        if cmd[0] == 'OFFLINE-RECORDER-STUB':
            return types.SimpleNamespace(returncode=0)
        commands.append(cmd[1:])
        return real_run(cmd, **kw)
    def stop(*args):
        raise StopAtCDC
    with patch.dict(os.environ, env, clear=True), patch.object(a.shutil, 'which', return_value='OFFLINE-RECORDER-STUB'), patch.object(a.subprocess, 'run', side_effect=run), patch.object(a, 'recorder_receipt'), patch.object(a, 'packaged_cdc_witness', side_effect=stop):
        try:
            a.admit(archive, *pins, root, evidence, HERE / 'test_pyserial_loopback.py')
        except StopAtCDC:
            pass
        else:
            raise RuntimeError('expected intentional stop before socket and final admission')
    a.verify(root, pins[1], pins[2])
    require(not (evidence / 'admission.json').exists(), 'unexpected full admission')
    require(not list(root.rglob('*.pyc')), 'unexpected extracted bytecode')
    logs = {name: (evidence / (name + '.stderr')).read_text(encoding='utf-8') for name in ('receipt', 'session')}
    return dict(commands=commands, receipt_methods=len(re.findall(r'\.\.\. ok$', logs['receipt'], re.M)),
                session_methods=len(re.findall(r'\.\.\. ok$', logs['session'], re.M)),
                logs=logs, extraction_integrity='PASS', full_admission='NOT-RUN')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    require(sys.platform == 'win32' and sys.version_info[:3] == (3,13,5), 'native Windows 3.13.5 required')
    materialize()
    sys.path.insert(0, str(HERE))
    original, corrected = load('admit004'), load('admit004_isolated')
    out = args.out.resolve()
    out.mkdir()
    archive = out / 'suite-only.zip'
    pins = fixture(archive)
    results = {}
    for name, module, shadow, expected in (
        ('original_shadow', original, True, (0,0)),
        ('corrected_shadow', corrected, True, (10,26)),
        ('corrected_clean', corrected, False, (10,26)),
    ):
        r = execute(module, archive, pins, out / name, shadow)
        results[name] = r
        (out / 'result.json').write_text(json.dumps(results, indent=2)+'\n', encoding='utf-8')
        require((r['receipt_methods'], r['session_methods']) == expected, name + ': unexpected method inventory')
    print(json.dumps({k:{m:v[m] for m in ('receipt_methods','session_methods','extraction_integrity','full_admission')} for k,v in results.items()}, indent=2))
if __name__ == '__main__':
    main()
