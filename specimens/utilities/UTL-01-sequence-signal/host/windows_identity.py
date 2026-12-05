"""Fail-closed Windows audio/HID device-container identity binding.

The audio side is selected by PortAudio index and queried with its WASAPI
extension.  The HID side is selected by the exact path returned by hidapi and
resolved through SetupAPI.  Friendly names are deliberately not consulted.
"""

from __future__ import annotations

import ctypes
import hashlib
import sys
import uuid
from typing import Callable, NamedTuple


class IdentityResolutionError(RuntimeError):
    """A safe, identifier-free reason that exact device identity is unknown."""


class IdentityApiUnavailable(IdentityResolutionError):
    """The required Windows or PortAudio identity API is unavailable."""


class IdentityNotFound(IdentityResolutionError):
    """An exact selected endpoint/path has no unique PnP container identity."""


class IdentityAmbiguous(IdentityResolutionError):
    """The selected interface path resolves to more than one present devnode."""


class IdentityMismatch(IdentityResolutionError):
    """The selected audio and diagnostic HID functions are not one container."""


class AudioEndpointIdentity(NamedTuple):
    endpoint_id: str
    container_id: str


def _canonical_guid(value: object, description: str) -> str:
    if value is None:
        raise IdentityNotFound(f"{description} container identity is unavailable")
    try:
        parsed = uuid.UUID(str(value).strip().strip("{}"))
    except (ValueError, AttributeError, TypeError) as error:
        raise IdentityNotFound(f"{description} container identity is invalid") from error
    if parsed.int == 0:
        raise IdentityNotFound(f"{description} container identity is null")
    return str(parsed)


def verify_container_join(
    input_index: int,
    output_index: int,
    hid_path: str | bytes,
    *,
    audio_identity_for_index: Callable[[int], AudioEndpointIdentity | tuple[str, str]],
    hid_container_for_path: Callable[[str | bytes], str],
) -> dict[str, object]:
    """Join exactly the selected input, output and HID path through ContainerId.

    Low-level lookups are injected so verdict and ambiguity behavior can be
    exercised deterministically without Windows, sound hardware, or HID I/O.
    Returned evidence contains only one-way fingerprints, never raw PnP IDs.
    """
    if isinstance(input_index, bool) or not isinstance(input_index, int) or input_index < 0:
        raise IdentityNotFound("selected WASAPI capture index is invalid")
    if isinstance(output_index, bool) or not isinstance(output_index, int) or output_index < 0:
        raise IdentityNotFound("an explicit WASAPI playback index is required for identity binding")
    if not isinstance(hid_path, (str, bytes)) or not hid_path:
        raise IdentityNotFound("selected HID interface path is unavailable")

    try:
        capture = audio_identity_for_index(input_index)
        playback = audio_identity_for_index(output_index)
        hid_container = hid_container_for_path(hid_path)
    except IdentityResolutionError:
        raise
    except Exception as error:
        # Never copy native exception text into the receipt: it can contain a
        # device path or an OS identifier.
        raise IdentityNotFound("selected endpoint identity lookup failed") from error

    try:
        capture_endpoint, capture_container = capture
        playback_endpoint, playback_container = playback
    except (TypeError, ValueError) as error:
        raise IdentityNotFound("selected WASAPI endpoint identity is incomplete") from error

    if not capture_endpoint or not playback_endpoint:
        raise IdentityNotFound("selected WASAPI endpoint identity is incomplete")

    capture_container = _canonical_guid(capture_container, "capture endpoint")
    playback_container = _canonical_guid(playback_container, "playback endpoint")
    hid_container = _canonical_guid(hid_container, "diagnostic HID interface")
    if not (capture_container == playback_container == hid_container):
        raise IdentityMismatch("selected WASAPI and HID functions have different container identities")

    def fingerprint(value: object) -> str:
        return hashlib.sha256(str(value).encode("utf-8", errors="surrogatepass")).hexdigest()[:16]

    return {
        "verified": True,
        "binding_method": "windows-pnp-container-id",
        "capture_endpoint_fingerprint": fingerprint(capture_endpoint),
        "playback_endpoint_fingerprint": fingerprint(playback_endpoint),
        "container_fingerprint": fingerprint(capture_container),
    }


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_uint32)]


class _BLOB(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("pBlobData", ctypes.c_void_p)]


class _PROPVARIANT_UNION(ctypes.Union):
    _fields_ = [
        ("pointer", ctypes.c_void_p),
        ("wide_integer", ctypes.c_int64),
        ("raw", ctypes.c_ubyte * 8),
        # The SDK's BLOB arm is DWORD + pointer. Its natural 64-bit alignment
        # expands the inner value union and therefore PROPVARIANT to 24 bytes.
        ("blob", _BLOB),
    ]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", ctypes.c_ushort),
        ("wReserved1", ctypes.c_ushort),
        ("wReserved2", ctypes.c_ushort),
        ("wReserved3", ctypes.c_ushort),
        ("value", _PROPVARIANT_UNION),
    ]


_PKEY_DEVICE_CONTAINER_ID = _PROPERTYKEY(
    _GUID(0x8C7ED206, 0x3F8A, 0x4827,
          (ctypes.c_ubyte * 8)(0xB3, 0xAB, 0xAE, 0x9E, 0x1F, 0xAE, 0xFC, 0x6C)),
    2,
)
_VT_CLSID = 72
_DEVPROP_TYPE_GUID = 0x0000000D


def _com_method(instance: ctypes.c_void_p, index: int, result_type, *argument_types):
    if not instance or not instance.value:
        raise IdentityNotFound("selected WASAPI endpoint returned no COM object")
    vtable = ctypes.cast(instance, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    address = vtable[index]
    if not address:
        raise IdentityApiUnavailable("Windows Core Audio method is unavailable")
    return ctypes.WINFUNCTYPE(result_type, ctypes.c_void_p, *argument_types)(address)


def _propvariant_container_id(value: _PROPVARIANT) -> str:
    if value.vt != _VT_CLSID or not value.value.pointer:
        raise IdentityNotFound("WASAPI endpoint has no GUID container property")
    raw = ctypes.string_at(value.value.pointer, 16)
    return str(uuid.UUID(bytes_le=raw))


def _portaudio_endpoint_identity(device_index: int, sounddevice_module) -> AudioEndpointIdentity:
    if sys.platform != "win32":
        raise IdentityApiUnavailable("exact endpoint binding is supported only on Windows")
    library = _load_ctypes_portaudio(sounddevice_module)
    get_device = getattr(library, "PaWasapi_GetIMMDevice", None)
    if get_device is None:
        raise IdentityApiUnavailable("pinned PortAudio DLL lacks PaWasapi_GetIMMDevice")
    try:
        get_device.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
        get_device.restype = ctypes.c_int
    except (AttributeError, TypeError) as error:
        raise IdentityApiUnavailable("PortAudio WASAPI identity export has an unsupported binding") from error

    try:
        ole32 = ctypes.WinDLL("ole32", use_last_error=True)
    except (AttributeError, OSError) as error:
        raise IdentityApiUnavailable("Windows Core Audio runtime is unavailable") from error

    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoTaskMemFree.restype = None
    ole32.PropVariantClear.argtypes = [ctypes.POINTER(_PROPVARIANT)]
    ole32.PropVariantClear.restype = ctypes.c_long

    # If the host already initialized COM as STA, RPC_E_CHANGED_MODE is safe:
    # use that apartment and do not balance it with CoUninitialize here.
    com_result = int(ole32.CoInitializeEx(None, 0))
    if com_result not in (0, 1, -2147417850):  # S_OK, S_FALSE, RPC_E_CHANGED_MODE
        raise IdentityApiUnavailable("Windows COM initialization failed")
    should_uninitialize = com_result in (0, 1)
    try:
        device = ctypes.c_void_p()
        pa_result = int(get_device(int(device_index), ctypes.byref(device)))
        if pa_result != 0 or not device.value:
            raise IdentityNotFound("PortAudio could not resolve the selected WASAPI endpoint")

        # PortAudio's implementation returns its cached `deviceInfo->device`
        # pointer without AddRef; treat it as borrowed and do not Release it.
        get_id = _com_method(device, 5, ctypes.c_long, ctypes.POINTER(ctypes.c_wchar_p))
        endpoint_id = ctypes.c_wchar_p()
        get_id_result = get_id(device, ctypes.byref(endpoint_id))
        try:
            if get_id_result < 0 or not endpoint_id.value:
                raise IdentityNotFound("Windows could not read the selected endpoint identity")
            endpoint_text = endpoint_id.value
        finally:
            if endpoint_id.value:
                ole32.CoTaskMemFree(ctypes.cast(endpoint_id, ctypes.c_void_p))

        open_store = _com_method(device, 4, ctypes.c_long, ctypes.c_uint32,
                                 ctypes.POINTER(ctypes.c_void_p))
        property_store = ctypes.c_void_p()
        if open_store(device, 0, ctypes.byref(property_store)) < 0 or not property_store.value:
            raise IdentityNotFound("Windows could not read the selected endpoint properties")
        try:
            get_value = _com_method(property_store, 5, ctypes.c_long,
                                    ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT))
            variant = _PROPVARIANT()
            try:
                property_result = get_value(
                    property_store, ctypes.byref(_PKEY_DEVICE_CONTAINER_ID), ctypes.byref(variant)
                )
                if property_result < 0:
                    raise IdentityNotFound("WASAPI endpoint container identity is unavailable")
                container_id = _propvariant_container_id(variant)
            finally:
                ole32.PropVariantClear(ctypes.byref(variant))
        finally:
            release = _com_method(property_store, 2, ctypes.c_uint32)
            release(property_store)
        return AudioEndpointIdentity(endpoint_text, container_id)
    finally:
        if should_uninitialize:
            ole32.CoUninitialize()


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("InterfaceClassGuid", _GUID),
        ("Flags", ctypes.c_uint32),
        ("Reserved", ctypes.c_void_p),
    ]


class _SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("ClassGuid", _GUID),
        ("DevInst", ctypes.c_uint32),
        ("Reserved", ctypes.c_void_p),
    ]


def _validate_windows_abi() -> dict[str, int]:
    """Fail closed if ctypes no longer matches the Win32 SDK structures used here."""
    pointer_size = ctypes.sizeof(ctypes.c_void_p)
    expected_device_data_size = 32 if pointer_size == 8 else 28
    if pointer_size not in (4, 8):
        raise IdentityApiUnavailable("unsupported Windows pointer size")
    expected_propvariant_size = 24 if pointer_size == 8 else 16
    if ctypes.sizeof(_PROPVARIANT) != expected_propvariant_size or _PROPVARIANT.value.offset != 8:
        raise IdentityApiUnavailable("PROPVARIANT ctypes layout differs from the Windows SDK")
    if ctypes.sizeof(_PROPERTYKEY) != 20:
        raise IdentityApiUnavailable("PROPERTYKEY ctypes layout differs from the Windows SDK")
    if (
        ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA) != expected_device_data_size
        or _SP_DEVICE_INTERFACE_DATA.Reserved.offset != 24
    ):
        raise IdentityApiUnavailable("SP_DEVICE_INTERFACE_DATA ctypes layout differs from the Windows SDK")
    if (
        ctypes.sizeof(_SP_DEVINFO_DATA) != expected_device_data_size
        or _SP_DEVINFO_DATA.Reserved.offset != 24
    ):
        raise IdentityApiUnavailable("SP_DEVINFO_DATA ctypes layout differs from the Windows SDK")
    return {
        "pointer_size": pointer_size,
        "propvariant_size": ctypes.sizeof(_PROPVARIANT),
        "propertykey_size": ctypes.sizeof(_PROPERTYKEY),
        "sp_device_interface_data_size": ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA),
        "sp_devinfo_data_size": ctypes.sizeof(_SP_DEVINFO_DATA),
    }


def _decode_hid_path(path: str | bytes) -> str:
    if isinstance(path, bytes):
        try:
            decoded = path.decode("utf-8", errors="strict")
        except UnicodeDecodeError as error:
            raise IdentityNotFound("selected HID interface path cannot be decoded") from error
    else:
        decoded = path
    if not decoded or "\x00" in decoded:
        raise IdentityNotFound("selected HID interface path is invalid")
    return decoded


def _setupapi_hid_container_for_path(path: str | bytes) -> str:
    if sys.platform != "win32":
        raise IdentityApiUnavailable("exact HID binding is supported only on Windows")
    selected_path = _decode_hid_path(path)
    try:
        setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
        hid_dll = ctypes.WinDLL("hid", use_last_error=True)
    except (AttributeError, OSError) as error:
        raise IdentityApiUnavailable("Windows HID/SetupAPI runtime is unavailable") from error

    HDEVINFO = ctypes.c_void_p
    hid_guid = _GUID()
    hid_dll.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
    hid_dll.HidD_GetHidGuid.restype = None
    hid_dll.HidD_GetHidGuid(ctypes.byref(hid_guid))

    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_GUID), ctypes.c_wchar_p,
                                               ctypes.c_void_p, ctypes.c_uint32]
    setupapi.SetupDiGetClassDevsW.restype = HDEVINFO
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [HDEVINFO, ctypes.POINTER(_SP_DEVINFO_DATA),
        ctypes.POINTER(_GUID), ctypes.c_uint32, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA)]
    setupapi.SetupDiEnumDeviceInterfaces.restype = ctypes.c_int
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [HDEVINFO,
        ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(_SP_DEVINFO_DATA)]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = ctypes.c_int
    setupapi.SetupDiGetDevicePropertyW.argtypes = [HDEVINFO, ctypes.POINTER(_SP_DEVINFO_DATA),
        ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_ubyte),
        ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32]
    setupapi.SetupDiGetDevicePropertyW.restype = ctypes.c_int
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [HDEVINFO]
    setupapi.SetupDiDestroyDeviceInfoList.restype = ctypes.c_int

    # DIGCF_PRESENT | DIGCF_DEVICEINTERFACE.  Matching uses the complete
    # opaque path, case-insensitively, as Windows device paths are case-neutral.
    device_set = setupapi.SetupDiGetClassDevsW(ctypes.byref(hid_guid), None, None, 0x2 | 0x10)
    if not device_set or device_set == HDEVINFO(-1).value:
        raise IdentityNotFound("Windows could not enumerate HID interfaces")
    try:
        matches: list[_SP_DEVINFO_DATA] = []
        index = 0
        while True:
            interface = _SP_DEVICE_INTERFACE_DATA()
            interface.cbSize = ctypes.sizeof(interface)
            ok = setupapi.SetupDiEnumDeviceInterfaces(device_set, None, ctypes.byref(hid_guid),
                                                       index, ctypes.byref(interface))
            if not ok:
                error_code = ctypes.get_last_error()
                if error_code == 259:  # ERROR_NO_MORE_ITEMS
                    break
                raise IdentityNotFound("Windows HID interface enumeration failed")
            index += 1

            required = ctypes.c_uint32(0)
            detail_ok = setupapi.SetupDiGetDeviceInterfaceDetailW(
                device_set, ctypes.byref(interface), None, 0, ctypes.byref(required), None)
            detail_header_size = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if detail_ok or required.value < detail_header_size + ctypes.sizeof(ctypes.c_wchar):
                raise IdentityNotFound("Windows returned an invalid HID interface path size")
            detail = ctypes.create_string_buffer(required.value)
            # SP_DEVICE_INTERFACE_DETAIL_DATA_W.cbSize is 8 on 64-bit Windows
            # and 6 on 32-bit Windows; the UTF-16 path begins at offset four.
            ctypes.cast(detail, ctypes.POINTER(ctypes.c_uint32)).contents.value = detail_header_size
            devinfo = _SP_DEVINFO_DATA()
            devinfo.cbSize = ctypes.sizeof(devinfo)
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(
                device_set, ctypes.byref(interface), ctypes.cast(detail, ctypes.c_void_p),
                required.value, ctypes.byref(required), ctypes.byref(devinfo),
            ):
                raise IdentityNotFound("Windows could not resolve a HID interface path")
            interface_path = ctypes.wstring_at(ctypes.addressof(detail) + 4)
            if interface_path.casefold() == selected_path.casefold():
                matches.append(devinfo)

        if not matches:
            raise IdentityNotFound("selected HID path has no present Windows interface")
        if len(matches) != 1:
            raise IdentityAmbiguous("selected HID path resolves ambiguously")

        device_property = _PROPERTYKEY(
            _GUID(0x8C7ED206, 0x3F8A, 0x4827,
                  (ctypes.c_ubyte * 8)(0xB3, 0xAB, 0xAE, 0x9E, 0x1F, 0xAE, 0xFC, 0x6C)),
            2,
        )
        property_type = ctypes.c_uint32(0)
        required = ctypes.c_uint32(0)
        result = (ctypes.c_ubyte * 16)()
        if not setupapi.SetupDiGetDevicePropertyW(
            device_set, ctypes.byref(matches[0]), ctypes.byref(device_property),
            ctypes.byref(property_type), result, ctypes.sizeof(result), ctypes.byref(required), 0,
        ):
            raise IdentityNotFound("selected HID interface has no PnP container identity")
        if property_type.value != _DEVPROP_TYPE_GUID or required.value != 16:
            raise IdentityNotFound("selected HID PnP container identity has an unexpected type")
        return str(uuid.UUID(bytes_le=bytes(result)))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(device_set)


def bind_selected_windows_devices(
    input_index: int,
    output_index: int,
    hid_path: str | bytes,
    sounddevice_module,
) -> dict[str, object]:
    """Resolve and verify actual selected Windows endpoints; never name-match."""
    if sys.platform != "win32":
        raise IdentityApiUnavailable("exact endpoint binding is supported only on Windows")
    _validate_windows_abi()
    return verify_container_join(
        input_index,
        output_index,
        hid_path,
        audio_identity_for_index=lambda index: _portaudio_endpoint_identity(index, sounddevice_module),
        hid_container_for_path=_setupapi_hid_container_for_path,
    )


def _load_ctypes_portaudio(sounddevice_module):
    """Load the same pinned DLL path through ctypes (sounddevice._lib is CFFI)."""
    library_name = getattr(sounddevice_module, "_libname", None)
    if not library_name:
        raise IdentityApiUnavailable("sounddevice did not expose its loaded PortAudio library path")
    try:
        return ctypes.CDLL(str(library_name))
    except (OSError, TypeError) as error:
        raise IdentityApiUnavailable("pinned PortAudio DLL could not be loaded through ctypes") from error


def portaudio_wasapi_export_present(sounddevice_module) -> bool:
    """Check the pinned PortAudio DLL only; does not query/open devices."""
    try:
        library = _load_ctypes_portaudio(sounddevice_module)
    except IdentityApiUnavailable:
        return False
    return getattr(library, "PaWasapi_GetIMMDevice", None) is not None


def windows_ci_export_smoke(sounddevice_module=None) -> dict[str, object]:
    """Verify pinned sounddevice/PortAudio packaging without audio or HID I/O."""
    if sys.platform != "win32":
        raise IdentityApiUnavailable("PortAudio WASAPI export smoke is Windows-only")
    try:
        from importlib.metadata import version
        import sounddevice as sd
    except ImportError as error:
        raise IdentityApiUnavailable("pinned sounddevice package is unavailable") from error
    sd = sounddevice_module or sd
    package_version = version("sounddevice")
    if package_version != "0.5.6":
        raise IdentityApiUnavailable("sounddevice package version differs from the pinned CI version")
    abi = _validate_windows_abi()
    if not portaudio_wasapi_export_present(sd):
        raise IdentityApiUnavailable("pinned PortAudio DLL does not export PaWasapi_GetIMMDevice")
    return {
        "verdict": "PASS",
        "sounddevice_version": package_version,
        "export": "PaWasapi_GetIMMDevice",
        "ctypes_abi": abi,
        "audio_streams_opened": False,
        "hid_interfaces_enumerated_or_opened": False,
    }


def main() -> int:
    import json

    result = windows_ci_export_smoke()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
