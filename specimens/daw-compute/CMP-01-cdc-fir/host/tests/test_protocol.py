import struct
import unittest

from cmp01.protocol import (
    COEFFICIENTS_Q15,
    HEADER_SIZE,
    KIND_REQUEST,
    KIND_RESPONSE,
    MAX_SAMPLES,
    OP_FIR_Q15_8,
    OP_INFO,
    ProtocolError,
    crc32,
    decode_fir_result,
    decode_frame,
    encode_frame,
    encode_request,
    fir_payload,
    info_payload,
    q15_fir8,
    validate_info,
)


class ProtocolTests(unittest.TestCase):
    def test_crc32_standard_check_value(self):
        self.assertEqual(crc32(b"123456789"), 0xCBF43926)

    def test_request_round_trip_preserves_transaction_and_binary_payload(self):
        request = encode_request(OP_FIR_Q15_8, 0x78563412, fir_payload([-32768, 0, 32767]))
        frame = decode_frame(request, expected_kind=KIND_REQUEST)
        self.assertEqual(frame.transaction_id, 0x78563412)
        self.assertEqual(frame.opcode, OP_FIR_Q15_8)
        self.assertEqual(frame.payload, b"\x03\x00\x00\x80\x00\x00\xff\x7f")

    def test_impulse_matches_fixed_q15_known_answer(self):
        self.assertEqual(q15_fir8([16384] + [0] * 7), [8192, 4096, 2048, -1024, 512, -256, 128, -64])

    def test_rounding_is_symmetric_around_zero(self):
        self.assertEqual(q15_fir8([1]), [1])
        self.assertEqual(q15_fir8([-1]), [-1])

    def test_bounds_reject_empty_long_and_non_int16_vectors(self):
        for vector in ([], [0] * (MAX_SAMPLES + 1), [32768]):
            with self.subTest(length=len(vector)):
                with self.assertRaises(ValueError):
                    q15_fir8(vector)

    def test_info_capability_vector_is_exact_and_self_checking(self):
        payload = info_payload()
        self.assertEqual(payload[:8], b"CMP1\x01\x80\x08\x0f")
        self.assertEqual(struct.unpack_from("<8h", payload, 8), COEFFICIENTS_Q15)
        validate_info(payload)
        with self.assertRaises(ProtocolError):
            validate_info(payload[:-1])

    def test_payload_crc_detects_corruption(self):
        wire = bytearray(encode_request(OP_FIR_Q15_8, 4, fir_payload([9, -9])))
        wire[-1] ^= 0x80
        with self.assertRaisesRegex(ProtocolError, "payload CRC"):
            decode_frame(bytes(wire))

    def test_header_crc_detects_transaction_id_mutation(self):
        wire = bytearray(encode_request(OP_INFO, 4))
        wire[8] ^= 1
        with self.assertRaisesRegex(ProtocolError, "header CRC"):
            decode_frame(bytes(wire))

    def test_rejects_bad_magic_version_kind_reserved_and_truncation(self):
        original = encode_request(OP_INFO, 10)
        mutations = []
        bad_magic = bytearray(original)
        bad_magic[0] ^= 1
        mutations.append(bytes(bad_magic))
        bad_version = bytearray(original)
        bad_version[4] = 2
        from cmp01.protocol import crc32
        struct.pack_into("<I", bad_version, 20, crc32(bad_version[:20]))
        mutations.append(bytes(bad_version))
        bad_kind = bytearray(original)
        bad_kind[5] = KIND_RESPONSE
        struct.pack_into("<I", bad_kind, 20, crc32(bad_kind[:20]))
        mutations.append(bytes(bad_kind))
        bad_reserved = bytearray(original)
        bad_reserved[14] = 1
        struct.pack_into("<I", bad_reserved, 20, crc32(bad_reserved[:20]))
        mutations.append(bytes(bad_reserved))
        mutations.append(original[:HEADER_SIZE - 1])
        for wire in mutations:
            with self.subTest(wire=wire):
                with self.assertRaises(ProtocolError):
                    decode_frame(wire, expected_kind=KIND_REQUEST)

    def test_rejects_declared_oversize_response_without_allocating_it(self):
        wire = bytearray(encode_frame(KIND_RESPONSE, OP_FIR_Q15_8, 0, 7))
        struct.pack_into("<H", wire, 12, 0xFFFF)
        struct.pack_into("<I", wire, 20, crc32(wire[:20]))
        with self.assertRaisesRegex(ProtocolError, "exceeds protocol maximum"):
            decode_frame(bytes(wire))

    def test_fir_response_count_is_checked(self):
        with self.assertRaises(ProtocolError):
            decode_fir_result(struct.pack("<IHh", 5, 2, 7))


if __name__ == "__main__":
    unittest.main()
