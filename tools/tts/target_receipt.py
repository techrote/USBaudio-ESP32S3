#!/usr/bin/env python3
import argparse, hashlib, json, pathlib, shutil

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--specimen',required=True)
    ap.add_argument('--source',required=True)
    ap.add_argument('--out',required=True)
    a=ap.parse_args()
    root=pathlib.Path(__file__).resolve().parents[2]
    fw=root/'specimens'/'tts'/a.specimen/'firmware'
    build=fw/'build'
    out=pathlib.Path(a.out)
    out.mkdir(parents=True,exist_ok=True)

    flasher=build/'flasher_args.json'
    if not flasher.exists():
        raise SystemExit('missing ESP-IDF build/flasher_args.json')
    fj=json.loads(flasher.read_text())
    flash_files=fj.get('flash_files')
    if not isinstance(flash_files,dict) or not flash_files:
        raise SystemExit('flasher_args.json has no flash_files mapping')

    flash=[]
    flash_out=out/'flash'
    flash_out.mkdir(parents=True,exist_ok=True)
    for offset,relative in sorted(flash_files.items(), key=lambda kv:int(kv[0],0)):
        p=build/pathlib.PurePosixPath(relative)
        if not p.is_file():
            raise SystemExit(f'missing flash file {relative!r} at offset {offset}')
        clean_offset=f'{int(offset,0):08x}'
        dst=flash_out/f'{clean_offset}-{p.name}'
        shutil.copy2(p,dst)
        flash.append({
            'offset':offset,
            'path':str(p.relative_to(fw)),
            'artifact_path':str(dst.relative_to(out)),
            'bytes':p.stat().st_size,
            'sha256':sha(p),
        })

    sdk=(fw/'sdkconfig').read_text(errors='replace') if (fw/'sdkconfig').exists() else ''
    receipt={
        'schema':2,
        'specimen':a.specimen,
        'source_sha':a.source,
        'no_psram':('CONFIG_SPIRAM=y' not in sdk),
        'flash_tuple':flash,
        'write_flash_args':fj.get('write_flash_args',[]),
        'flash_settings':fj.get('flash_settings',{}),
        'extra_esptool_args':fj.get('extra_esptool_args',{}),
    }
    pd=build/'project_description.json'
    if pd.exists():
        j=json.loads(pd.read_text())
        receipt['project_name']=j.get('project_name')
        receipt['idf_ver']=j.get('idf_ver')
        receipt['target']=j.get('target')
    (out/f'{a.specimen}-target-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')

if __name__=='__main__':
    main()
