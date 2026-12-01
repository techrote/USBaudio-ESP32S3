#!/usr/bin/env python3
"""Offline Windows NAudio writer -> exact Speech fixture. No device interaction."""
import argparse
import collections
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from wav_payload_witness import compare_payload

def need(ok, message):
    if not ok:
        raise ValueError(message)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def blob(path):
    b = path.read_bytes()
    return hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()

PINS = {
    HERE / 'UsbAudioCapture.csproj': '8bc06dc235da6ea166721e6e6463b9fb7b5ba1ce',
    HERE / 'packages.lock.json': '7ff00eef6cccbc548c50576f90956a4122d2a038',
    HERE.parent / 'full-paired-consistency-custody.py': '1f05a48a695bb330caacfb2a201da1bd1447501c',
    HERE.parent / 'wav_payload_witness.py': '061e3c03eafb7ce8e7d18b2be5333ea6f26dda08',
}

def main(dll, out):
    for path, pin in PINS.items():
        need(blob(path) == pin, 'source mismatch: ' + str(path))
    assembly = dll.parent / 'NAudio.Core.dll'
    need(assembly.is_file(), 'NAudio.Core assembly missing')
    out.mkdir(parents=True, exist_ok=False)
    writes = []
    def produce(pcm, label, fmt):
        idx = len(writes)
        raw = out / f'{idx:02d}-{label}.raw'
        wav = out / f'{idx:02d}-{label}.wav'
        raw.write_bytes(pcm)
        p = subprocess.run(['dotnet', str(dll), str(raw), str(wav), fmt],
                           capture_output=True, text=True, timeout=30)
        need(p.returncode == 0, 'NAudio process failed: ' + p.stderr)
        header = wav.read_bytes()[:46]
        need(header[:4] == b'RIFF' and header[8:16] == b'WAVEfmt ', 'unexpected header')
        fmt_bytes = struct.unpack_from('<I', header, 16)[0]
        item = dict(label=label, format=fmt, fmt_bytes=fmt_bytes,
                    raw=raw.name, wav=wav.name, frames=len(pcm)//4,
                    raw_sha256=sha(raw), wav_sha256=sha(wav),
                    wav_bytes=wav.stat().st_size)
        writes.append(item)
        if fmt == 'pcm16':
            need(compare_payload(raw, wav, len(pcm)) == (item['raw_sha256'], item['wav_sha256']),
                 'actual writer payload mismatch')
        else:
            try:
                compare_payload(raw, wav, len(pcm))
            except ValueError as e:
                need(str(e) in ('unsupported fmt chunk', 'unsupported PCM format'),
                     'wrong extensible refusal: ' + str(e))
                item['refusal'] = str(e)
            else:
                raise ValueError('extensible profile unexpectedly admitted')
        return wav

    # Replace only the fixture module's WAV creation boundary, not global wave.open,
    # not any production admission tool or the actual pinned test implementation.
    spec = importlib.util.spec_from_file_location('pinned_full_fixture', HERE.parent / 'full-paired-consistency-custody.py')
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    class ActualWriter:
        def __init__(self, path, mode):
            need(mode == 'wb', 'unexpected mode')
            self.path = Path(path)
            self.pcm = None
            self.params = None
        def __enter__(self):
            return self
        def setparams(self, params):
            need(params == (2, 2, 48000, 0, 'NONE', 'not compressed'), 'unexpected format')
            self.params = params
        def writeframes(self, pcm):
            need(self.params is not None and self.pcm is None and type(pcm) is bytes, 'unexpected write')
            self.pcm = pcm
        def __exit__(self, exc_type, exc, tb):
            if exc_type is None:
                need(self.pcm is not None, 'empty write')
                generated = produce(self.pcm, self.path.parent.name, 'pcm16')
                shutil.copyfile(generated, self.path)
            return False
    fixture.wave = SimpleNamespace(open=ActualWriter)
    result = fixture.main((HERE.parent / 'population-pinned/normalize_trace.py').resolve())
    need(result['result'] == 'PASS' and result['physical'] == 'HOLD' and result['controls'] == 48,
         'full fixture failed')
    need(len(result['results']) == 48 and all(x['result'] == 'PASS' for x in result['results']),
         'control result mismatch')
    need(len({(x['specimen'], x['case'], x.get('position')) for x in result['results']}) == 48,
         'duplicate control')
    need(collections.Counter(x['specimen'] for x in result['results']) == dict.fromkeys(fixture.SPECIMENS, 12),
         'identity coverage mismatch')
    need(collections.Counter(w['label'] for w in writes) == dict.fromkeys(fixture.SPECIMENS, 5),
         'actual writer invocation coverage mismatch')
    # Actual NAudio output across the custody streaming comparison block boundary.
    for size in (4, 1048572, 1048576, 1048580):
        pcm = (bytes(range(256)) * ((size + 255)//256))[:size]
        produce(pcm, f'boundary-{size}', 'pcm16')
    produce(bytes(range(192)), 'explicit-extensible-control', 'pcm16-extensible')
    need(len(writes) == 25, 'writer denominator mismatch')
    return dict(result='PASS', physical='HOLD', native_recorder='NOT-RUN',
                scope='actual NAudio offline WAV serialization, synthetic PCM/STATUS, unchanged production gates',
                naudio_core_sha256=sha(assembly), writer_dll_sha256=sha(dll),
                writer_invocations=len(writes), pcm16_writes=24, extensible_refusals=1,
                writes=writes, full_fixture=result)

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dll', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('result', type=Path)
    a = p.parse_args()
    receipt = main(a.dll.resolve(), a.output.resolve())
    a.result.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
