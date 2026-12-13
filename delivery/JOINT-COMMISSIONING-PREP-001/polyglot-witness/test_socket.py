"""Actual Windows PySerial socket backend; modeled device, never COM or USB."""
import json, pathlib, socket, sys, threading, time, unittest
import serial
import upload_profile as u
from compile_profile import compile_profile, load

PROFILE = compile_profile(load(pathlib.Path(__file__).with_name("vesper.json")))
MAX = 0xffffffff

class Witness(unittest.TestCase):
    def exchange(self, mode):
        self.assertEqual(sys.platform, "win32")
        self.assertEqual(serial.VERSION, "3.5")
        self.assertEqual(len(PROFILE), 268)
        commands, errors, ids = [], [], []
        payload = bytearray()
        done = threading.Event()
        commit_count = 0
        expected_count = 6 if mode == "upload" else 2 if mode == "stale" else 1
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            listener.settimeout(8)
            url = "socket://127.0.0.1:" + str(listener.getsockname()[1])
            def peer():
                nonlocal commit_count
                try:
                    with listener.accept()[0] as conn:
                        conn.settimeout(8)
                        pending = bytearray()
                        def command():
                            while b"\n" not in pending:
                                chunk = conn.recv(1024)
                                if not chunk:
                                    raise RuntimeError("early disconnect")
                                pending.extend(chunk)
                            pos = pending.index(10)
                            line = bytes(pending[:pos]).decode("ascii")
                            del pending[:pos+1]
                            commands.append(line)
                            return line
                        def send(raw):
                            for i in range(0, len(raw), 7):
                                conn.sendall(raw[i:i+7])
                                time.sleep(.001)
                        for k in range(expected_count):
                            cmd = command()
                            ident = ([MAX-1, MAX, 1, 2, 3, 4][k]
                                     if mode == "upload" else
                                     MAX if mode == "stale" and k == 1 else
                                     0 if mode == "zero" else 1)
                            ids.append(ident)
                            if mode == "silent":
                                continue
                            if mode == "late":
                                send(f"ACK id={ident} ADMITTED\r\nOK id={ident} PGSTATUS ok".encode())
                                time.sleep(1.35)
                                send(b"\r\n")
                                continue
                            if cmd == "PGSTATUS":
                                detail = f"PGSTATUS phones={PROFILE[4]} rules={PROFILE[5]} staging=0 received=0 expected=0"
                            elif cmd == f"PGBEGIN {len(PROFILE)}":
                                detail = f"PGBEGIN bytes={len(PROFILE)}"
                            elif cmd.startswith("PGDATA "):
                                payload.extend(bytes.fromhex(cmd[7:]))
                                detail = f"PGDATA received={len(payload)} remaining={len(PROFILE)-len(payload)}"
                            elif cmd == "PGCOMMIT":
                                if bytes(payload) != PROFILE:
                                    raise RuntimeError("incorrect profile payload")
                                commit_count += 1
                                detail = f"PGCOMMIT phones={PROFILE[4]} rules={PROFILE[5]}"
                            else:
                                raise RuntimeError("unexpected command: "+cmd)
                            send(f"ACK id={ident} ADMITTED\r\nOK id={ident} {detail}\r\n".encode())
                        if not done.wait(8):
                            raise RuntimeError("client did not observe result")
                        if pending:
                            raise RuntimeError("unexpected buffered command")
                        conn.settimeout(.25)
                        try:
                            extra = conn.recv(1024)
                        except socket.timeout:
                            pass
                        else:
                            raise RuntimeError("unexpected command or early close: "+repr(extra))
                except Exception as exc:
                    errors.append(repr(exc))
            thread = threading.Thread(target=peer, daemon=True)
            thread.start()
            try:
                with serial.serial_for_url(url, timeout=.2, write_timeout=2.0) as port:
                    try:
                        c = u.Controller(port, timeout=1.0 if mode in ("silent", "late") else 2.0, emit=lambda _:None)
                        start = time.monotonic()
                        if mode == "upload":
                            u.upload(c, PROFILE)
                        else:
                            if mode == "stale":
                                self.assertEqual(c.issue("PGSTATUS")["id"], 1)
                            with self.assertRaises(u.SessionLost):
                                c.issue("PGSTATUS")
                        elapsed = time.monotonic()-start
                        if mode in ("silent","late"):
                            self.assertGreaterEqual(elapsed, .85)
                            self.assertLess(elapsed, 1.30)
                        if mode != "upload":
                            with self.assertRaises(u.SessionLost):
                                c.issue("PGSTATUS")
                            self.assertTrue(c.lost)
                        self.assertEqual(port.timeout, .2)
                        self.assertEqual(port.write_timeout, 2.0)
                    finally:
                        done.set()
                        thread.join(10)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(errors, [])
            finally:
                done.set()
                thread.join(10)
        self.assertEqual(len(commands), expected_count)
        if mode == "upload":
            self.assertEqual(ids, [MAX-1, MAX, 1, 2, 3, 4])
            self.assertEqual(bytes(payload), PROFILE)
            self.assertEqual(commit_count, 1)
            self.assertEqual(commands[0], "PGSTATUS")
            self.assertEqual(commands[-2:], ["PGCOMMIT", "PGSTATUS"])
        else:
            self.assertEqual(commands, ["PGSTATUS"]*expected_count)
            self.assertEqual(commit_count, 0)
        print(json.dumps({"case":mode,"result":"PASS","platform":sys.platform,
                          "pyserial":serial.VERSION,"backend":"socket://",
                          "elapsed_s":round(elapsed,6),"commands":len(commands),
                          "ids":ids,"commits":commit_count,"profile_bytes":len(payload),
                          "timeouts_restored":True,"physical_usb":False}),flush=True)
    def test_rollover_upload(self): self.exchange("upload")
    def test_stale_id(self): self.exchange("stale")
    def test_zero_id(self): self.exchange("zero")
    def test_late_delimiter(self): self.exchange("late")
    def test_silent_peer(self): self.exchange("silent")

if __name__ == "__main__":
    unittest.main(verbosity=2)
