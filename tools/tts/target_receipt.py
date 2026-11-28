#!/usr/bin/env python3
import argparse, hashlib, json, pathlib

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--specimen',required=True);ap.add_argument('--source',required=True);ap.add_argument('--out',required=True);a=ap.parse_args()
    root=pathlib.Path(__file__).resolve().parents[2]
    fw=root/'specimens'/'tts'/a.specimen/'firmware'; build=fw/'build'; out=pathlib.Path(a.out);out.mkdir(parents=True,exist_ok=True)
    bins=[]
    for p in sorted(build.rglob('*.bin')):
        if p.is_file(): bins.append({'path':str(p.relative_to(fw)),'bytes':p.stat().st_size,'sha256':sha(p)})
    sdk=(fw/'sdkconfig').read_text(errors='replace') if (fw/'sdkconfig').exists() else ''
    receipt={'schema':1,'specimen':a.specimen,'source_sha':a.source,'no_psram':('CONFIG_SPIRAM=y' not in sdk),'binary_count':len(bins),'binaries':bins}
    pd=build/'project_description.json'
    if pd.exists():
        j=json.loads(pd.read_text()); receipt['project_name']=j.get('project_name');receipt['idf_ver']=j.get('idf_ver');receipt['target']=j.get('target')
    if not bins: raise SystemExit('no build binaries found')
    (out/f'{a.specimen}-target-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':main()
