#!/usr/bin/env python3
"""Package a completed target build; fail closed on missing or mismatched pins."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import time
from pathlib import Path
import yaml
from descriptor_check import symbols, validate, require, require_target_elf
from image_binding import bind_image


def flash_snapshot(build, app, image, config):
    """Bind the pinned single-app flash tuple to the bytes being published."""
    def unique_pairs(pairs):
        result={}
        for key,value in pairs:
            require(key not in result, f'duplicate flash JSON key: {key}')
            result[key]=value
        return result

    names=('bootloader/bootloader.bin','partition_table/partition-table.bin',app+'.bin')
    snapshots={name:(build/name).read_bytes() for name in names}
    snapshots['flasher_args.json']=(build/'flasher_args.json').read_bytes()
    require(snapshots[names[2]]==image, 'application changed before flash binding')
    meta=json.loads(snapshots['flasher_args.json'],object_pairs_hook=unique_pairs)
    require(meta['extra_esptool_args']['chip']=='esp32s3', 'wrong flash chip')
    require('CONFIG_BOOTLOADER_OFFSET_IN_FLASH=0x0' in config.splitlines(), 'unsupported bootloader offset')
    require('CONFIG_PARTITION_TABLE_OFFSET=0x8000' in config.splitlines(), 'unsupported partition table offset')
    require('CONFIG_PARTITION_TABLE_SINGLE_APP=y' in config.splitlines(), 'unsupported partition layout')
    require('CONFIG_ESPTOOLPY_FLASHSIZE="4MB"' in config.splitlines(), 'unsupported flash size')
    require(meta['flash_settings']['flash_size']=='4MB', 'flash size metadata mismatch')
    for key,cfg in (('flash_mode','FLASHMODE'),('flash_freq','FLASHFREQ')):
        require(f'CONFIG_ESPTOOLPY_{cfg}="{meta["flash_settings"][key]}"' in config.splitlines(), f'{key} metadata mismatch')
    expected_args=[]
    for key in ('flash_mode','flash_size','flash_freq'):
        expected_args.extend(['--'+key,meta['flash_settings'][key]])
    require(meta['write_flash_args']==expected_args, 'contradictory flash settings')
    table=snapshots[names[1]]
    require(len(table)==0xc00, 'invalid partition table size')
    factory=[]
    end=None
    for pos in range(0,len(table),32):
        entry=table[pos:pos+32]
        if entry[:16]==b'\xeb\xeb'+b'\xff'*14:
            require(hashlib.md5(table[:pos]).digest()==entry[16:], 'partition table MD5 mismatch')
            end=pos+32
            break
        magic,kind,subtype,offset,size,label,flags=struct.unpack('<HBBII16sI',entry)
        require(magic==0x50aa, 'invalid partition table entry')
        require(size>0 and offset+size<=0x400000, 'partition outside flash')
        if kind==0 and subtype==0:factory.append((offset,size))
    require(end is not None and table[end:]==b'\xff'*(len(table)-end), 'invalid partition table terminator')
    require(len(factory)==1, 'expected exactly one factory app partition')
    offset,size=factory[0]
    require(offset==0x10000 and len(image)<=size, 'application does not fit pinned factory partition')
    expected=dict(zip((0,0x8000,offset),names))
    actual={}
    for raw,name in meta['flash_files'].items():
        address=int(raw,16)
        require(address not in actual, 'duplicate numeric flash offset')
        actual[address]=name
    require(actual==expected, 'flash files do not match pinned layout')
    for key,address,name in zip(('bootloader','partition-table','app'),expected,names):
        part=meta[key]
        require(int(part['offset'],16)==address and part['file']==name and part['encrypted']=='false',
                f'contradictory flash metadata: {key}')
    for (address,name),limit in zip(sorted(expected.items()),(0x8000,0x10000,offset+size)):
        require(0<len(snapshots[name])<=limit-address, f'empty or overlapping flash member: {name}')
    return snapshots


def qualify(a, out):
    root=Path(__file__).resolve().parents[2]
    pop=json.loads((root/'tools/synth/population.json').read_text())
    spec=next(s for s in pop['specimens'] if s['directory'].endswith('/'+a.specimen))
    firmware=root/spec['directory']/'firmware'
    build=firmware/'build'/a.profile
    source=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    source_tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=root,text=True).strip()
    tracked_dirty=bool(subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=root,text=True).strip())
    idf=Path(os.environ['IDF_PATH'])
    actual_idf_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=idf,text=True).strip()
    require(actual_idf_commit==pop['idf_commit'], 'actual ESP-IDF checkout differs from pinned commit')
    lock_bytes=(firmware/'dependencies.lock').read_bytes()
    lock=yaml.safe_load(lock_bytes.decode('utf-8'))
    tiny=lock['dependencies']['espressif/tinyusb']
    require(tiny['version']==pop['tinyusb_version'], 'TinyUSB version mismatch')
    require(tiny['component_hash']==pop['tinyusb_component_hash'], 'TinyUSB registry hash changed')
    require(lock['dependencies']['idf']['version']==pop['idf_version'], 'ESP-IDF version mismatch')
    config_bytes=(build/'sdkconfig').read_bytes()
    config=config_bytes.decode('utf-8')
    require('CONFIG_IDF_TARGET="esp32s3"' in config, 'ESP32-S3 target required')
    require(('CONFIG_SYNTH_USB_MIDI=y' in config)==(a.profile=='midi'), 'MIDI profile mismatch')
    require('CONFIG_SPIRAM=y' not in config, 'PSRAM not allowed in baseline')
    require('CONFIG_FREERTOS_HZ=1000' in config, '1 kHz FreeRTOS tick required')
    app=spec['id'].lower().replace('-','_')
    elf=build/(app+'.elf')
    elf_bytes=elf.read_bytes()
    require_target_elf(elf)
    raw=symbols(elf,['desc_device','desc_configuration'])
    result=validate(raw['desc_device'],raw['desc_configuration'],a.profile=='midi')
    pid=int(spec['product_id_'+a.profile],16)
    require(int.from_bytes(raw['desc_device'][10:12],'little')==pid, 'specimen product ID mismatch')
    image=(build/(app+'.bin')).read_bytes()
    for name in ('desc_device', 'desc_configuration'):
        require(image.count(raw[name])==1, f'application image must contain exactly one ELF {name}')
    result.update(bind_image(elf_bytes,image))
    require(elf.read_bytes()==elf_bytes, 'ELF changed during descriptor validation')
    result.update(source_commit=source,specimen=spec['id'],profile=a.profile,
                  evidence_class='BUILD-REPRODUCED-TARGET-ELF',elf_sha256=hashlib.sha256(elf_bytes).hexdigest(),
                  app_sha256=hashlib.sha256(image).hexdigest(),app_descriptor_binding='PASS')
    (out/'descriptor-evidence.json').write_text(json.dumps(result,indent=2)+'\n')
    subprocess.run(['python3',str(root/'tests/synth/test_descriptors.py'),f'--{a.profile}-elf',str(elf),
                    '--out',str(out/'descriptor-negative-tests.json')],check=True,cwd=root)
    require(elf.read_bytes()==elf_bytes, 'ELF changed during descriptor negative tests')
    flash=flash_snapshot(build,app,image,config)
    # Package the exact metadata validated above, not a later mutable read.
    bound={**flash, 'sdkconfig':config_bytes,
           'dependencies.lock':lock_bytes}
    files=[(build/(app+ext),app+ext) for ext in ['.bin','.elf','.map']]
    files += [(build/'bootloader/bootloader.bin','bootloader/bootloader.bin'),
              (build/'partition_table/partition-table.bin','partition_table/partition-table.bin'),
              (build/'flasher_args.json','flasher_args.json'),(build/'sdkconfig','sdkconfig'),
              (firmware/'dependencies.lock','dependencies.lock'),
              (firmware/'main/idf_component.yml','idf_component.yml')]
    for old,new in files:
        dest=out/new;dest.parent.mkdir(parents=True,exist_ok=True)
        if new in bound:dest.write_bytes(bound[new])
        else:shutil.copy2(old,dest)
    require((out/(app+'.bin')).read_bytes()==image, 'application image changed during receipt assembly')
    require((out/(app+'.elf')).read_bytes()==elf_bytes, 'ELF changed during receipt assembly')
    # Include source packages' licenses, never assume a runtime bundle confers rights.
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
    require(elf.read_bytes()==elf_bytes, 'ELF changed during disassembly')
    (out/'disassembly.txt').write_text(dis)
    for name,data in {**bound, app+'.elf':elf_bytes}.items():
        require((out/name).read_bytes()==data, f'bound member changed during receipt assembly: {name}')
    receipt={'schema':'usb-synth-target-build-v1','status':'PASS','specimen':spec['id'],'source_commit':source,'source_tree':source_tree,
             'tracked_dirty':tracked_dirty,'profile':a.profile,
             'build':'PASS','descriptor_validation':'PASS','physical_usb':'NOT-RUN','physical_cpu_timing':'NOT-RUN',
             'idf_commit':actual_idf_commit,'dependency_lock':lock,
             'actions_run_id':os.environ.get('GITHUB_RUN_ID'),'actions_job':os.environ.get('GITHUB_JOB'),
             'files':[]}
    for path in sorted(out.rglob('*')):
        if path.is_file() and path.name not in ['receipt.json','SHA256SUMS']:
            receipt['files'].append({'path':str(path.relative_to(out)),'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f"{f['sha256']}  {f['path']}\n" for f in receipt['files']))
    print(json.dumps({'specimen':spec['id'],'profile':a.profile,'build':'PASS','descriptor_checks':result['check_count']}))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--specimen',required=True)
    p.add_argument('--profile',choices=['uac','midi'],required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    receipt_path=out/'receipt.json'
    receipt_path.write_text(json.dumps({'status':'RUNNING','started_unix':time.time()})+'\n')
    try:
        qualify(a,out)
    except Exception as error:
        failed=json.loads(receipt_path.read_text())
        failed.update(status='FAIL',build='FAIL',finished_unix=time.time(),error=str(error))
        receipt_path.write_text(json.dumps(failed,indent=2)+'\n')
        raise


if __name__=='__main__':main()
