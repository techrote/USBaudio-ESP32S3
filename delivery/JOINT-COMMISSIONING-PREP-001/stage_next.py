#!/usr/bin/env python3
"""Extend exact 003 staging with independently supplied speech commissioning tools."""
import argparse
import shutil
from pathlib import Path
import stage

HERE = Path(__file__).resolve().parent
GUIDE = 'ab4763cf216db1e91d29efc6438a0084233a8fb269bac41ff3f4579b73ea1f34'
INPUTS = {
    'receipt/validate.py': ('39e309224dc4191bdf50df9aa1972dd3461b346e', 'tools/receipt/validate.py'),
    'receipt/README.md': ('63cf7dabec1bba28d46d9f0c20afd2375b8f5aec', 'tools/receipt/README.md'),
    'receipt/test_validate.py': ('8ba278947e5f68309d7caeee548fbf333bd1af9e', 'tools/receipt/test_validate.py'),
    'session/tts_serial.py': ('391fe022e7de1e912719af507ee1ad0be26170d5', 'tools/tts/tts_serial.py'),
    'session/README.md': ('0a857e7bc25c343d2c1809d418a0db381aff2b76', 'tools/tts/SESSION.md'),
    'session/test_session.py': ('517dc97d432edd47205828e2eadec3993ac87cb3', 'tools/tts/test_session.py'),
}


def additions(guide, inputs):
    stage.require(stage.digest(guide) == GUIDE, 'wrong original commissioning guide')
    files = {}
    for name, (blob, destination) in INPUTS.items():
        data = (inputs / name).read_bytes()
        stage.require(stage.git_blob(data) == blob, 'wrong Speech input: ' + name)
        files[destination] = data
    text = guide.decode('utf-8')
    text = text.replace('Python 3 and pyserial 3.5', 'Python 3.13 and pyserial 3.5').replace('py -3 tools/tts/', 'py -3.13 tools/tts/')
    text = text.replace('The old TTS-CAPTURE-RECEIPT-001 validator has a stale NEUROVOX image pin; do not use it to classify conditioned captures until Speech provides a corrected version.', 'Use the bundled schema-2 receipt validator for this exact population; never use the historical schema-1 validator for conditioned NEUROVOX.')
    marker = '## Exact expected identities (not measured enumeration)'
    stage.require(text.count(marker) == 1, 'guide insertion boundary')
    text = text.replace(marker, '''## Offline tooling checks (no hardware)

Use an already-installed Python 3.13 runtime on Windows. Python 3.12 introduced PCM WAVE_FORMAT_EXTENSIBLE support in the standard wave module; older Python is not a supported receipt runtime. From the speech directory:

    py -3.13 -B -m unittest discover -s tools/receipt -p "test_*.py" -v
    py -3.13 -B -m unittest discover -s tools/tts -p test_session.py -v

These are synthetic receipt and scripted-serial tests, not device operation. -B avoids writing bytecode into the extraction. Actual CDC needs the separately installed pinned pyserial 3.5. No automatic dependency installation.

## Receipt workflow (only after separately authorized tests)

The controller fails closed on uncertain completion (exit 2 / HOST_SESSION_LOST). Retain the transcript, stop issuing commands and verify device/session state separately; do not automatically retry. Synchronized command rejection is exit 1; interruption is 130. A valid response is not acoustic proof.

Create an external evidence directory first (example C:/USB-Evidence). From the speech directory in Windows PowerShell, generate a BOM-free UTF-8 template using cmd redirection:

    cmd /c 'py -3.13 -B tools/receipt/validate.py template TTS-03-neurovox > "C:/USB-Evidence/receipt.json"'

Select the actual profile, not a guessed PID. Fill measured board/OS/API/endpoint aliases and the actual observation; leave the expected identity fields unchanged only if separately verified against actual firmware custody. Save as UTF-8 without BOM. Store the five distinct evidence files beside receipt.json, using simple filenames. Record each SHA-256 in lowercase, e.g. `(Get-FileHash -Algorithm SHA256 C:/USB-Evidence/capture.wav).Hash.ToLowerInvariant()`. Preserve the raw packet trace separately. Do not convert or normalize captures merely to satisfy validation. Ordinary PCM16 and PCM-subtype extensible PCM16 stereo at 48 kHz are the supported intake formats; other formats remain outside this receipt contract.

    py -3.13 -B tools/receipt/validate.py validate C:/USB-Evidence/receipt.json

INTAKE-VALID means only that submitted identities, files, hashes and WAV format/metrics satisfy the offline contract. It is not proof of physical custody, continuity, latency, intelligibility or successful streaming. Failed or incomplete evidence belongs separately at #34. See tools/receipt/README.md and tools/tts/SESSION.md.

''' + marker)
    files['PHYSICAL-EVALUATION.md'] = text.encode('utf-8')
    files['tools/receipt/test_capture_formats.py'] = (HERE / 'test_capture_formats.py').read_bytes()
    return files


def main(donor, matched, out):
    stage.stage(donor, matched, HERE / 'tts_serial.py', HERE / 'requirements.txt', out)
    try:
        files = additions((out / 'PHYSICAL-EVALUATION.md').read_bytes(), HERE / 'inputs')
        for name, data in files.items():
            path = out / name
            if name not in ('PHYSICAL-EVALUATION.md', 'tools/tts/tts_serial.py'):
                stage.require(not path.exists(), 'unexpected staging collision: ' + name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    except Exception:
        shutil.rmtree(out)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('donor', 'matched', 'out'):
        parser.add_argument(key, type=Path)
    main(**vars(parser.parse_args()))
