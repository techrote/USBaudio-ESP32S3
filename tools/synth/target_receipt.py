#!/usr/bin/env python3
"""Package a completed target build; fail closed on missing or mismatched pins."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
import yaml
from descriptor_check import symbols, validate


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--specimen',required=True)
    p.add_argument('--profile',choices=['uac','midi'],required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[2]
    pop=json.loads((root/'tools/synth/population.json').read_text())
    spec=next(s for s in pop['specimens'] if s['directory'].endswith('/'+a.specimen))
    firmware=root/spec['directory']/'firmware'
    build=firmware/'build'/a.profile
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    source=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    lock=yaml.safe_load((firmware/'dependencies.lock').read_text())
    tiny=lock['dependencies']['espressif/tinyusb']
    assert tiny['version']==pop['tinyusb_version']
    assert tiny['component_hash']==pop['tinyusb_component_hash'], 'TinyUSB registry hash changed'
    assert lock['dependencies']['idf']['version']==pop['idf_version']
    config=(build/'sdkconfig').read_text()
    assert 'CONFIG_IDF_TARGET="esp32s3"' in config
    assert ('CONFIG_SYNTH_USB_MIDI=y' in config)==(a.profile=='midi')
    assert 'CONFIG_SPIRAM=y' not in config, 'PSRAM not allowed in baseline'
    assert 'CONFIG_FREERTOS_HZ=1000' in config
    app=spec['id'].lower().replace('-','_')
    elf=build/(app+'.elf')
    raw=symbols(elf,['desc_device','desc_configuration'])
    result=validate(raw['desc_device'],raw['desc_configuration'],a.profile=='midi')
    pid=int(spec['product_id_'+a.profile],16)
    assert int.from_bytes(raw['desc_device'][10:12],'little')==pid
    result.update(source_commit=source,specimen=spec['id'],profile=a.profile,
                  evidence_class='BUILD-REPRODUCED-TARGET-ELF',elf_sha256=hashlib.sha256(elf.read_bytes()).hexdigest())
    (out/'descriptor-evidence.json').write_text(json.dumps(result,indent=2)+'\n')
    files=[(build/(app+ext),app+ext) for ext in ['.bin','.elf','.map']]
    files += [(build/'bootloader/bootloader.bin','bootloader/bootloader.bin'),
              (build/'partition_table/partition-table.bin','partition_table/partition-table.bin'),
              (build/'flasher_args.json','flasher_args.json'),(build/'sdkconfig','sdkconfig'),
              (firmware/'dependencies.lock','dependencies.lock'),
              (firmware/'main/idf_component.yml','idf_component.yml')]
    for old,new in files:
        dest=out/new;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(old,dest)
    # Include source packages' licenses, never assume a runtime bundle confers rights.
    idf=Path(os.environ['IDF_PATH'])
    shutil.copy2(idf/'LICENSE',out/'ESP-IDF-LICENSE')
    component=firmware/'managed_components/espressif__tinyusb'
    license_files=list(component.rglob('LICENSE*'))
    for i,lic in enumerate(license_files):
        if lic.is_file():shutil.copy2(lic,out/f'TinyUSB-LICENSE-{i}')
    for name in ['dcd_dwc2.c','dwc2_esp32.h']:
        matches=list(component.rglob(name))
        if matches:shutil.copy2(matches[0],out/name)
    result_size=subprocess.run(['idf.py','-C',str(firmware),'-B',str(build),'size'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=True)
    (out/'size.txt').write_text(result_size.stdout)
    dis=subprocess.check_output(['xtensa-esp32s3-elf-objdump','-d',str(elf)],text=True)
    (out/'disassembly.txt').write_text(dis)
    receipt={'schema':'usb-synth-target-build-v1','specimen':spec['id'],'source_commit':source,'profile':a.profile,
             'build':'PASS','descriptor_validation':'PASS','physical_usb':'NOT-RUN','physical_cpu_timing':'NOT-RUN',
             'idf_commit':pop['idf_commit'],'dependency_lock':lock,
             'actions_run_id':os.environ.get('GITHUB_RUN_ID'),'actions_job':os.environ.get('GITHUB_JOB'),
             'files':[]}
    for path in sorted(out.rglob('*')):
        if path.is_file(): receipt['files'].append({'path':str(path.relative_to(out)),'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f"{f['sha256']}  {f['path']}\n" for f in receipt['files']))
    print(json.dumps({'specimen':spec['id'],'profile':a.profile,'build':'PASS','descriptor_checks':result['check_count']}))


if __name__=='__main__':main()
