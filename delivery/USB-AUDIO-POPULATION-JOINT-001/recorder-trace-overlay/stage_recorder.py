"""Stage exact recorder source blobs into a fresh directory; no build or device access."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

DONOR = '12741dfa614b7adc75fc99dfcdf9fa002698ad8e'
OVERLAY = 'ac3b8070ef4b0897079247c6a6bf904fe7d3731f'
DROOT = 'tools/usb_audio_capture/'
OROOT = 'delivery/USB-AUDIO-POPULATION-JOINT-001/recorder-trace-overlay/'
DONOR_PINS = {
    'Program.cs': '538d557a1f8f3ce1958b7730381f8b75766f62d8',
    'DirectWasapiCapture.cs': '731db531fdf583ac707d1a2638975b980d718984',
    'CaptureQualification.cs': '3d92dffb3470d0a0babce92bf7a62692098f792b',
    'ContinuityOracle.cs': '59834023d55bf4d8ba877e94e092017d40e48fe0',
    'EndpointSelection.cs': '01f5add7443a7396bd88fcfc32bc280f36b2fbee',
    'UsbAudioCapture.csproj': '8bc06dc235da6ea166721e6e6463b9fb7b5ba1ce',
    'packages.lock.json': '7ff00eef6cccbc548c50576f90956a4122d2a038',
}
OVERLAY_PINS = {
    'Program.cs': ('Program.cs.overlay', '7f4eb7cfd7ca3e882a8c0a870234c7e0b930bbe3'),
    'DirectWasapiCapture.cs': ('DirectWasapiCapture.cs.overlay', 'daebc4b1c8f056ace576d5950cd77de1c3347e4e'),
    'PacketTrace.cs': ('PacketTrace.cs', 'd1a1aff2382a0d2890c36561fd70576e3d050bd3'),
}


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def read_pin(repo, commit, path, expected):
    args = ['git', '--no-replace-objects', '-C', str(repo.resolve()), 'cat-file']
    ref = commit + ':' + path
    size = int(subprocess.check_output(args + ['-s', ref], timeout=30))
    if not 0 < size <= 1024 * 1024:
        raise ValueError('source size out of bounds: ' + path)
    data = subprocess.check_output(args + ['blob', ref], timeout=30)
    if len(data) != size or blob(data) != expected:
        raise ValueError('source pin mismatch: ' + path)
    return data


def stage(repo, dest):
    if dest.resolve().is_relative_to(repo.resolve()):
        raise ValueError('destination must be outside the supplied repository')
    inputs, outputs = [], {}
    for commit, root, entries in (
        (DONOR, DROOT, {n: (n, h) for n, h in DONOR_PINS.items()}),
        (OVERLAY, OROOT, OVERLAY_PINS),
    ):
        for name, (source, expected) in entries.items():
            data = read_pin(repo, commit, root + source, expected)
            item = dict(commit=commit, path=root + source, blob=expected,
                        sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
            inputs.append(item)
            outputs[name] = (data, item)
    # All preimages verified before any destination writes. No worktree checkout,
    # line-ending filter, package restore, or modification of the original repo.
    dest.mkdir()
    for name, (data, _) in sorted(outputs.items()):
        with (dest / name).open('xb') as f:
            f.write(data)
    receipt = dict(schema='usb-audio-recorder-stage-v1', outcome='SOURCE-STAGED-ONLY',
                   native_build='NOT-RUN', native_self_check='NOT-RUN', physical='HOLD',
                   inputs=inputs, outputs={name: item for name, (_, item) in sorted(outputs.items())})
    with (dest / 'source-stage.json').open('x', encoding='utf-8', newline='\n') as f:
        json.dump(receipt, f, indent=2)
        f.write('\n')
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('git_repository', type=Path)
    p.add_argument('new_directory', type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(stage(a.git_repository, a.new_directory)))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print('REJECTED/HOLD: ' + str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
