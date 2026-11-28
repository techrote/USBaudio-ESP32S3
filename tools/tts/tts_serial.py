#!/usr/bin/env python3
"""Minimal installable host control utility for TTS-FOUNDRY-001.

This never flashes firmware. It only opens an already-enumerated CDC serial port.
"""
import argparse, sys, time
try:
    import serial
except ImportError:
    print("pyserial is required: python -m pip install -r tools/tts/requirements.txt", file=sys.stderr)
    raise SystemExit(2)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--port', required=True, help='e.g. COM13 or /dev/ttyACM0')
    ap.add_argument('--baud', type=int, default=115200, help='CDC ignores line coding; retained for serial APIs')
    ap.add_argument('--timeout', type=float, default=1.0)
    ap.add_argument('command', nargs='*', help='one protocol command; interactive mode if omitted')
    a=ap.parse_args()
    with serial.Serial(a.port,a.baud,timeout=a.timeout,write_timeout=a.timeout) as s:
        def issue(line):
            s.write((line.rstrip('\r\n')+'\n').encode('ascii','strict')); s.flush()
            deadline=time.monotonic()+a.timeout
            while time.monotonic()<deadline:
                r=s.readline()
                if r:
                    print(r.decode('ascii','replace').rstrip())
                    break
        if a.command:
            issue(' '.join(a.command)); return
        print('Interactive TTS control. Commands: SAY, PHON, RATE, PITCH, STRESS, VOICE, STATUS, CANCEL, HELP. Ctrl-D to exit.')
        for line in sys.stdin:
            if line.strip(): issue(line)
if __name__=='__main__': main()
