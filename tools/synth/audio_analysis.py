#!/usr/bin/env python3
"""Independent PCM container/level/spectral audit; no subjective listening claim."""
from __future__ import annotations
import argparse
import hashlib
import json
import wave
from pathlib import Path
import numpy as np
from scipy.signal import welch


def require(condition, message):
    if not condition:
        raise ValueError(message)


def analyze(a):
    receipt=json.loads((a.input/'receipt.json').read_text());rows=[]
    require(receipt['status']=='PASS', 'native render receipt did not pass')
    for spec in receipt['specimens']:
        for item in spec['audio']:
            path=a.input/item['path'];data=path.read_bytes()
            require(item['status']=='PASS' and item['invalid']==0 and item['clipped']==0, 'original floating render failed')
            require(hashlib.sha256(data).hexdigest()==item['sha256'], 'audio hash mismatch')
            with wave.open(str(path),'rb') as w:
                require((w.getframerate(),w.getnchannels(),w.getsampwidth())==(48000,2,2), 'PCM format mismatch')
                require(w.getnframes()==item['frames'], 'PCM duration mismatch')
                x=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').reshape(-1,2).astype(np.float64)/32768
            require(len(data)==44+x.shape[0]*4, 'PCM container size mismatch')
            peak=np.max(np.abs(x),axis=0);rms=np.sqrt(np.mean(x*x,axis=0));dc=np.mean(x,axis=0)
            require(np.max(peak)<=0.801 and np.min(rms)>0.0001, 'PCM level or silence gate failed')
            require(np.max(np.abs(dc))<0.02, 'PCM DC gate failed')
            require(np.count_nonzero((x<=-1)|(x>=32767/32768))==0, 'PCM full-scale clipping')
            f,power=welch(x,fs=48000,nperseg=4096,noverlap=2048,axis=0)
            power=power.sum(axis=1);total=float(power.sum())
            centroid=float((f*power).sum()/total)
            rolloff=float(f[np.searchsorted(np.cumsum(power),total*.95)])
            high=float(power[f>=18000].sum()/total)
            corr=float(np.corrcoef(x.T)[0,1])
            rows.append({'specimen':spec['id'],'preset':item['preset'],'name':item['name'],
                         'path':item['path'],'status':'PASS','frames':len(x),'sha256':item['sha256'],
                         'peak_pcm':peak.tolist(),'rms_pcm':rms.tolist(),'dc_pcm':dc.tolist(),
                         'channel_correlation':corr,'centroid_hz':centroid,'rolloff95_hz':rolloff,
                         'energy_above_18khz_fraction':high})
    require(len(rows)>0, 'no WAV renders to audit')
    result={'schema':'usb-synth-independent-audio-v1','status':'PASS','source_commit':receipt['source_commit'],
            'evidence_class':'HOST-REPRODUCED-OFFLINE-PCM','renders':rows,
            'method':'PCM16 decoded independently with Python wave/NumPy; Welch PSD 4096 Hann, 2048 overlap, both channels summed',
            'limits':'Spectral descriptors characterize these demonstrations; they are not aliasing/THD measurements. Subjective listening and physical USB capture NOT-RUN.'}
    (a.input/'audio-analysis.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'status':'PASS','independently_checked_wavs':len(rows),'nonfinite':0,'clipped':0}))


def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);a=p.parse_args()
    result_path=a.input/'audio-analysis.json'
    result_path.write_text(json.dumps({'status':'RUNNING'})+'\n')
    try:
        analyze(a)
    except Exception as error:
        result_path.write_text(json.dumps({'status':'FAIL','error':str(error)},indent=2)+'\n')
        raise


if __name__=='__main__':main()
