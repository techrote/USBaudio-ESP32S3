#!/usr/bin/env python3
"""Persistent TTS CDC control; an ambiguous exchange terminates the session."""
import argparse
import math
import re
import sys
import time

ACK = re.compile(r'ACK id=(\d+) ADMITTED')
TERMINAL = re.compile(r'(OK|ERR) id=(\d+) (.+)')
LEGACY = re.compile(r'(OK|ERR) (?!id=).+')


class SessionLost(RuntimeError):
    pass


class Controller:
    def __init__(self, port, timeout=2.0, emit=print, clock=time.monotonic):
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('timeout must be finite and positive')
        self.port, self.timeout, self.emit, self.clock = port, timeout, emit, clock
        self.mode, self.last_id, self.lost = None, None, False

    def issue(self, line):
        if self.lost:
            raise SessionLost('session already lost; no command sent')
        clean = line.rstrip('\r\n')
        try:
            data = clean.encode('ascii', 'strict')
        except UnicodeError:
            self.emit('ERR HOST_INPUT non-ASCII command; not sent')
            return False
        if not data.strip() or len(data) > 383 or b'\r' in data or b'\n' in data or b'\x00' in data:
            self.emit('ERR HOST_INPUT invalid command line; not sent')
            return False
        try:
            return self._exchange(clean, data + b'\n')
        except Exception:
            self.lost = True
            raise

    def _exchange(self, clean, data):
        self.emit('SEND ' + clean)
        deadline = self.clock() + self.timeout
        original_timeout = self.port.timeout
        has_write_timeout = hasattr(self.port, 'write_timeout')
        original_write_timeout = self.port.write_timeout if has_write_timeout else None
        changed_write_timeout = False
        try:
            remaining = deadline - self.clock()
            if remaining <= 0:
                raise SessionLost('command deadline expired before write')
            if has_write_timeout and (original_write_timeout is None or original_write_timeout > remaining):
                changed_write_timeout = True
                self.port.write_timeout = remaining
            if self.clock() >= deadline:
                raise SessionLost('command deadline expired before write')
            if self.port.write(data) != len(data):
                raise SessionLost('partial command write')
            if self.clock() >= deadline:
                raise SessionLost('command write consumed the completion deadline')
            return self._read_completion(deadline, original_timeout)
        finally:
            try:
                if changed_write_timeout:
                    self.port.write_timeout = original_write_timeout
            finally:
                self.port.timeout = original_timeout

    def _read_completion(self, deadline, original_timeout):
        admitted = None
        pending = bytearray()
        while self.clock() < deadline:
            remaining = deadline - self.clock()
            if remaining <= 0:
                break
            budget = min(0.2, remaining)
            if original_timeout is not None and original_timeout > 0:
                budget = min(budget, original_timeout)
            if self.port.timeout != budget:
                self.port.timeout = budget
            raw = self.port.read(1)
            if self.clock() >= deadline:
                break
            if not raw:
                continue
            pending.extend(raw)
            if len(pending) > 4096:
                raise SessionLost('response line exceeds host bound')
            if not pending.endswith(b'\n'):
                continue
            reply = pending.decode('ascii', 'strict').rstrip('\r\n')
            pending.clear()
            self.emit(reply)
            ack = ACK.fullmatch(reply)
            terminal = TERMINAL.fullmatch(reply)
            if ack:
                ident = int(ack[1])
                if self.mode == 1 or admitted is not None or not self._new_id(ident):
                    raise SessionLost('unexpected or stale admission')
                admitted, self.mode = ident, 2
            elif terminal:
                kind, ident, detail = terminal[1], int(terminal[2]), terminal[3]
                if self.mode == 1:
                    raise SessionLost('protocol changed within session')
                if admitted is None:
                    if kind != 'ERR' or detail not in ('BUSY', 'LINE_TOO_LONG') or not self._new_id(ident):
                        raise SessionLost('terminal response without matching admission')
                elif ident != admitted:
                    raise SessionLost('terminal response for different command')
                self.mode, self.last_id = 2, ident
                return kind == 'OK'
            elif LEGACY.fullmatch(reply) and self.mode in (None, 1):
                self.mode = 1
                return reply.startswith('OK ')
            else:
                raise SessionLost('unrecognized or mixed-protocol response')
        raise SessionLost(f'completion timeout (admitted_id={admitted}, partial_bytes={len(pending)})')

    def _new_id(self, ident):
        # Protocol v2 allocates nonzero uint32 IDs and skips zero at wrap.
        if not 1 <= ident <= 0xffffffff:
            return False
        if self.last_id is None:
            return True
        distance = (ident - self.last_id) % 0xffffffff
        return 0 < distance <= 0x7fffffff


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--port', required=True)
    ap.add_argument('--baud', type=int, default=115200)
    ap.add_argument('--timeout', type=float, default=2.0)
    ap.add_argument('--timestamps', action='store_true')
    ap.add_argument('command', nargs='*')
    a = ap.parse_args()
    if not math.isfinite(a.timeout) or a.timeout <= 0:
        ap.error('--timeout must be finite and positive')
    try:
        import serial
    except ImportError:
        print('pyserial==3.5 is required', file=sys.stderr)
        return 2

    def emit(line):
        prefix = f'{time.monotonic()*1000:.3f}ms ' if a.timestamps else ''
        print(prefix + line, flush=True)

    try:
        with serial.Serial(a.port, a.baud, timeout=min(a.timeout, 0.2), write_timeout=a.timeout) as port:
            control = Controller(port, a.timeout, emit)
            if a.command:
                return 0 if control.issue(' '.join(a.command)) else 1
            print('Interactive TTS control. Ctrl-Z then Enter on Windows; Ctrl-D on Unix.', flush=True)
            failed = False
            for line in sys.stdin:
                if line.strip() and not control.issue(line):
                    failed = True
            return int(failed)
    except (SessionLost, OSError, UnicodeError) as exc:
        emit('ERR HOST_SESSION_LOST ' + str(exc))
        print('Session closed; command outcome may be unknown. Do not automatically retry.', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
