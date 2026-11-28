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
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,*inc,*common,'specimens/tts/TTS-01-microvox/microvox.c','specimens/tts/TTS-01-microvox/tests/test_microvox.c','-lm','-o',str(out/'test_microvox')]);run([str(out/'test_microvox')])
    run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,*inc,*common,'specimens/tts/TTS-02-lpc-speak/lpc_speak.c','specimens/tts/TTS-02-lpc-speak/tests/test_lpc.c','-lm','-o',str(out/'test_lpc')]);run([str(out/'test_lpc')])
    cli=out/'render_tts';run([cc,'-std=c11','-D_POSIX_C_SOURCE=200809L',*flags,*inc,*common,'specimens/tts/TTS-01-microvox/microvox.c','specimens/tts/TTS-02-lpc-speak/lpc_speak.c','tools/tts/render_cli.c','-lm','-o',str(cli)])
    corpus=[x.strip() for x in (P/'tools/tts/corpus.txt').read_text().splitlines() if x.strip()]; receipt={'compiler':cc,'flags':a.flags,'engines':{},'corpus_count':len(corpus)}
    for eng in ['microvox','lpc']:
        rows=[]; t0=time.perf_counter()
        for i,text in enumerate(corpus):
            wav=out/f'{eng}-{i:02d}.wav';run([str(cli),'--engine',eng,'--text',text,'--out',str(wav)]); r=analyze(wav);r['text']=text;rows.append(r)
        elapsed=time.perf_counter()-t0; audio=sum(r['seconds'] for r in rows); receipt['engines'][eng]={'wall_seconds':elapsed,'audio_seconds':audio,'realtime_factor':elapsed/audio if audio else None,'renders':rows}
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':main()
