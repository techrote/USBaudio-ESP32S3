import unittest
from pathlib import Path

from audit_compiled_descriptors import inspect_configuration, validate_hid_report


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

    def hid_fixture(self, report_descriptor_length=23):
        raw = bytearray(self.baseline)
        hid = (
            bytes.fromhex("090403000103000007")  # interface 3, HID class, one endpoint
            + bytes.fromhex("09211101000122")
            + report_descriptor_length.to_bytes(2, "little")
            + bytes.fromhex("0705830340000a")  # interrupt IN 0x83, 64 bytes, 10 ms
        )
        raw[2:4] = (len(raw) + len(hid)).to_bytes(2, "little")
        raw[4] = 4
        raw.extend(hid)
        return bytes(raw)

    def expect_invalid_hid_mutation(self, old: bytes, new: bytes, label: str):
        raw = bytearray(self.hid_fixture())
        offset = raw.find(old)
        self.assertGreaterEqual(offset, 0, f"HID fixture lacks {label} mutation anchor")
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

    def test_composite_uac2_hid_status_extension_preserves_audio_descriptors(self):
        result = inspect_configuration(self.hid_fixture())
        self.assertEqual(result["total_length"], 261)
        self.assertEqual(result["advertised_interfaces"], 4)
        self.assertEqual(result["hid"]["interface"], 3)
        self.assertEqual(result["hid"]["report_id"], 2)
        self.assertEqual(result["hid"]["wire_bytes_with_report_id"], 64)
        self.assertIn((3, 0, 0x83), {
            (item["interface"], item["alternate_setting"], item["address"])
            for item in result["endpoints"]
        })
        self.assertEqual(
            {(item["address"], item["max_packet_bytes"]) for item in result["endpoints"]
             if item["interface"] < 3},
            {(0x01, 196), (0x81, 4), (0x82, 196)},
        )

    def test_composite_uac2_queue_diagnostics_feature_profile_is_admitted(self):
        result = inspect_configuration(self.hid_fixture(report_descriptor_length=38))
        self.assertEqual(result["hid"]["report_id"], 2)
        self.assertEqual(result["hid"]["feature_report_id"], 3)
        self.assertEqual(result["hid"]["feature_payload_bytes"], 63)

    def test_rejects_wrong_hid_interface_class(self):
        self.expect_invalid_hid_mutation(
            bytes.fromhex("090403000103000007"),
            bytes.fromhex("090403000101000007"),
            "HID interface class",
        )

    def test_rejects_wrong_hid_descriptor_length(self):
        self.expect_invalid_hid_mutation(
            bytes.fromhex("092111010001221700"),
            bytes.fromhex("092111010001221600"),
            "HID report descriptor length",
        )

    def test_rejects_wrong_hid_endpoint_address_type_size_and_interval(self):
        old = bytes.fromhex("0705830340000a")
        for label, new in (
            ("endpoint address", bytes.fromhex("0705030340000a")),
            ("transfer type", bytes.fromhex("0705830540000a")),
            ("packet size", bytes.fromhex("0705830320000a")),
            ("interval", bytes.fromhex("07058303400001")),
        ):
            with self.subTest(label=label):
                self.expect_invalid_hid_mutation(old, new, label)

    def test_rejects_hid_report_id_or_length_drift(self):
        expected = bytes.fromhex("0600ff0901a10185020911150026ff007508953f8102c0")
        validate_hid_report(expected)
        for old, new in (
            (bytes.fromhex("8502"), bytes.fromhex("8501")),
            (bytes.fromhex("953f"), bytes.fromhex("953e")),
            (bytes.fromhex("8102"), bytes.fromhex("9102")),
        ):
            report = bytearray(expected)
            offset = report.find(old)
            report[offset : offset + len(old)] = new
            with self.assertRaisesRegex(ValueError, "HID report"):
                validate_hid_report(bytes(report))

    def test_id3_feature_is_appended_without_changing_id2_input_descriptor(self):
        base = bytes.fromhex("0600ff0901a10185020911150026ff007508953f8102c0")
        diagnostic = bytes.fromhex(
            "0600ff0901a10185020911150026ff007508953f8102"
            "85030912150026ff007508953fb102c0"
        )
        validate_hid_report(diagnostic)
        self.assertEqual(diagnostic[: len(base) - 1], base[:-1])

    def test_rejects_missing_hid_descriptor(self):
        raw = bytearray(self.hid_fixture())
        hid_descriptor = bytes.fromhex("092111010001221700")
        offset = raw.find(hid_descriptor)
        self.assertGreaterEqual(offset, 0)
        del raw[offset : offset + len(hid_descriptor)]
        raw[2:4] = len(raw).to_bytes(2, "little")
        with self.assertRaisesRegex(ValueError, "HID descriptor"):
            inspect_configuration(bytes(raw))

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
