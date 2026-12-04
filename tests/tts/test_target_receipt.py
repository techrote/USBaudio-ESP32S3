#!/usr/bin/env python3
import hashlib
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "tts"))
from target_receipt import (
    CONFIG_SIGNATURE,
    DEVICE_PREFIX,
    DEVICE_SUFFIX,
    EXPECTED_PIDS,
    find_configuration_descriptor,
    find_device_descriptor,
    inspect_usb_descriptors,
    no_psram_enabled,
)


def device_descriptor(pid):
    return DEVICE_PREFIX + pid.to_bytes(2, "little") + DEVICE_SUFFIX


def configuration_descriptor():
    return CONFIG_SIGNATURE + bytes(211 - len(CONFIG_SIGNATURE))


class TargetReceiptTests(unittest.TestCase):
    def test_all_four_expected_pids_are_distinct(self):
        self.assertEqual(set(EXPECTED_PIDS.values()), {0x80C1, 0x80C2, 0x80C3, 0x80C4})

    def test_exact_identity_and_configuration_are_reported(self):
        specimen = "TTS-01-microvox"
        config = configuration_descriptor()
        image = b"prefix" + device_descriptor(EXPECTED_PIDS[specimen]) + b"middle" + config + b"tail"
        result = inspect_usb_descriptors(image, specimen, hashlib.sha256(config).hexdigest())
        self.assertEqual(result["vid"], "303A")
        self.assertEqual(result["pid"], "80C1")
        self.assertEqual(result["device_descriptor_offset"], len(b"prefix"))
        self.assertEqual(result["configuration_offset"], len(b"prefix") + 18 + len(b"middle"))
        self.assertEqual(result["configuration_bytes"], 211)

    def test_wrong_pid_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unexpected PID"):
            find_device_descriptor(device_descriptor(0x80B1), "TTS-01-microvox")

    def test_polyglot_expected_pid_is_repository_local_c4(self):
        self.assertEqual(EXPECTED_PIDS["TTS-04-polyglot"], 0x80C4)
        result = find_device_descriptor(device_descriptor(0x80C4), "TTS-04-polyglot")
        self.assertEqual(result["pid"], "80C4")

    def test_polyglot_old_b4_pid_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unexpected PID"):
            find_device_descriptor(device_descriptor(0x80B4), "TTS-04-polyglot")

    def test_duplicate_device_descriptors_are_rejected(self):
        descriptor = device_descriptor(0x80C2)
        with self.assertRaisesRegex(ValueError, "found 2"):
            find_device_descriptor(descriptor + descriptor, "TTS-02-lpc-speak")

    def test_truncated_device_descriptor_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "found 0"):
            find_device_descriptor(device_descriptor(0x80C3)[:-1], "TTS-03-neurovox")

    def test_unknown_specimen_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown TTS specimen"):
            find_device_descriptor(device_descriptor(0x80C1), "TTS-99-unknown")

    def test_wrong_configuration_hash_is_rejected(self):
        config = configuration_descriptor()
        with self.assertRaisesRegex(ValueError, "found 0"):
            find_configuration_descriptor(config, "0" * 64)

    def test_truncated_configuration_is_rejected(self):
        config = configuration_descriptor()[:-1]
        with self.assertRaisesRegex(ValueError, "found 0"):
            find_configuration_descriptor(config, hashlib.sha256(config).hexdigest())

    def test_duplicate_configurations_are_rejected(self):
        config = configuration_descriptor()
        with self.assertRaisesRegex(ValueError, "found 2"):
            find_configuration_descriptor(config + config, hashlib.sha256(config).hexdigest())

    def test_psram_enabled_config_is_not_mislabeled(self):
        self.assertFalse(no_psram_enabled("CONFIG_SPIRAM=y\n"))

    def test_disabled_psram_comment_is_treated_as_disabled(self):
        self.assertTrue(no_psram_enabled("# CONFIG_SPIRAM=y is not set\n"))

    def test_other_disabled_spiram_value_is_treated_as_disabled(self):
        self.assertTrue(no_psram_enabled("CONFIG_SPIRAM=n\n"))


if __name__ == "__main__":
    unittest.main()
