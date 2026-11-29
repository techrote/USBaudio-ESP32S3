#!/usr/bin/env python3
import argparse, hashlib, json, math, os, pathlib, struct, subprocess, time, wave
P=pathlib.Path(__file__).resolve().parents[2]
def run(cmd): subprocess.run(cmd,check=True,cwd=P)
def analyze(path):
    with wave.open(str(path),'rb') as w:
        frames=w.getnframes(); raw=w.readframes(frames); sr=w.getframerate()
    vals=struct.unpack('<%dh'%(len(raw)//2),raw)
    peak=max((abs(x) for x in vals),default=0); rms=math.sqrt(sum(x*x for x in vals)/max(1,len(vals)))/32768.0
    return {'frames':frames,'seconds':frames/sr,'peak':peak/32768.0,'rms':rms,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default=os.environ.get('CC','gcc'));ap.add_argument('--flags',default=os.environ.get('CFLAGS','-O2'));ap.add_argument('--out',default='out/tts');a=ap.parse_args()
    out=P/a.out;out.mkdir(parents=True,exist_ok=True); cc=a.compiler; flags=a.flags.split(); inc=['-Isupport/tts-frontend','-Ispecimens/tts/TTS-01-microvox','-Ispecimens/tts/TTS-02-lpc-speak']
    common=['support/tts-frontend/tts_frontend.c']
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,*inc,*common,'tests/tts/test_frontend.c','-o',str(out/'test_frontend')]);run([str(out/'test_frontend')])
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,'-Isupport/tts-uac-cdc','support/tts-uac-cdc/audio_queue.c','tests/tts/test_audio_queue.c','-o',str(out/'test_audio_queue')]);run([str(out/'test_audio_queue')])
    transport=['support/tts-uac-cdc/transport_core.c','support/tts-uac-cdc/audio_queue.c']
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,'-Isupport/tts-uac-cdc',*transport,'tests/tts/test_transport_core.c','-o',str(out/'test_transport_core')]);run([str(out/'test_transport_core')])
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,'-pthread','-Isupport/tts-uac-cdc','support/tts-uac-cdc/transport_core.c','tests/tts/test_transport_concurrency.c','-o',str(out/'test_transport_concurrency')]);run([str(out/'test_transport_concurrency')])
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,'-Itests/tts/adapter_mocks','-Isupport/tts-uac-cdc',*inc,*common,*transport,'tests/tts/test_adapter.c','-lm','-o',str(out/'test_adapter')]);run([str(out/'test_adapter')])
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,*inc,*common,'specimens/tts/TTS-01-microvox/microvox.c','specimens/tts/TTS-01-microvox/tests/test_microvox.c','-lm','-o',str(out/'test_microvox')]);run([str(out/'test_microvox')])
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,*inc,*common,'specimens/tts/TTS-02-lpc-speak/lpc_speak.c','specimens/tts/TTS-02-lpc-speak/tests/test_lpc.c','-lm','-o',str(out/'test_lpc')]);run([str(out/'test_lpc')])
    cli=out/'render_tts';run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,*inc,*common,'specimens/tts/TTS-01-microvox/microvox.c','specimens/tts/TTS-02-lpc-speak/lpc_speak.c','tools/tts/render_cli.c','-lm','-o',str(cli)])
    plan_cli=out/'plan_tts';run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,*inc,*common,'tools/tts/plan_cli.c','-o',str(plan_cli)])
    corpus=[x.strip() for x in (P/'tools/tts/corpus.txt').read_text().splitlines() if x.strip()]
    comparative=json.loads((P/'tools/tts/comparative_corpus.json').read_text())['items']
    plans={}
    for item in comparative:
        plan_path=out/f"plan-{item['id']}.json"
        cmd=[str(plan_cli),'--out',str(plan_path)]
        cmd += ['--text',item['payload']] if item['mode']=='text' else ['--phonemes',item['payload']]
        run(cmd); plans[item['id']]=json.loads(plan_path.read_text())
    receipt={'compiler':cc,'flags':a.flags,'engines':{},'corpus_count':len(corpus),'comparative_count':len(comparative),'comparative_plans':plans}
    for eng in ['microvox','lpc']:
        rows=[]; t0=time.perf_counter()
        for i,text in enumerate(corpus):
            wav=out/f'{eng}-{i:02d}.wav';run([str(cli),'--engine',eng,'--text',text,'--out',str(wav)]); r=analyze(wav);r['text']=text;rows.append(r)
        comparative_rows=[]
        for item in comparative:
            wav=out/f"{eng}-cmp-{item['id']}.wav"
            cmd=[str(cli),'--engine',eng,'--out',str(wav)]
            cmd += ['--text',item['payload']] if item['mode']=='text' else ['--phonemes',item['payload']]
            controls=item.get('controls',{})
            for key in ('rate','pitch','stress','voice'):
                if key in controls: cmd += ['--'+key,str(controls[key])]
            run(cmd)
            r=analyze(wav);r.update({'id':item['id'],'category':item['category'],'mode':item['mode'],'payload':item['payload'],'controls':controls});comparative_rows.append(r)
        elapsed=time.perf_counter()-t0; audio=sum(r['seconds'] for r in rows)+sum(r['seconds'] for r in comparative_rows)
        receipt['engines'][eng]={'wall_seconds':elapsed,'audio_seconds':audio,'realtime_factor':elapsed/audio if audio else None,'renders':rows,'comparative_renders':comparative_rows}
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':main()
