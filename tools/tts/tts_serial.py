#!/usr/bin/env python3
"""Host control utility for the TTS-FOUNDRY CDC protocol.

This never flashes firmware. It only opens an already-enumerated CDC serial port.
Protocol v2 reports command admission separately from command completion; the
utility also accepts the original v1 single-line OK/ERR replies for frozen builds.
"""
import argparse, re, sys, time
try:
    import serial
except ImportError:
    print("pyserial is required: python -m pip install -r tools/tts/requirements.txt", file=sys.stderr)
    raise SystemExit(2)

ID_RE=re.compile(r"\bid=(\d+)\b")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--port', required=True, help='e.g. COM13 or /dev/ttyACM0')
    ap.add_argument('--baud', type=int, default=115200, help='CDC ignores line coding; retained for serial APIs')
    ap.add_argument('--timeout', type=float, default=2.0)
    ap.add_argument('--timestamps', action='store_true', help='prefix SEND/CDC lines with host monotonic milliseconds')
    ap.add_argument('command', nargs='*', help='one protocol command; interactive mode if omitted')
    a=ap.parse_args()

    with serial.Serial(a.port,a.baud,timeout=min(a.timeout,0.2),write_timeout=a.timeout) as s:
        def stamp():
            return f'{time.monotonic()*1000.0:.3f}ms ' if a.timestamps else ''

        def issue(line):
            clean=line.rstrip('\r\n')
            if a.timestamps:
                print(f'{stamp()}SEND {clean}')
            s.write((clean+'\n').encode('ascii','strict'))
            s.flush()
            deadline=time.monotonic()+a.timeout
            admitted_id=None
            saw_reply=False
            while time.monotonic()<deadline:
                raw=s.readline()
                if not raw:
                    continue
                reply=raw.decode('ascii','replace').rstrip()
                print(f'{stamp()}{reply}')
                saw_reply=True
                match=ID_RE.search(reply)
                reply_id=int(match.group(1)) if match else None

                if reply.startswith('ACK ') and ' ADMITTED' in reply and reply_id is not None:
                    admitted_id=reply_id
                    continue

                if reply.startswith(('OK ','ERR ')):
                    # v1 frozen firmware has no id and one terminal response.
                    if reply_id is None and admitted_id is None:
                        return reply.startswith('OK ')
                    # v2 queue/line rejection has no preceding ACK and is terminal.
                    if admitted_id is None:
                        return False
                    if reply_id == admitted_id:
                        return reply.startswith('OK ')
            if not saw_reply:
                print('ERR HOST_TIMEOUT no CDC response', file=sys.stderr)
            else:
                print(f'ERR HOST_TIMEOUT admitted_id={admitted_id}', file=sys.stderr)
            return False

        if a.command:
            raise SystemExit(0 if issue(' '.join(a.command)) else 1)
        print('Interactive TTS control. Commands: SAY, PHON, RATE, PITCH, STRESS, VOICE, STATUS, CANCEL, HELP. Ctrl-D to exit.')
        for line in sys.stdin:
            if line.strip():
                issue(line)

if __name__=='__main__':
    main()
