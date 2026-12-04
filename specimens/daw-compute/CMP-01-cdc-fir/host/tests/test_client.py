import struct
import unittest

from cmp01.client import Cmp01Client
from cmp01.protocol import (
    DeviceError,
    KIND_REQUEST,
    OP_FIR_Q15_8,
    OP_INFO,
    ProtocolError,
    TransportTimeout,
    decode_frame,
    encode_frame,
    fir_payload,
    info_payload,
    q15_fir8,
)


class FakeCdcPort:
    def __init__(self, mode="normal", max_read=7):
        self.mode = mode
        self.max_read = max_read
        self.rx = bytearray()
        self.write_count = 0

    def reset_input_buffer(self):
        self.rx.clear()

    def flush(self):
        return None

    def write(self, wire):
        self.write_count += 1
        request = decode_frame(wire, expected_kind=KIND_REQUEST)
        if self.mode == "timeout":
            return len(wire)
        if self.mode == "bad_txid":
            txid = (request.transaction_id + 1) & 0xFFFFFFFF
        else:
            txid = request.transaction_id
        if self.mode == "device_error":
            response = encode_frame(2, request.opcode, 7, txid)
        elif request.opcode == OP_INFO:
            response = encode_frame(2, request.opcode, 0, txid, info_payload())
        elif request.opcode == OP_FIR_Q15_8:
            count = struct.unpack_from("<H", request.payload)[0]
            samples = list(struct.unpack_from(f"<{count}h", request.payload, 2))
            output = q15_fir8(samples)
            payload = struct.pack("<IH", 17, count) + struct.pack(f"<{count}h", *output)
            response = encode_frame(2, request.opcode, 0, txid, payload)
        else:
            response = encode_frame(2, request.opcode, 3, txid)
        if self.mode == "bad_payload_crc":
            response = bytearray(response)
            response[-1] ^= 0x20
            response = bytes(response)
        self.rx.extend(response)
        return len(wire)

    def read(self, count):
        if not self.rx:
            return b""
        count = min(count, self.max_read, len(self.rx))
        result = bytes(self.rx[:count])
        del self.rx[:count]
        return result


class ClientTests(unittest.TestCase):
    def test_matches_reference_and_handles_partial_serial_reads(self):
        port = FakeCdcPort(max_read=3)
        client = Cmp01Client(port, timeout_s=0.2, initial_transaction_id=0xFFFFFFFE)
        samples = [-32768, -2, 0, 32767]
        frame, wall_s, cpu_s = client.request(OP_FIR_Q15_8, fir_payload(samples))
        count = struct.unpack_from("<H", frame.payload, 4)[0]
        output = list(struct.unpack_from(f"<{count}h", frame.payload, 6))
        self.assertEqual(output, q15_fir8(samples))
        self.assertGreaterEqual(wall_s, 0)
        self.assertGreaterEqual(cpu_s, 0)
        self.assertEqual(client.next_transaction_id(), 0xFFFFFFFF)
        self.assertEqual(client.next_transaction_id(), 0)

    def test_wrong_transaction_is_rejected(self):
        client = Cmp01Client(FakeCdcPort("bad_txid"), timeout_s=0.2, initial_transaction_id=9)
        with self.assertRaisesRegex(ProtocolError, "does not match"):
            client.request(OP_INFO)

    def test_bad_response_crc_is_rejected(self):
        client = Cmp01Client(FakeCdcPort("bad_payload_crc"), timeout_s=0.2, initial_transaction_id=9)
        with self.assertRaisesRegex(ProtocolError, "payload CRC"):
            client.request(OP_INFO)

    def test_nonzero_device_status_is_not_reported_as_success(self):
        client = Cmp01Client(FakeCdcPort("device_error"), timeout_s=0.2, initial_transaction_id=9)
        with self.assertRaises(DeviceError) as caught:
            client.request(OP_INFO)
        self.assertEqual(caught.exception.status, 7)

    def test_missing_response_has_bounded_deadline(self):
        client = Cmp01Client(FakeCdcPort("timeout"), timeout_s=0.02, initial_transaction_id=1)
        with self.assertRaises(TransportTimeout):
            client.request(OP_INFO)

    def test_host_allows_only_declared_timeout_range(self):
        with self.assertRaises(ValueError):
            Cmp01Client(FakeCdcPort(), timeout_s=0)


if __name__ == "__main__":
    unittest.main()
