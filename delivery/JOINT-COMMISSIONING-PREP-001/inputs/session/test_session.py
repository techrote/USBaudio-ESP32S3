import unittest
from collections import deque
from tts_serial import Controller, SessionLost


class ScriptedPort:
    def __init__(self, chunks=(), short=False):
        self.chunks = deque(chunks)
        self.writes = []
        self.now = 0
        self.short = short
        self.timeout = 0.2
        self.buffer = b''

    def write(self, data):
        self.writes.append(data)
        return len(data) - int(self.short)

    def read(self, size):
        if not self.buffer:
            if not self.chunks:
                self.now += self.timeout
                return b''
            self.now += min(0.1, self.timeout)
            self.buffer = self.chunks.popleft()
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data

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


class TimedPort:
    def __init__(self, events, timeout=0.2):
        self.events = deque((t, bytes([b])) for t, data in events for b in data)
        self.timeout = timeout
        self.now = 0.0
        self.writes = []

    def clock(self):
        return self.now

    def write(self, data):
        self.writes.append(data)
        return len(data)

    def read(self, size):
        assert size == 1
        limit = self.now + self.timeout
        if self.events and self.events[0][0] <= limit:
            t, data = self.events.popleft()
            self.now = max(self.now, t)
            return data
        self.now = limit
        return b''


class DeadlineTests(unittest.TestCase):
    def setup_port(self, events, timeout=0.2):
        p = TimedPort(events, timeout)
        return p, Controller(p, 1.0, lambda _: None, p.clock)

    def assert_lost(self, events):
        p, c = self.setup_port(events)
        with self.assertRaises(SessionLost):
            c.issue('STATUS')
        self.assertAlmostEqual(p.now, 1.0)
        self.assertEqual(p.timeout, 0.2)
        with self.assertRaises(SessionLost):
            c.issue('STATUS')
        self.assertEqual(p.writes, [b'STATUS\n'])

    def test_late_terminal(self):
        for prefix, terminal in [(b'ACK id=1 ADMITTED\n', b'OK id=1 STATUS yes'),
                                 (b'', b'OK STATUS yes'), (b'', b'ERR id=1 BUSY')]:
            with self.subTest(terminal=terminal):
                self.assert_lost([(0.1, prefix), (0.9, terminal), (1.05, b'\n')])

    def test_trickle(self):
        self.assert_lost([(0.1, b'ACK id=1 ADMITTED\n')] +
                         [(0.2+i*0.1, bytes([b])) for i,b in enumerate(b'OK id=1 STATUS engine=polyglot\n')])

    def test_timely_responses_and_timeout_restore(self):
        for prefix, terminal, expected in [(b'ACK id=1 ADMITTED\n', b'OK id=1 STATUS yes\n', True),
                                            (b'', b'OK STATUS yes\n', True), (b'', b'ERR id=1 BUSY\n', False)]:
            with self.subTest(terminal=terminal):
                p, c = self.setup_port([(0.1, prefix), (0.95, terminal)], 0.07)
                self.assertEqual(c.issue('STATUS'), expected)
                self.assertEqual(p.timeout, 0.07)
                self.assertAlmostEqual(p.now, 0.95)

    def test_no_reply(self):
        self.assert_lost([])

    def test_exact_boundary(self):
        self.assert_lost([(0.1, b'OK STATUS yes'), (1.0, b'\n')])

    def test_partial_reply(self):
        self.assert_lost([(0.1, b'ACK id=1 ADMITTED\n'), (0.9, b'OK id=1 STATUS')])


if __name__ == '__main__':
    unittest.main()
