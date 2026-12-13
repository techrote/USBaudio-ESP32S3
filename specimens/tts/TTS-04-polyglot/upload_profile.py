#!/usr/bin/env python3
"""Compile and upload a POLYGLOT PGP1 profile through an explicit CDC port.

This tool never flashes firmware. Any uncertain exchange ends the session; it
does not send another profile command or attempt an automatic retry.
"""

import argparse
import binascii
import math
import pathlib
import re
import time

from compile_profile import compile_profile, load


ACK = re.compile(r"ACK id=(\d+) ADMITTED\Z")
TERMINAL = re.compile(r"(OK|ERR) id=(\d+) (.+)\Z")
MAX_LINE_BYTES = 4096
MAX_COMMAND_BYTES = 383
MAX_READ_SLICE_S = 0.2
CHUNK_BYTES = 160


class SessionLost(RuntimeError):
    """The response stream is ambiguous; no further command may be sent."""


class CommandRejected(RuntimeError):
    """The device returned a complete, matched ERR response."""


class Controller:
    """One strict protocol-v2 command session over a serial-like port."""

    def __init__(self, port, timeout=2.0, emit=print, clock=time.monotonic):
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")
        self.port = port
        self.timeout = timeout
        self.emit = emit
        self.clock = clock
        self.last_id = None
        self.lost = False

    def issue(self, line):
        if self.lost:
            raise SessionLost("session already lost; no command sent")
        clean = line.rstrip("\r\n")
        try:
            payload = clean.encode("ascii", "strict")
        except UnicodeError as exc:
            raise ValueError("CDC command must be ASCII") from exc
        if (not payload or len(payload) > MAX_COMMAND_BYTES or b"\r" in payload
                or b"\n" in payload or b"\0" in payload):
            raise ValueError("invalid or overlength CDC command")

        self.emit("SEND " + clean)
        try:
            return self._exchange(payload + b"\n")
        except Exception:
            self.lost = True
            raise

    def _new_id(self, ident):
        # The firmware allocates 1..UINT32_MAX, skipping zero at rollover.
        # Accept only the forward half of that nonzero ring; a duplicate or
        # backward/ambiguous jump is still a lost session.
        if not 1 <= ident <= 0xFFFFFFFF:
            return False
        if self.last_id is None:
            return True
        distance = (ident - self.last_id) % 0xFFFFFFFF
        return 0 < distance <= 0x7FFFFFFF

    def _exchange(self, payload):
        original_timeout = self.port.timeout
        # PySerial exposes a write timeout separate from its read timeout.
        # Other serial-like adapters must provide their own bounded write.
        has_write_timeout = hasattr(self.port, "write_timeout")
        original_write_timeout = (self.port.write_timeout
                                  if has_write_timeout else None)
        changed_write_timeout = False
        pending = bytearray()
        admitted = None
        deadline = self.clock() + self.timeout
        try:
            remaining = deadline - self.clock()
            if remaining <= 0:
                raise SessionLost("command deadline expired before write")
            if has_write_timeout and (original_write_timeout is None
                                      or original_write_timeout > remaining):
                changed_write_timeout = True
                self.port.write_timeout = remaining
            if self.clock() >= deadline:
                raise SessionLost("command deadline expired before write")
            if self.port.write(payload) != len(payload):
                raise SessionLost("partial CDC command write")
            # Do not drain the OS output queue with flush(): that operation
            # has no PySerial timeout. A matched response proves delivery.
            if self.clock() >= deadline:
                raise SessionLost("command write consumed the completion deadline")

            while True:
                remaining = deadline - self.clock()
                if remaining <= 0:
                    break
                budget = min(MAX_READ_SLICE_S, remaining)
                if original_timeout is not None:
                    budget = min(budget, max(0.0, original_timeout))
                self.port.timeout = budget
                raw = self.port.read(1)
                if self.clock() >= deadline:
                    break
                if not raw:
                    continue
                if raw != b"\n":
                    pending.extend(raw)
                    if len(pending) > MAX_LINE_BYTES:
                        raise SessionLost("CDC response line exceeds the host bound")
                    continue

                if pending.endswith(b"\r"):
                    del pending[-1]
                try:
                    reply = pending.decode("ascii", "strict")
                except UnicodeDecodeError as exc:
                    raise SessionLost("non-ASCII CDC response") from exc
                pending.clear()
                self.emit(reply)

                ack = ACK.fullmatch(reply)
                if ack:
                    ident = int(ack[1])
                    if admitted is not None or not self._new_id(ident):
                        raise SessionLost("duplicate, stale, or unexpected admission")
                    admitted = ident
                    continue

                terminal = TERMINAL.fullmatch(reply)
                if not terminal:
                    raise SessionLost("unrecognized or incomplete CDC response")
                kind, ident_text, detail = terminal.groups()
                ident = int(ident_text)
                if admitted is None:
                    if kind != "ERR" or detail not in ("BUSY", "LINE_TOO_LONG"):
                        raise SessionLost("terminal response without a matching admission")
                    if not self._new_id(ident):
                        raise SessionLost("stale pre-admission rejection")
                elif ident != admitted:
                    raise SessionLost("terminal response ID does not match admission")

                self.last_id = ident
                return {"ok": kind == "OK", "id": ident, "detail": detail,
                        "raw": reply}

            raise SessionLost(
                f"completion timeout (admitted_id={admitted}, partial_bytes={len(pending)})")
        finally:
            try:
                if changed_write_timeout:
                    self.port.write_timeout = original_write_timeout
            finally:
                self.port.timeout = original_timeout


def expect_ok(controller, command, expected_detail):
    response = controller.issue(command)
    if not response["ok"]:
        raise CommandRejected(response["raw"])
    matches = (response["detail"].startswith(expected_detail)
               if expected_detail.endswith(" ") else response["detail"] == expected_detail)
    if not matches:
        controller.lost = True
        raise SessionLost("unexpected response for " + command.split(" ", 1)[0])
    return response["detail"]


def status(controller):
    detail = expect_ok(controller, "PGSTATUS", "PGSTATUS ")
    if not re.fullmatch(
            r"PGSTATUS phones=\d+ rules=\d+ staging=0 received=0 expected=0", detail):
        controller.lost = True
        raise SessionLost("device reports an incomplete profile upload")
    return detail


def upload(controller, data):
    if len(data) < 12:
        raise ValueError("compiled PGP1 profile is shorter than its header")
    status(controller)
    opened = False
    try:
        expect_ok(controller, f"PGBEGIN {len(data)}", f"PGBEGIN bytes={len(data)}")
        opened = True
        for start in range(0, len(data), CHUNK_BYTES):
            chunk = data[start:start + CHUNK_BYTES]
            command = "PGDATA " + binascii.hexlify(chunk).decode("ascii")
            received = start + len(chunk)
            remaining = len(data) - received
            expected = f"PGDATA received={received} remaining={remaining}"
            expect_ok(controller, command, expected)
        expect_ok(controller, "PGCOMMIT",
                  f"PGCOMMIT phones={data[4]} rules={data[5]}")
        opened = False
        expect_ok(controller, "PGSTATUS",
                  f"PGSTATUS phones={data[4]} rules={data[5]} staging=0 received=0 expected=0")
    except CommandRejected:
        # A complete matching ERR leaves the response stream synchronized.
        # Only this known case may issue the explicit abort command.
        if opened and not controller.lost:
            try:
                expect_ok(controller, "PGABORT", "PGABORT")
            except (CommandRejected, SessionLost):
                pass
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--timeout", type=float, default=2.0)
    parser.add_argument("profile", type=pathlib.Path)
    args = parser.parse_args(argv)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be finite and positive")

    data = compile_profile(load(args.profile))
    try:
        import serial
    except ImportError:
        raise SystemExit("pyserial is required; no package was installed")

    with serial.Serial(args.port, args.baud,
                       timeout=min(args.timeout, MAX_READ_SLICE_S),
                       write_timeout=args.timeout) as port:
        controller = Controller(port, args.timeout)
        upload(controller, data)
    print(f"PASS profile_bytes={len(data)} chunks={(len(data) + CHUNK_BYTES - 1) // CHUNK_BYTES}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
