import unittest
from collections import deque
from tts_serial import Controller, SessionLost


class ScriptedPort:
    def __init__(self, chunks=(), short=False):
        self.chunks = deque(chunks)
        self.writes = []
        self.now = 0
        self.short = short

    def write(self, data):
        self.writes.append(data)
        return len(data) - int(self.short)

    def readline(self, size):
        self.now += 0.1
        if not self.chunks:
            return b''
        data = self.chunks.popleft()
        if len(data) > size:
            self.chunks.appendleft(data[size:])
        return data[:size]

    def clock(self):
        return self.now


class SessionTests(unittest.TestCase):
    def controller(self, chunks, short=False):
        p = ScriptedPort(chunks, short)
        messages = []
        return p, Controller(p, 1, messages.append, p.clock), messages

    def test_fragmented_admission_and_completion(self):
        p, c, messages = self.controller([b'ACK id=1 ADMIT', b'TED\r\n', b'OK id=1 SAY', b' units=4\r', b'\n'])
        self.assertTrue(c.issue('SAY hello'))
        self.assertEqual(messages, ['SEND SAY hello', 'ACK id=1 ADMITTED', 'OK id=1 SAY units=4'])
        self.assertEqual(p.writes, [b'SAY hello\n'])

    def test_timeout_stops_late_reply_misattribution(self):
        p, c, _ = self.controller([b'ACK id=1 ADMITTED\n'])
        with self.assertRaises(SessionLost):
            c.issue('SAY first')
        p.chunks.extend([b'OK id=1 SAY units=4\n', b'ACK id=2 ADMITTED\n', b'OK id=2 SAY units=5\n'])
        with self.assertRaises(SessionLost):
            c.issue('SAY second')
        self.assertEqual(p.writes, [b'SAY first\n'])

    def test_partial_terminal_is_not_success(self):
        _, c, _ = self.controller([b'ACK id=1 ADMITTED\n', b'OK id=1 SAY'])
        with self.assertRaises(SessionLost):
            c.issue('SAY hello')

    def test_synchronized_rejections_allow_next_command(self):
        _, c, _ = self.controller([b'ERR id=1 BUSY\n', b'ACK id=2 ADMITTED\n', b'ERR id=2 RANGE\n', b'ACK id=3 ADMITTED\n', b'OK id=3 STATUS engine=test\n'])
        self.assertFalse(c.issue('SAY hello'))
        self.assertFalse(c.issue('RATE 999'))
        self.assertTrue(c.issue('STATUS'))

    def test_legacy_replies(self):
        _, c, _ = self.controller([b'ERR RANGE\r\n', b'OK STATUS engine=test\r\n'])
        self.assertFalse(c.issue('RATE 999'))
        self.assertTrue(c.issue('STATUS'))

    def test_ambiguous_replies_stop(self):
        for chunks in ([b'OK id=1 SAY units=4\n'], [b'ACK id=1 ADMITTED\n', b'OK id=2 SAY units=4\n'], [b'ACK id=1 ADMITTED\n', b'OK SAY units=4\n'], [b'ACK id=1 ADMITTED\n', b'ACK id=2 ADMITTED\n'], [b'X'*4097]):
            with self.subTest(chunks=chunks[0][:30]):
                p, c, _ = self.controller(chunks)
                with self.assertRaises(SessionLost):
                    c.issue('SAY hello')
                with self.assertRaises(SessionLost):
                    c.issue('STATUS')
                self.assertEqual(len(p.writes), 1)

    def test_stale_id(self):
        _, c, _ = self.controller([b'ACK id=3 ADMITTED\n', b'OK id=3 STATUS yes\n', b'ACK id=3 ADMITTED\n'])
        self.assertTrue(c.issue('STATUS'))
        with self.assertRaises(SessionLost):
            c.issue('SAY hello')

    def test_partial_write_stops(self):
        p, c, _ = self.controller([], short=True)
        with self.assertRaises(SessionLost):
            c.issue('SAY hello')
        with self.assertRaises(SessionLost):
            c.issue('STATUS')
        self.assertEqual(len(p.writes), 1)

    def test_invalid_local_input_not_sent(self):
        p, c, _ = self.controller([b'ACK id=1 ADMITTED\n', b'OK id=1 STATUS yes\n'])
        for line in ('SAY café', 'SAY x\nSTATUS', 'SAY '+('x'*384), 'SAY \x00x'):
            self.assertFalse(c.issue(line))
        self.assertTrue(c.issue('STATUS'))
        self.assertEqual(p.writes, [b'STATUS\n'])


if __name__ == '__main__':
    unittest.main()
