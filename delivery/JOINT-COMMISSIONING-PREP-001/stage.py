#!/usr/bin/env python3
"""Stage owner-facing speech commissioning files for a future joint evaluator.
Never edits the input archive, opens a port, flashes, or grants physical approval.
"""
import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

DONOR = '83ba31a110740296c90d54cf88a43cb3ef76398afaf88a2ce45d0ed27558d795'
MATCHED = '1d0130e2273d3c40fee34e8c309f2a87d7b8147d42bde585e99c58bb6a6bf796'
SERIAL_BLOB = '42798c92acd62fe8515ac27f57505199cbcfd4a3'
REQUIREMENTS_BLOB = 'd0dfd58b57b68cf15ccf5fd94bc77ed735f03272'


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def stage(donor, matched, serial, requirements, out):
    require(not out.exists(), 'staging destination exists')
    require(digest(donor.read_bytes()) == DONOR, 'wrong Speech donor')
    page, controller, deps = (p.read_bytes() for p in (matched, serial, requirements))
    require(digest(page) == MATCHED, 'wrong matched page')
    require(git_blob(controller) == SERIAL_BLOB, 'wrong CDC controller')
    require(git_blob(deps) == REQUIREMENTS_BLOB, 'wrong dependency pin')
    with zipfile.ZipFile(donor) as z:
        profiles = json.loads(z.read('receipt.json'))['profiles']
        require([p['pid'] for p in profiles] == ['80C1','80C2','80C3','80C4'], 'unexpected profile order')
        rows = []
        for p in profiles:
            require(p['vid'] == '303A', 'unexpected vendor')
            prefix = 'firmware/' + p['specimen'] + '/flash/'
            for name, key in [('00010000-tts_specimen.bin','app_sha256'), ('00000000-bootloader.bin','bootloader_sha256'), ('00008000-partition-table.bin','partition_sha256')]:
                require(digest(z.read(prefix + name)) == p[key], 'profile image mismatch')
            rows.append(f"## {p['specimen']} — {p['vid']}:{p['pid']}\n\nSource: `{p['source']}`  \nIdentity overlay: `{p['overlay_commit']}`  \nTarget artifact: `{p['artifact']}`  \nApplication SHA-256: `{p['app_sha256']}`  \nBootloader SHA-256: `{p['bootloader_sha256']}`  \nPartition SHA-256: `{p['partition_sha256']}`\n")
    guide = '''# Speech commissioning — Draft/HOLD

This guide applies only to the exact conditioned Speech donor used in joint evaluator 003. The next distribution must regenerate/review it if a profile changes. Offline audition: open `matched.html` or `index.html`, start at low system volume. These are native renders, not device recordings.

## Before any physical test

No device operation or firmware installation is authorized by this package. Obtain separate approval for the exact board, USB port, firmware and test under issue #34. Identify the board and current firmware custody; do not use historic B-series PIDs or assume a COM number. If firmware identity cannot be verified, stop and report the blocker. No automatic flash, driver install, device reset or port selection. The former NEUROVOX 80C3 image is a mutually exclusive alternative, not the conditioned profile below.

## Persistent control session (only after separate authorization)

From the speech directory, with Python 3 and pyserial 3.5 already installed, use:

    py -3 tools/tts/tts_serial.py --port COMx --timestamps

Replace COMx only with the authorized CDC port. Keep the same session open; a new connection may cancel the previous utterance. Record the timestamped transcript and matching admission/completion IDs. Begin with STATUS; then SAY Hello world., PHON AA1 IY2 OW1, CANCEL, and another SAY. On Windows use Ctrl-Z then Enter to close the session. Test reconnect separately. Do not use custom PGSAY/PGPHON on this POLYGLOT baseline. No unattended commands. Keep monitoring muted during continuity diagnostics.

Use the existing joint Windows recorder guide (../windows/START-HERE.md) for exact endpoint selection and unprocessed stereo PCM16 48 kHz capture. Store evidence outside the extracted evaluator. Save raw WAV, endpoint/continuity log, packet trace, enumeration record, timestamped CDC transcript and actual firmware custody. A terminal CANCEL result is not proof of acoustic silence; measure capture separately. Do not substitute the offline recorder self-check for streaming. The old TTS-CAPTURE-RECEIPT-001 validator has a stale NEUROVOX image pin; do not use it to classify conditioned captures until Speech provides a corrected version. Submit incomplete or failed observations honestly to #34. Physical, real-time capacity, latency, deployment and release remain HOLD.

## Exact expected identities (not measured enumeration)

'''
    out.mkdir(parents=True)
    try:
        (out/'tools/tts').mkdir(parents=True)
        (out/'tools/tts/tts_serial.py').write_bytes(controller)
        (out/'tools/tts/requirements.txt').write_bytes(deps)
        (out/'matched.html').write_bytes(page)
        (out/'PHYSICAL-EVALUATION.md').write_bytes((guide+'\n'.join(rows)).encode())
    except Exception:
        shutil.rmtree(out)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('donor','matched','serial','requirements','out'):
        parser.add_argument(key, type=Path)
    stage(**vars(parser.parse_args()))
