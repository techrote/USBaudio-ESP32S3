import ctypes
import struct
import unittest
import uuid
from unittest.mock import patch

from host import windows_identity


CONTAINER = "B8927B89-3026-4330-9D50-3A73DBA04089"
OTHER_CONTAINER = "44152BC5-1D56-4C9B-9859-8E51D9CF9D0D"


class WindowsIdentityJoinTests(unittest.TestCase):
    def make_join(self, *, capture=CONTAINER, playback=CONTAINER, hid=CONTAINER,
                  input_index=3, output_index=8, hid_path=b"\\\\?\\hid#selected-interface"):
        audio = {
            input_index: windows_identity.AudioEndpointIdentity(
                "{0.0.1.00000000}.{capture-endpoint}", capture
            ),
            output_index: windows_identity.AudioEndpointIdentity(
                "{0.0.0.00000000}.{playback-endpoint}", playback
            ),
        }
        return windows_identity.verify_container_join(
            input_index,
            output_index,
            hid_path,
            audio_identity_for_index=lambda index: audio[index],
            hid_container_for_path=lambda path: hid if path == hid_path else None,
        )

    def test_exact_selected_container_join_passes_without_friendly_name_identity(self):
        # This boundary deliberately has no friendly-name argument. Generic or
        # user-renamed Windows labels therefore cannot create or block a match.
        result = self.make_join()
        self.assertTrue(result["verified"])
        self.assertEqual(result["binding_method"], "windows-pnp-container-id")
        self.assertEqual(len(result["container_fingerprint"]), 16)
        self.assertNotIn(CONTAINER, str(result))
        self.assertNotIn("selected-interface", str(result))

    def test_capture_endpoint_container_mismatch_fails_closed(self):
        with self.assertRaises(windows_identity.IdentityMismatch):
            self.make_join(capture=OTHER_CONTAINER)

    def test_playback_endpoint_container_mismatch_fails_closed(self):
        with self.assertRaises(windows_identity.IdentityMismatch):
            self.make_join(playback=OTHER_CONTAINER)

    def test_hid_container_mismatch_fails_closed(self):
        with self.assertRaises(windows_identity.IdentityMismatch):
            self.make_join(hid=OTHER_CONTAINER)

    def test_missing_capture_or_playback_identity_fails_closed(self):
        def missing(_index):
            raise windows_identity.IdentityNotFound("missing")

        with self.assertRaises(windows_identity.IdentityNotFound):
            windows_identity.verify_container_join(
                3, 8, b"selected", audio_identity_for_index=missing,
                hid_container_for_path=lambda _path: CONTAINER,
            )

    def test_missing_or_ambiguous_hid_path_fails_closed(self):
        for exception_type in (
            windows_identity.IdentityNotFound,
            windows_identity.IdentityAmbiguous,
        ):
            with self.subTest(error_type=exception_type.__name__):
                with self.assertRaises(exception_type):
                    self.make_join_hid_error(exception_type("no unique path"))

    def make_join_hid_error(self, error):
        return windows_identity.verify_container_join(
            3, 8, b"selected",
            audio_identity_for_index=lambda index: windows_identity.AudioEndpointIdentity(
                f"endpoint-{index}", CONTAINER
            ),
            hid_container_for_path=lambda _path: (_ for _ in ()).throw(error),
        )

    def test_unsupported_identity_api_is_inconclusive_input_to_verdict(self):
        def unsupported(_index):
            raise windows_identity.IdentityApiUnavailable("no WASAPI extension")

        with self.assertRaises(windows_identity.IdentityApiUnavailable):
            windows_identity.verify_container_join(
                3, 8, b"selected", audio_identity_for_index=unsupported,
                hid_container_for_path=lambda _path: CONTAINER,
            )

    def test_null_malformed_and_missing_container_ids_are_rejected(self):
        for invalid in (None, "00000000-0000-0000-0000-000000000000", "not-a-guid"):
            with self.subTest(value=invalid):
                with self.assertRaises(windows_identity.IdentityNotFound):
                    self.make_join(hid=invalid)

    def test_propvariant_vt_clsid_decodes_windows_guid_byte_order(self):
        guid = uuid.UUID(CONTAINER)
        storage = (ctypes.c_ubyte * 16).from_buffer_copy(guid.bytes_le)
        value = windows_identity._PROPVARIANT()
        value.vt = windows_identity._VT_CLSID
        value.value.pointer = ctypes.cast(storage, ctypes.c_void_p)
        self.assertEqual(windows_identity._propvariant_container_id(value), str(guid))

    def test_ctypes_layout_matches_32_or_64_bit_windows_sdk(self):
        pointer_size = struct.calcsize("P")
        expected_device_data_size = 32 if pointer_size == 8 else 28
        expected_propvariant_size = 24 if pointer_size == 8 else 16
        self.assertIn(pointer_size, (4, 8))
        self.assertEqual(ctypes.sizeof(windows_identity._PROPVARIANT), expected_propvariant_size)
        self.assertEqual(windows_identity._PROPVARIANT.value.offset, 8)
        self.assertEqual(ctypes.sizeof(windows_identity._PROPERTYKEY), 20)
        self.assertEqual(ctypes.sizeof(windows_identity._SP_DEVICE_INTERFACE_DATA), expected_device_data_size)
        self.assertEqual(windows_identity._SP_DEVICE_INTERFACE_DATA.Reserved.offset, 24)
        self.assertEqual(ctypes.sizeof(windows_identity._SP_DEVINFO_DATA), expected_device_data_size)
        self.assertEqual(windows_identity._SP_DEVINFO_DATA.Reserved.offset, 24)
        self.assertEqual(windows_identity._validate_windows_abi()["pointer_size"], pointer_size)

    def test_invalid_indices_and_empty_path_are_rejected(self):
        for input_index, output_index, path in ((-1, 8, b"x"), (3, -1, b"x"), (3, 8, b"")):
            with self.subTest(input_index=input_index, output_index=output_index, path=path):
                with self.assertRaises(windows_identity.IdentityNotFound):
                    self.make_join(input_index=input_index, output_index=output_index, hid_path=path)

    def test_export_smoke_uses_sounddevice_library_path_without_device_access(self):
        class FakeLibrary:
            PaWasapi_GetIMMDevice = object()

        class FakeSoundDevice:
            _libname = "pinned-portaudio.dll"

        with patch.object(windows_identity.ctypes, "CDLL", return_value=FakeLibrary()) as load:
            self.assertTrue(windows_identity.portaudio_wasapi_export_present(FakeSoundDevice()))
        load.assert_called_once_with("pinned-portaudio.dll")

    def test_export_smoke_rejects_missing_pinned_portaudio_symbol(self):
        class FakeLibrary:
            pass

        class FakeSoundDevice:
            _libname = "pinned-portaudio.dll"

        with patch.object(windows_identity.ctypes, "CDLL", return_value=FakeLibrary()):
            self.assertFalse(windows_identity.portaudio_wasapi_export_present(FakeSoundDevice()))


if __name__ == "__main__":
    unittest.main()
