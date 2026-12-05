import unittest
from pathlib import Path

from audit_compiled_descriptors import inspect_configuration


FIXTURE = Path(__file__).with_name("fixtures") / "uac2-stereo-48k-pcm16.bin"


class CompiledDescriptorAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = FIXTURE.read_bytes()

    def expect_invalid_mutation(self, old: bytes, new: bytes, label: str):
        raw = bytearray(self.baseline)
        offset = raw.find(old)
        self.assertGreaterEqual(offset, 0, f"fixture lacks {label} mutation anchor")
        raw[offset : offset + len(old)] = new
        with self.assertRaisesRegex(ValueError, ".+"):
            inspect_configuration(bytes(raw))

    def test_compiled_stereo_uac2_pcm16_fixture_passes(self):
        result = inspect_configuration(self.baseline)
        self.assertEqual(result["total_length"], 236)
        self.assertEqual(
            {(item["address"], item["max_packet_bytes"]) for item in result["endpoints"]},
            {(0x01, 196), (0x81, 4), (0x82, 196)},
        )
        self.assertEqual(result["stream_formats"]["1:1"]["type_i"]["bit_resolution"], 16)

    def test_rejects_uac1_interface_protocol(self):
        self.expect_invalid_mutation(
            bytes.fromhex("090400000001012004"),
            bytes.fromhex("090400000001010004"),
            "UAC1 protocol",
        )

    def test_rejects_packed_24_bit_playback(self):
        self.expect_invalid_mutation(
            bytes.fromhex("062402010210"),
            bytes.fromhex("062402010318"),
            "packed 24-bit format",
        )

    def test_rejects_data_endpoint_masquerading_as_feedback(self):
        self.expect_invalid_mutation(
            bytes.fromhex("07058111040001"),
            bytes.fromhex("07058105040001"),
            "feedback endpoint role",
        )

    def test_rejects_underreported_playback_packet_size(self):
        self.expect_invalid_mutation(
            bytes.fromhex("07050105c40001"),
            bytes.fromhex("07050105c00001"),
            "192-byte playback packet maximum",
        )

    def test_rejects_missing_feedback_endpoint_count(self):
        self.expect_invalid_mutation(
            bytes.fromhex("090401010201022005"),
            bytes.fromhex("090401010101022005"),
            "wrong active playback endpoint count",
        )

    def test_rejects_non_pcm_format_mask_and_wrong_terminal_link(self):
        self.expect_invalid_mutation(
            bytes.fromhex("10240101000101000000020300000000"),
            bytes.fromhex("10240101000102000000020300000000"),
            "non-PCM subtype",
        )
        self.expect_invalid_mutation(
            bytes.fromhex("10240101000101000000020300000000"),
            bytes.fromhex("10240102000101000000020300000000"),
            "wrong terminal link",
        )

    def test_rejects_broken_audio_control_entity_graph(self):
        self.expect_invalid_mutation(
            bytes.fromhex("1124020101010004020300000000040000"),
            bytes.fromhex("1124020155010004020300000000040000"),
            "undefined playback input terminal reference",
        )
        self.expect_invalid_mutation(
            bytes.fromhex("0c2403030103000204000000"),
            bytes.fromhex("0c240303010300027e000000"),
            "undefined playback output clock source",
        )


if __name__ == "__main__":
    unittest.main()
