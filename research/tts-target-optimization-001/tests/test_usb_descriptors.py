from __future__ import annotations

import base64
import hashlib
import importlib.util
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = HERE / "firmware" / "tools" / "verify_usb_descriptors.py"
SPEC = importlib.util.spec_from_file_location("tts_usb_descriptor_validator", VALIDATOR_PATH)
assert SPEC and SPEC.loader
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


# This authenticated 211-byte configuration is embedded in a synthetic app BIN
# fixture so these tests need neither ESP-IDF nor a compiled firmware artifact.
CONFIGURATION = base64.b64decode(
    "CQLTAAQBAIAyCAsAAgEAIAQJBAAAAAEBIAQJJAEAAv9AAAAIJAoEBQUAABEkAgEBAgAEAgMA"
    "AAAAAAAAEiQGAgEPAAAAAAAAAAAAAAAADCQDAwEBAAIEAAAACQQBAAABAiAFCQQBAQEBAiAF"
    "ECQBAwABAQAAAAIDAAAAAAYkAgECEAcFgQ3AAAEIJQEAAAAAAAgLAgICAgAACQQCAAECAgAH"
    "BSQAIAEFJAEAAwQkAgYFJAYCAwcFggMIAAEJBAMAAgoAAAAHBQMCQAAABwWDAkAAAA=="
)
DEVICE_PREFIX = bytes.fromhex("12010002ef0201403a30")
DEVICE_SUFFIX = bytes.fromhex("000101020301")


def device_descriptor(pid: int, vid: int = 0x303A) -> bytes:
    return DEVICE_PREFIX[:8] + vid.to_bytes(2, "little") + pid.to_bytes(2, "little") + DEVICE_SUFFIX


def app_fixture(engine: str = "microvox", *, include_device: bool = True,
                include_configuration: bool = True) -> bytes:
    pid = validator.ENGINE_PIDS[engine]
    pieces = [b"synthetic-app-prefix\xAA\x55"]
    if include_device:
        pieces.extend((device_descriptor(pid), b"\xA5\x5A"))
    if include_configuration:
        pieces.append(CONFIGURATION)
    return b"".join(pieces)


class UsbDescriptorValidatorTests(unittest.TestCase):
    def test_accepts_expected_engine_identity_and_configuration(self) -> None:
        self.assertEqual(
            hashlib.sha256(CONFIGURATION).hexdigest(),
            validator.CONFIGURATION_DESCRIPTOR_SHA256,
        )
        proof = validator.validate_image(app_fixture("microvox"), "microvox")
        self.assertEqual(proof["vid"], "303A")
        self.assertEqual(proof["pid"], "80C1")
        self.assertEqual(proof["deviceDescriptorBytes"], 18)
        self.assertEqual(proof["configurationDescriptorBytes"], 211)
        self.assertEqual(
            proof["configurationDescriptorSha256"],
            validator.CONFIGURATION_DESCRIPTOR_SHA256,
        )

    def test_accepts_lpc_speak_identity(self) -> None:
        proof = validator.validate_image(app_fixture("lpc-speak"), "lpc-speak")
        self.assertEqual(proof["vid"], "303A")
        self.assertEqual(proof["pid"], "80C2")

    def test_rejects_wrong_device_identity(self) -> None:
        image = b"prefix" + device_descriptor(0x80C2) + b"padding" + CONFIGURATION
        with self.assertRaisesRegex(ValueError, "expected exactly one complete.*found 0"):
            validator.validate_image(image, "microvox")

    def test_rejects_missing_device_descriptor(self) -> None:
        with self.assertRaisesRegex(ValueError, "found 0"):
            validator.validate_image(app_fixture(include_device=False), "microvox")

    def test_rejects_duplicate_device_descriptor(self) -> None:
        image = app_fixture() + b"padding" + device_descriptor(0x80C1)
        with self.assertRaisesRegex(ValueError, "found 2"):
            validator.validate_image(image, "microvox")

    def test_rejects_bad_configuration_digest(self) -> None:
        bad_configuration = bytearray(CONFIGURATION)
        bad_configuration[-1] ^= 0x01
        image = b"prefix" + device_descriptor(0x80C1) + bytes(bad_configuration)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validator.validate_image(image, "microvox")

    def test_rejects_missing_configuration_descriptor(self) -> None:
        with self.assertRaisesRegex(ValueError, "configuration descriptor; found 0"):
            validator.validate_image(
                app_fixture(include_configuration=False), "microvox"
            )

    def test_rejects_duplicate_configuration_descriptor(self) -> None:
        image = app_fixture() + b"padding" + CONFIGURATION
        with self.assertRaisesRegex(ValueError, "configuration descriptor; found 2"):
            validator.validate_image(image, "microvox")


if __name__ == "__main__":
    unittest.main()
