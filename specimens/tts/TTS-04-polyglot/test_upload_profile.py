import pathlib
import unittest

from compile_profile import compile_profile, load
from upload_profile import (CHUNK_BYTES, CommandRejected, Controller,
                            SessionLost, upload)


HERE = pathlib.Path(__file__).resolve().parent
PROFILE = compile_profile(load(HERE / "profiles" / "base.json"))


class ScriptedPort:
    def __init__(self, responder, timeout=0.7):
        self.responder = responder
        self.timeout = timeout
        self.writes = []
        self.pending = bytearray()
        self.now = 0.0

    def write(self, payload):
        line = payload.decode("ascii").rstrip("\n")
        self.writes.append(line)
        self.pending.extend(self.responder(line, len(self.writes)))
        return len(payload)

    def flush(self):
        return None

    def read(self, size):
        if self.pending:
            data = bytes(self.pending[:size])
            del self.pending[:size]
            return data
        self.now += self.timeout
        return b""

    def clock(self):
        return self.now


class V2Device:
    def __init__(self, fail_command=None, wrong_verb=None):
        self.next_id = 1
        self.received = 0
        self.expected = 0
        self.fail_command = fail_command
        self.wrong_verb = wrong_verb
        self.commands = []

    def __call__(self, command, ordinal):
        self.commands.append(command)
        ident = self.next_id
        self.next_id += 1
        if command == "PGSTATUS":
            detail = f"PGSTATUS phones={PROFILE[4]} rules={PROFILE[5]} staging=0 received=0 expected=0"
        elif command.startswith("PGBEGIN "):
            self.expected = int(command.split()[1])
            self.received = 0
            detail = f"PGBEGIN bytes={self.expected}"
        elif command.startswith("PGDATA "):
            chunk = bytes.fromhex(command[7:])
            self.received += len(chunk)
            if command == self.fail_command:
                return f"ACK id={ident} ADMITTED\nERR id={ident} PROFILE_DATA\n".encode()
            if command == self.wrong_verb:
                return f"ACK id={ident} ADMITTED\nOK id={ident} PGSTATUS phones=40 rules=36 staging=0 received=0 expected=0\n".encode()
            detail = f"PGDATA received={self.received} remaining={self.expected-self.received}"
        elif command == "PGCOMMIT":
            detail = f"PGCOMMIT phones={PROFILE[4]} rules={PROFILE[5]}"
        elif command == "PGABORT":
            detail = "PGABORT"
        else:
            raise AssertionError("unexpected command: " + command)
        return f"ACK id={ident} ADMITTED\nOK id={ident} {detail}\n".encode()


class LateNewlinePort(ScriptedPort):
    def __init__(self):
        super().__init__(lambda _command, _ordinal: b"", timeout=0.0)

    def write(self, payload):
        line = payload.decode("ascii").rstrip("\n")
        self.writes.append(line)
        self.pending.extend(
            b"ACK id=1 ADMITTED\nOK id=1 PGSTATUS phones=40 rules=36 staging=0 received=0 expected=0"
        )
        return len(payload)

    def read(self, size):
        if self.pending:
            data = bytes(self.pending[:size])
            del self.pending[:size]
            return data
        self.now = 0.3
        return b"\n"


class UploadProfileTests(unittest.TestCase):
    def test_upload_checks_every_ack_payload_and_restores_port_timeout(self):
        device = V2Device()
        port = ScriptedPort(device)
        controller = Controller(port, timeout=1.0, clock=port.clock, emit=lambda _: None)

        upload(controller, PROFILE)

        self.assertEqual(port.timeout, 0.7)
        self.assertEqual(port.writes[0], "PGSTATUS")
        self.assertEqual(port.writes[1], f"PGBEGIN {len(PROFILE)}")
        self.assertEqual(port.writes[-2:], ["PGCOMMIT", "PGSTATUS"])
        data_commands = [line for line in port.writes if line.startswith("PGDATA ")]
        self.assertEqual(len(data_commands), (len(PROFILE) + CHUNK_BYTES - 1) // CHUNK_BYTES)
        self.assertEqual(b"".join(bytes.fromhex(line[7:]) for line in data_commands), PROFILE)
        self.assertNotIn("PGABORT", port.writes)

    def test_terminal_without_admission_is_not_success(self):
        port = ScriptedPort(lambda _command, _ordinal: b"OK id=1 PGSTATUS phones=40 rules=36 staging=0 received=0 expected=0\n")
        controller = Controller(port, timeout=0.2, clock=port.clock, emit=lambda _: None)

        with self.assertRaises(SessionLost):
            controller.issue("PGSTATUS")

        self.assertEqual(port.writes, ["PGSTATUS"])
        self.assertTrue(controller.lost)
        self.assertEqual(port.timeout, 0.7)

    def test_terminal_id_must_match_admission(self):
        port = ScriptedPort(lambda _command, _ordinal: b"ACK id=7 ADMITTED\nOK id=8 PGSTATUS phones=40 rules=36 staging=0 received=0 expected=0\n")
        controller = Controller(port, timeout=0.2, clock=port.clock, emit=lambda _: None)

        with self.assertRaisesRegex(SessionLost, "does not match"):
            controller.issue("PGSTATUS")

        self.assertEqual(port.writes, ["PGSTATUS"])
        self.assertTrue(controller.lost)

    def test_partial_ok_prefix_times_out_and_cannot_trigger_followup(self):
        port = ScriptedPort(lambda _command, _ordinal: b"ACK id=1 ADMITTED\nOK id=1 PGSTATUS")
        controller = Controller(port, timeout=0.3, clock=port.clock, emit=lambda _: None)

        with self.assertRaisesRegex(SessionLost, "partial_bytes"):
            controller.issue("PGSTATUS")
        with self.assertRaisesRegex(SessionLost, "already lost"):
            controller.issue("PGDATA 50475031")

        self.assertEqual(port.writes, ["PGSTATUS"])
        self.assertEqual(port.timeout, 0.7)

    def test_response_arriving_at_deadline_is_not_accepted(self):
        port = LateNewlinePort()
        controller = Controller(port, timeout=0.25, clock=port.clock, emit=lambda _: None)

        with self.assertRaises(SessionLost):
            controller.issue("PGSTATUS")

        self.assertEqual(port.writes, ["PGSTATUS"])
        self.assertTrue(controller.lost)

    def test_synchronized_device_error_uses_explicit_abort(self):
        chunk_command = "PGDATA " + PROFILE[:CHUNK_BYTES].hex()
        device = V2Device(fail_command=chunk_command)
        port = ScriptedPort(device)
        controller = Controller(port, timeout=1.0, clock=port.clock, emit=lambda _: None)

        with self.assertRaises(CommandRejected):
            upload(controller, PROFILE)

        self.assertEqual(port.writes[-1], "PGABORT")
        self.assertNotIn("PGCOMMIT", port.writes)
        self.assertFalse(controller.lost)

    def test_wrong_verb_is_ambiguous_and_does_not_abort_or_retry(self):
        data_command = "PGDATA " + PROFILE[:CHUNK_BYTES].hex()
        device = V2Device(wrong_verb=data_command)
        port = ScriptedPort(device)
        controller = Controller(port, timeout=1.0, clock=port.clock, emit=lambda _: None)

        with self.assertRaisesRegex(SessionLost, "unexpected response"):
            upload(controller, PROFILE)

        self.assertEqual(port.writes[-1], data_command)
        self.assertNotIn("PGABORT", port.writes)
        self.assertNotIn("PGCOMMIT", port.writes)
        self.assertTrue(controller.lost)


if __name__ == "__main__":
    unittest.main()
