#!/usr/bin/env python3
"""Original deterministic synthetic sources. Native/offline, never USB captures."""
import argparse
import hashlib
import json
import math
import pathlib
import struct
import wave

RATE = 48000


def pcm(v):
    v = max(-1.0, min(32767/32768, v))
    return int(v*32768 + (0.5 if v >= 0 else -0.5))


def write(path, frames):
    data = bytearray()
    for left, right in frames:
        data.extend(struct.pack("<hh", pcm(left), pcm(right)))
    with wave.open(str(path), "wb") as w:
        w.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        w.writeframes(data)
    return {"filename": path.name, "frames": len(data)//4, "sample_rate": RATE,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def music():
    state = 0x53434658
    notes = [110, 146.8323839587038, 164.81377845643496, 97.99885899543733]
    for n in range(16*RATE):
        if n >= 8*RATE:
            yield 0.0, 0.0
            continue
        t = n/RATE
        state ^= (state << 13) & 0xffffffff
        state ^= state >> 17
        state ^= (state << 5) & 0xffffffff
        noise = ((state >> 8)/8388608 - 1)
        beat = t % 0.25
        attack = min(1.0, beat/0.002)
        pluck = attack*math.exp(-12*beat)
        f = notes[int(t)%4]
        left = right = 0.0
        for h in range(1,9):
            amp = 0.095*pluck/h**1.35
            left += amp*math.sin(2*math.pi*f*h*t)
            right += amp*math.sin(2*math.pi*f*1.5*h*t + 0.17*h)
        hit = math.exp(-70*beat)*attack*0.1*noise
        bass = 0.09*math.sin(2*math.pi*f*0.5*t)*math.exp(-3*(t%1))
        bell = 0.06*math.sin(2*math.pi*1733*t)*math.exp(-5*(t%2))
        yield left+bass+hit+bell, right+0.8*bass-hit+0.5*bell


def sweep():
    seconds = 4
    rate = math.log(18000/30)/seconds
    for n in range(seconds*RATE):
        t = n/RATE
        edge = min(1.0, t/0.02, (seconds-t)/0.02)
        phase = 2*math.pi*30*(math.exp(rate*t)-1)/rate
        reverse = 2*math.pi*18000*(1-math.exp(-rate*t))/rate
        yield 0.2*edge*math.sin(phase), 0.2*edge*math.sin(reverse)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=pathlib.Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    rows.append(write(args.out/"dry-demo.wav", music()))
    rows.append(write(args.out/"impulse-left.wav", ((0.5 if n==0 else 0, 0) for n in range(8*RATE))))
    rows.append(write(args.out/"impulse-right.wav", ((0, 0.5 if n==0 else 0) for n in range(8*RATE))))
    rows.append(write(args.out/"sweep-stereo.wav", sweep()))
    rows.append(write(args.out/"silence.wav", ((0,0) for _ in range(RATE))))
    rows.append(write(args.out/"sine-stereo.wav",
                      ((.25*math.sin(2*math.pi*997*n/RATE),.25*math.sin(2*math.pi*1451*n/RATE))
                       for n in range(RATE))))
    (args.out/"stimuli.json").write_text(json.dumps({
        "evidence_class":"HOST-GENERATED-STIMULI", "license":"CC0-1.0",
        "source":"Original mathematical synthesis by tools/fx_population/stimuli.py; no recorded material",
        "demo":"8 seconds stereo synthetic plucks/bass/noise/bells followed by 8 seconds exact silence",
        "physical_usb_capture":False, "files":rows}, indent=2)+"\n")
    print(json.dumps({"stimuli":len(rows),"sample_rate":RATE,"scope":"native/offline"}))


if __name__ == "__main__":
    main()
