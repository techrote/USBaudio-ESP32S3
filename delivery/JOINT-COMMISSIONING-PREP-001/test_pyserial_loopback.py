#!/usr/bin/env python3
"""Actual pyserial socket backend on a local-only scripted peer. No COM or USB access."""
import json
import platform
import socket
import sys
import threading
import time
from pathlib import Path

import serial

sys.path.insert(0, str(Path(__file__).resolve().parent / "inputs" / "session"))
from tts_serial import Controller, SessionLost


def run_case(name, events, expect_success):
    received = bytearray()
    failures = []
    sent = threading.Event()
    exchange_done = threading.Event()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)
        endpoint = listener.getsockname()[1]

        def peer():
            try:
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(5)
                    while b"\n" not in received:
                        data = conn.recv(256)
                        if not data:
                            raise RuntimeError("peer closed before command")
                        received.extend(data)
                    origin = time.monotonic()
                    for offset, data in events:
                        time.sleep(max(0.0, origin + offset - time.monotonic()))
                        conn.sendall(data)
                    sent.set()
                    # Keep the client open until the peer has collected any
                    # extra commands. Closing with unread late response bytes
                    # can reset the Windows socket during this observation.
                    # The bounded idle window is fixture teardown only.
                    # The silent peer must stay connected until the client
                    # has observed its completion deadline. This event is
                    # set only after the measured exchange and lost-session
                    # assertion. The peer still verifies all command bytes.
                    if not exchange_done.wait(5):
                        raise RuntimeError("controller completion observation deadline")
                    drain_deadline = time.monotonic() + 0.25
                    while True:
                        remaining = drain_deadline - time.monotonic()
                        if remaining <= 0:
                            break
                        conn.settimeout(remaining)
                        try:
                            data = conn.recv(256)
                        except socket.timeout:
                            break
                        if not data:
                            raise RuntimeError("client closed before peer verification")
                        received.extend(data)
            except Exception as exc:
                failures.append(repr(exc))
                sent.set()

        thread = threading.Thread(target=peer, daemon=True)
        thread.start()
        try:
            with serial.serial_for_url(
                f"socket://127.0.0.1:{endpoint}", timeout=0.2,
                write_timeout=3.0
            ) as port:
                ctl = Controller(port, 2.0 if expect_success else 1.0,
                                 emit=lambda _: None)
                start = time.monotonic()
                outcome = "PASS"
                try:
                    if ctl.issue("STATUS") is not True:
                        raise AssertionError("unexpected command rejection")
                except SessionLost:
                    outcome = "SESSION_LOST"
                elapsed = time.monotonic() - start
                assert port.timeout == 0.2, "timeout not restored"
                assert port.write_timeout == 3.0, "write timeout not restored"
                if expect_success:
                    assert outcome == "PASS" and not ctl.lost, outcome
                    assert elapsed < 1.5, elapsed
                else:
                    assert outcome == "SESSION_LOST" and ctl.lost, outcome
                    assert 0.8 <= elapsed <= 1.8, elapsed
                    try:
                        ctl.issue("STATUS")
                    except SessionLost:
                        pass
                    else:
                        raise AssertionError("lost controller admitted next command")
                exchange_done.set()
                assert sent.wait(5), "peer send deadline"
                # Finish the peer's command observation before the PySerial
                # context closes. Never classify a reset as a successful read.
                thread.join(6)
                assert not thread.is_alive(), "peer did not finish while client open"
                assert not failures, failures
                assert received == b"STATUS\n", bytes(received)
        finally:
            exchange_done.set()
            thread.join(6)
        assert not thread.is_alive(), "peer did not finish"
        assert not failures, failures
        assert received == b"STATUS\n", bytes(received)
        return {"case": name, "outcome": outcome, "elapsed_seconds": elapsed,
                "original_timeout_restored": True, "original_write_timeout_restored": True,
                "commands_received": 1}


def main():
    assert serial.VERSION == "3.5", serial.VERSION
    ack = b"ACK id=1 ADMITTED\n"
    terminal = b"OK id=1 STATUS engine=polyglot\n"
    results = [
        run_case("timely", [(0.05, ack), (0.1, terminal)], True),
        run_case("late_newline", [(0.05, ack), (0.7, terminal[:-1]),
                                 (1.35, b"\n")], False),
        run_case("no_reply", [], False),
        run_case("trickle", [(0.05, ack)] + [
            (0.15 + 0.08 * i, bytes([b])) for i, b in enumerate(terminal)
        ], False),
    ]
    print(json.dumps({"status": "PASS", "platform": platform.platform(),
                      "python": sys.version, "pyserial": serial.VERSION,
                      "backend": "socket://127.0.0.1",
                      "hardwareAccessed": False, "results": results}, indent=2))


if __name__ == "__main__":
    main()
