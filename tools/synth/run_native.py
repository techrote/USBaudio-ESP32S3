#!/usr/bin/env python3
"""Compile each independent engine, execute real tests and render its presets."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
import shlex
import subprocess
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def execute(command, log: Path | None=None):
    result=subprocess.run([str(c) for c in command],cwd=ROOT,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if log:
        log.parent.mkdir(parents=True,exist_ok=True);log.write_text(result.stdout)
    if result.returncode:
        print(result.stdout)
        raise RuntimeError(f'command failed ({result.returncode}): {shlex.join(str(c) for c in command)}')
    return result.stdout


def qualify(a, out):
    flags=[a.compiler,'-std=c11','-Wall','-Wextra','-Wpedantic','-Werror','-ffp-contract=off',*shlex.split(a.flags)]
    manifest=json.loads((ROOT/'tools/synth/population.json').read_text())
    receipt={'schema':'usb-synth-native-v1','source_commit':execute(['git','rev-parse','HEAD']).strip(),
        'tracked_dirty':bool(execute(['git','status','--porcelain','--untracked-files=no']).strip()),
        'evidence_class':'HOST-REPRODUCED','platform':platform.platform(),'machine':platform.machine(),
        'compiler':execute([a.compiler,'--version']),'command_flags':flags,'started_unix':time.time(),
        'physical_usb':'NOT-RUN','s3_timing':'NOT-RUN','specimens':[]}
    for spec in manifest['specimens']:
        directory=ROOT/spec['directory'];dest=out/spec['id'];dest.mkdir(parents=True,exist_ok=True)
        exe=dest/'test_synth';runner=dest/'render'
        sources=[directory/'synth.c',directory/'tests/test_synth.c']
        execute(flags+['-DSYNTH_TEST',*sources,'-lm','-o',exe],dest/'test-compile.txt')
        log=execute([exe],dest/'tests.txt')
        execute(flags+['-I'+str(directory),directory/'synth.c',ROOT/'tools/synth/native_runner.c','-lm','-o',runner],dest/'runner-compile.txt')
        info=json.loads(execute([runner,'info']))
        row={**spec,**info,'native_tests':'PASS','test_output':log,'audio':[],'source_files':[]}
        state_test=directory/'tests/test_state.c'
        if state_test.exists():
            execute(flags+[state_test,'-lm','-o',dest/'test_state'],dest/'state-compile.txt')
            row['hidden_state_tests']=json.loads(execute([dest/'test_state'],dest/'state-tests.json'))
        for path in sorted(directory.rglob('*')):
            if path.is_file() and path.suffix in ['.c','.h','.py']:
                row['source_files'].append({'path':str(path.relative_to(ROOT)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
        if a.audio:
            for preset,name in enumerate(info['presets']):
                wav=dest/f'{spec["id"]}-preset-{preset}.wav'
                stats=json.loads(execute([runner,'demo',wav,preset,a.seconds,20261128,128]))
                stats.update(path=str(wav.relative_to(out)),sha256=hashlib.sha256(wav.read_bytes()).hexdigest(),bytes=wav.stat().st_size)
                row['audio'].append(stats)
            # One complete demo repeats with a different partitioning, exact PCM.
            control=dest/'partition-control.wav'
            execute([runner,'demo',control,0,a.seconds,20261128,47])
            if hashlib.sha256(control.read_bytes()).hexdigest()!=row['audio'][0]['sha256']:
                raise ValueError('demo block partition dependence')
            control.unlink();row['pcm_partition_identity']='PASS: 47 vs 128 frames'
        if a.benchmark:
            calibration=json.loads(execute([runner,'calibration'],dest/'clock-calibration.json'))
            execute([runner,'benchmark'],dest/'benchmark.csv')
            row['benchmark']='native render-loop only; block timing includes clock observer cost; no S3 extrapolation'
            row['clock_observer_calibration']=calibration
        receipt['specimens'].append(row)
        print(json.dumps({'specimen':spec['id'],'native_tests':'PASS','state_bytes':info['state_bytes'],'audio_presets':len(row['audio'])}),flush=True)
    execute(flags+['-pthread','-I'+str(ROOT/'support/synth-uac2'),ROOT/'tests/synth/test_transport.c',ROOT/'support/synth-uac2/audio_queue.c',ROOT/'support/synth-uac2/control.c','-o',out/'test_transport'],out/'transport-compile.txt')
    receipt['transport']=json.loads(execute([out/'test_transport'],out/'transport-tests.json'))
    execute(flags+[ROOT/'support/synth-uac2/tests/test_transition.c','-lm','-o',out/'test_transition'],out/'transition-compile.txt')
    receipt['pcm_transition']=json.loads(execute([out/'test_transition'],out/'transition-tests.json'))
    execute(flags+['-pthread','-I'+str(ROOT/'tests/synth/adapter-stubs'),ROOT/'support/synth-uac2/tests/test_main.c',
        ROOT/'support/synth-uac2/audio_queue.c',ROOT/'support/synth-uac2/control.c','-lm','-o',out/'test_main'],out/'adapter-compile.txt')
    receipt['production_adapter_fixture']=json.loads(execute([out/'test_main'],out/'adapter-tests.json'))
    receipt['shared_source_files']=[{'path':str(path.relative_to(ROOT)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        for directory in ['tools/synth','support/synth-uac2','tests/synth']
        for path in sorted((ROOT/directory).rglob('*')) if path.is_file() and path.suffix in ['.c','.h','.py','.json']]
    execute(['python3',ROOT/'specimens/synth/SYN-01B-wavetable/generate_tables.py','--check'],out/'wavetable-regeneration.txt')
    receipt['status']='PASS';receipt['finished_unix']=time.time()
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({'status':'PASS','specimens':len(receipt['specimens']),'out':str(out)}))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--compiler',default='gcc');p.add_argument('--flags',default='-O2')
    p.add_argument('--out',type=Path,required=True);p.add_argument('--audio',action='store_true')
    p.add_argument('--benchmark',action='store_true');p.add_argument('--seconds',type=int,default=24)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    receipt_path=out/'receipt.json'
    # A failed rerun must not leave an earlier PASS masquerading as this run.
    receipt_path.write_text(json.dumps({'status':'RUNNING','started_unix':time.time()})+'\n')
    try:
        qualify(a,out)
    except Exception as error:
        failed=json.loads(receipt_path.read_text())
        failed.update(status='FAIL',finished_unix=time.time(),error=str(error))
        receipt_path.write_text(json.dumps(failed,indent=2)+'\n')
        raise


if __name__=='__main__':main()
