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


class WritePort(TimedPort):
    def __init__(self, events, write_delay, write_timeout=None, short=False):
        super().__init__(events, timeout=0.07)
        self.write_timeout = write_timeout
        self.write_delay = write_delay
        self.short = short
        self.write_budgets = []
        self.reads = 0
    def write(self, data):
        self.writes.append(data)
        self.write_budgets.append(self.write_timeout)
        if self.write_timeout is not None and self.write_delay > self.write_timeout:
            self.now += self.write_timeout
            raise TimeoutError('scripted write timeout')
        self.now += self.write_delay
        return len(data) - int(self.short)
    def read(self, size):
        self.reads += 1
        return super().read(size)

class BoundaryTests(unittest.TestCase):
    def controller(self, chunks):
        p = ScriptedPort(chunks)
        return p, Controller(p, 1, lambda _: None, p.clock)
    def assert_lost(self, c, p, exception=SessionLost):
        with self.assertRaises(exception):
            c.issue('STATUS')
        count = len(p.writes)
        with self.assertRaises(SessionLost):
            c.issue('STATUS')
        self.assertEqual(len(p.writes), count)
    def test_rollover(self):
        p,c = self.controller([b'ACK id=4294967295 ADMITTED\n', b'OK id=4294967295 STATUS yes\n', b'ACK id=1 ADMITTED\n', b'OK id=1 STATUS yes\n'])
        self.assertTrue(c.issue('STATUS'))
        self.assertTrue(c.issue('STATUS'))
        self.assertEqual(c.last_id, 1)
    def test_rollover_pre_admission_rejection(self):
        p,c = self.controller([b'ACK id=4294967295 ADMITTED\n', b'OK id=4294967295 STATUS yes\n', b'ERR id=1 BUSY\n', b'ACK id=2 ADMITTED\n', b'OK id=2 STATUS yes\n'])
        self.assertTrue(c.issue('STATUS'))
        self.assertFalse(c.issue('STATUS'))
        self.assertTrue(c.issue('STATUS'))
    def test_zero_refused(self):
        for chunks in ([b'ACK id=0 ADMITTED\n', b'OK id=0 STATUS yes\n'], [b'ERR id=0 BUSY\n']):
            with self.subTest(chunks=chunks):
                p,c = self.controller(chunks)
                self.assert_lost(c,p)
    def test_stale_pre_wrap_refused(self):
        p,c = self.controller([b'ACK id=1 ADMITTED\n', b'OK id=1 STATUS yes\n', b'ACK id=4294967295 ADMITTED\n', b'OK id=4294967295 STATUS yes\n'])
        self.assertTrue(c.issue('STATUS'))
        self.assert_lost(c,p)
    def test_forward_half_ring_boundary(self):
        for ident, expected in [(2147483648, True), (2147483649, False)]:
            p,c = self.controller([b'ACK id=1 ADMITTED\n', b'OK id=1 STATUS yes\n', f'ACK id={ident} ADMITTED\n'.encode(), f'OK id={ident} STATUS yes\n'.encode()])
            self.assertTrue(c.issue('STATUS'))
            if expected:
                self.assertTrue(c.issue('STATUS'))
            else:
                self.assert_lost(c,p)
    def make_write(self, events, delay, write_timeout=None, short=False):
        p=WritePort(events, delay, write_timeout, short)
        return p, Controller(p, 1, lambda _: None, p.clock)
    def test_write_and_read_share_deadline(self):
        p,c=self.make_write([(0.75,b'ACK id=1 ADMITTED\n'), (1.1,b'OK id=1 STATUS yes\n')], 0.6)
        self.assert_lost(c,p)
        self.assertAlmostEqual(p.now,1)
        self.assertEqual(p.write_budgets,[1])
        self.assertIsNone(p.write_timeout)
        self.assertEqual(p.timeout,0.07)
    def test_exact_write_boundary_no_read(self):
        p,c=self.make_write([(1,b'OK STATUS yes\n')],1)
        self.assert_lost(c,p)
        self.assertEqual(p.reads,0)
        self.assertAlmostEqual(p.now,1)
        self.assertIsNone(p.write_timeout)
    def test_long_write_is_bounded(self):
        p,c=self.make_write([], 2, 5)
        self.assert_lost(c,p,TimeoutError)
        self.assertAlmostEqual(p.now,1)
        self.assertEqual(p.write_budgets,[1])
        self.assertEqual(p.write_timeout,5)
        self.assertEqual(p.timeout,0.07)
        self.assertEqual(p.reads,0)
    def test_shorter_write_timeout_retained(self):
        p,c=self.make_write([],0.5,0.25)
        self.assert_lost(c,p,TimeoutError)
        self.assertAlmostEqual(p.now,0.25)
        self.assertEqual(p.write_timeout,0.25)
        self.assertEqual(p.write_budgets,[0.25])
    def test_timely_response_restores_both_timeouts(self):
        p,c=self.make_write([(0.5,b'ACK id=1 ADMITTED\n'), (0.95,b'OK id=1 STATUS yes\n')], 0.4, 5)
        self.assertTrue(c.issue('STATUS'))
        self.assertAlmostEqual(p.now,0.95)
        self.assertEqual(p.write_budgets,[1])
        self.assertEqual(p.write_timeout,5)
        self.assertEqual(p.timeout,0.07)
    def test_partial_write_restores_both_timeouts(self):
        p,c=self.make_write([],0.1,None,True)
        self.assert_lost(c,p)
        self.assertEqual(p.write_budgets,[1])
        self.assertIsNone(p.write_timeout)
        self.assertEqual(p.timeout,0.07)
        self.assertEqual(p.reads,0)

if __name__ == '__main__':
    unittest.main()
