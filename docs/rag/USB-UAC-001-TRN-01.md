---
id: RAG-USB-UAC-001-TRN-01
version: 0.1.0
date: 2026-11-28
status: draft-hold
source_repository: https://github.com/techrote/USBaudio-ESP32S3
source_commit: 8bf823d8479631e30f43f8282ef289e06f68f7cf
candidate: TRN-01
---

# USB-UAC-001 — TRN-01 initial stereo specimen

This record captures one ESP32-S3 UAC2 firmware build and its pre-install Windows host inventory. The firmware has not been flashed or enumerated. Build, generated descriptors and offline host simulation are not physical USB audio evidence.

## USB-UAC-TRN01-BUILD-001 — BUILD-REPRODUCED

**Claim:** Source commit `8bf823d8479631e30f43f8282ef289e06f68f7cf` builds for `esp32s3` with ESP-IDF `v5.5.6` source commit `880a203ae603d08a94d06aa01e0d6761958e5e9`, compiler `xtensa-esp-elf-gcc 14.2.0_20260121`, Python `3.12.10` and esptool `4.14.0`. The output app is 240,480 bytes, SHA-256 `45b4aec0539f646fdb192a438eb353e2a54ea526f93a6e9df1e97d24964b81c1`; ELF SHA-256 is `7252919461571bdfb0e6e7caf1bb72c003e4e95e394ce711e7e7e3e15541ad1e`. The app image is archived at `specimens/usb-transport/TRN-01-espressif-uac/evidence/artifacts/trn01-uac2-48k-stereo-pcm16.bin`. Build receipt and exact output sizes are in the specimen's `evidence/qualification.json`.

**Scope:** This demonstrates compilation and an extractable application image. It does not establish that the image boots, enumerates, streams, or meets latency or integrity targets. Component versions and content hashes are pinned in `specimens/usb-transport/TRN-01-espressif-uac/firmware/dependencies.lock`: Espressif `usb_device_uac` 1.3.2, Espressif TinyUSB `0.19.0~3`, and `cmake_utilities` 1.4.1.

## USB-UAC-TRN01-DESC-001 — BUILD-REPRODUCED-ELF-SYMBOLS

**Claim:** The linked firmware ELF contains a 261-byte USB configuration with four interfaces and an AudioControl collection of 93 bytes. Interface 0 is UAC2 AudioControl, 1 is host-to-device playback, 2 is device-to-host recording, and 3 is vendor HID. Audio stream alternates 0 and 1 use zero and active bandwidth. Playback uses OUT endpoint `0x01` (196-byte maximum packet) plus explicit asynchronous feedback IN `0x81` (4 bytes); recording uses IN `0x82` (196 bytes); HID status uses IN `0x83` (64-byte endpoint allocation). Both audio Type-I descriptors are stereo PCM16 in 2-byte subslots at the sole advertised 48,000 Hz rate. The clock source descriptor entity ID is 4. The device descriptor advertises VID:PID `303A:8001`.

**Evidence boundary:** `specimens/usb-transport/TRN-01-espressif-uac/evidence/descriptor-evidence.json` contains exact ELF symbol bytes and parser checks for lengths, alternates, endpoint allocations and PCM subslot/resolution. `onWireCapture` is `null`. These are not descriptors observed by a Windows USB stack or hardware analyzer.

## USB-UAC-TRN01-ARCH-001 — BUILD-REPRODUCED-SOURCE / PHYSICAL-NOT-RUN

**Claim:** The initial architecture delegates UAC2 transport and explicit feedback to pinned Espressif `usb_device_uac` plus its TinyUSB integration. A static 20 ms application ring stores host playback only in identity mode. The generated recording mode emits deterministic stereo samples; identity mode routes playback samples to capture. Playback callbacks count received frames and malformed bytes; loopback counts dropped and underflow frames and ring watermarks. HID carries mode, route, gain, mute, status and counters; audio PCM is not carried over serial or HID. No analog ADC/DAC path is included.

**Configuration:** Fixed full-speed 48 kHz stereo PCM16. Component playback and recording service intervals are 10 ms. Software FIFOs allocate 2,156 bytes for playback OUT and 4,312 bytes for recording IN; the separate identity ring stores 3,840 bytes. These are capacities, not measured occupancy, startup delay or latency. The descriptor maps Front Left and Front Right. The speaker feature unit exposes master volume and mute; the pinned component callback does not identify channel, and its microphone feature unit is not advertised because no matching callback is serviced.

**Interpretation:** This is a minimal single-rate full-duplex architecture suitable for testing one host/device clock relationship, but it remains a candidate until enumeration and sustained streaming pass. The component's fixed-rate and platform behavior, endpoint selection, asynchronous feedback, task timing and PHY handoff still require target evidence. No other endpoint, sample rate, sample width, DAW route, suspend/resume or reconnect behavior is established.

## USB-UAC-TRN01-HOST-001 — HOST-REPRODUCED-PREINSTALL

**Claim:** On Windows 11 Pro build `26300`, pre-install inventory found two active Realtek render endpoints, zero active capture endpoints, zero UAC endpoints for TRN-01 and zero TRN-01 HID interfaces. Both Realtek render endpoints reported stereo 48 kHz 32-bit extensible IEEE-float mix formats. WASAPI returned exact shared-mode support (`S_OK`, no closest-format response) and exclusive exact support for PCM16 stereo/48 kHz on those Realtek render endpoints. An exact shared client format does not prove a native hardware format or bypass Windows Audio Engine processing.

**Evidence boundary:** `specimens/usb-transport/TRN-01-espressif-uac/evidence/windows-preinstall-baseline.json` records this host-only inventory with local MMDevice GUIDs redacted. It says nothing about target playback/record formats, channel mapping, the Windows USB Audio class driver, shared/exclusive UAC streaming, or DAW behavior. The C# `self-check` passed determinism, PCM bytes, sample alignment, exact sample comparison and zero synthetic relative drift without opening audio hardware.

## USB-UAC-TRN01-PHYSICAL-001 — NOT-RUN

**Claim:** Physical USB Audio Class qualification has not run. COM22 and COM23 are ESP32-S3 native USB Serial/JTAG interfaces at VID:PID `303A:1001`; they are not observed USB-UART bridges. Each read-only flash dump was 4 MiB of erased `0xFF`. COM22's private dump SHA-256 is `0dc8e79f4bbd9837d8f17e9e6050eed696530921d1fd215ab24a59458215decc`; the dump itself remains outside the repository.

**Blocker:** The first persistent install must program the standard ESP-IDF bootloader at `0x0000`, partition table at `0x8000`, and app at `0x10000`. The owner authorized firmware writes but separately prohibited boot-configuration changes. No flash write, eFuse change, driver install, wiring change or unrelated-device action was made. `flash.ps1` requires a specific explicit switch for bootloader/partition writes, allowlists COM22/COM23 and captures a fresh private full-flash backup before writing. This physical gate requires explicit owner approval.

**Next evidence required:** On-wire descriptor capture; Windows playback and recording endpoint IDs/formats; WASAPI shared and exclusive captures; sample-index match, mismatch and discontinuity metrics; WASAPI QPC-based roundtrip latency; repeated correlation drift points; firmware ring watermarks; sustained-run and reconnect/suspend receipts; DAW routing where practical. Do not infer ASIO support from UAC enumeration.

## USB-UAC-TRN01-BUDGET-001 — DERIVED

At 48,000 sample frames/s, one full-speed USB frame per millisecond carries nominally 48 audio sample frames. Stereo PCM16 requires `48 × 2 channels × 2 bytes = 192 bytes/ms` in each direction. The endpoint descriptor allows 196 bytes (one additional four-byte stereo frame) on each data endpoint. Two maximum data packets plus one four-byte feedback packet total 396 bytes/ms, or 3.168 Mbit/s before protocol overhead. This is packet arithmetic, not a bus trace.

For four-channel 48 kHz PCM16 in each direction, data payload is `384 bytes/ms` per direction and `768 bytes/ms` aggregate (`6.144 Mbit/s`) before overhead; allowing one extra four-channel frame gives 392 bytes maximum per endpoint packet. This is not rejected by raw-rate arithmetic alone, but must be checked against endpoint and host scheduling budgets before implementation. Four-channel 48 kHz packed PCM24 would use 576 bytes/ms per direction and 9.216 Mbit/s aggregate before overhead; its per-endpoint packet would fit under 1,023 bytes, but full-speed bus overhead margin needs analysis. Four-channel 48 kHz 32-bit subslots require `768 bytes/ms` each direction and `1,536 bytes/ms` aggregate (`12.288 Mbit/s`), exceeding the full-speed raw rate before USB overhead and therefore cannot fit as one full-duplex full-speed function. Stereo 96 kHz PCM16 would require 384 bytes/ms per data endpoint and is below the 1,023-byte full-speed isochronous endpoint limit, but it is unimplemented and unmeasured. Stereo 96 kHz packed PCM24 would require 576 bytes/ms per direction and 9.216 Mbit/s aggregate before overhead; possible fit still needs bus-scheduling and feedback analysis. Stereo 96 kHz PCM24-in-32 would use 768 bytes/ms per direction and 12.288 Mbit/s aggregate, so it cannot fit full-duplex at full speed. At 44.1 kHz, samples do not map to a fixed integer count per 1 ms USB frame; packet cadence and clock feedback must be measured.

## USB-UAC-TRN01-PLATFORM-001 — DOCUMENTED / NOT-PHYSICALLY-QUALIFIED

The selected component is the Espressif `usb_device_uac` 1.3.2 release. Its pinned README says dynamic microphone/speaker sample-rate changes are unsupported and one firmware configuration cannot be compatible with both Windows and Linux simultaneously; its macOS compatibility path requires enabling `UAC_SUPPORT_MACOS`. That option is disabled in this profile. The component documentation lists up to eight speaker channels and four microphone channels, but those component limits do not establish that any given profile fits the ESP32-S3 full-speed bus. Microsoft's in-box USB Audio 2.0 class driver is documented for Windows 10 version 1703 and later, with a documented shared-mode limitation above eight channels. That class driver does not prove this descriptor enumerates on a given host and does not imply ASIO support. **Inference:** if support for older Windows hosts becomes a requirement, a separate UAC1 specimen may be useful because the documented UAC2 inbox driver begins at Windows 10 version 1703; this does not establish universal UAC1 compatibility. The UAC1 comparison, older Windows hosts, macOS, Linux and OS-specific mixing remain outside this specimen's measurements.

Primary references: [Espressif USB Audio component 1.3.2](https://components.espressif.com/components/espressif/usb_device_uac/versions/1.3.2), [pinned component README](https://github.com/espressif/esp-iot-solution/blob/58c2f852125cb1606c2137fc9b697efc3ce1c3d0/components/usb/usb_device_uac/README.md), [pinned component Kconfig](https://github.com/espressif/esp-iot-solution/blob/58c2f852125cb1606c2137fc9b697efc3ce1c3d0/components/usb/usb_device_uac/Kconfig.uac), [upstream TinyUSB 0.19.0](https://github.com/hathach/tinyusb/tree/0.19.0), [ESP-IDF v5.5.6 USB device guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/peripherals/usb_device.html), [Microsoft USB Audio 2.0 driver documentation](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/usb-2-0-audio-drivers), [Microsoft `IAudioClient::IsFormatSupported` semantics](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudioclient-isformatsupported), [NAudio WASAPI player](https://github.com/naudio/NAudio/blob/main/Docs/WasapiPlayer.md), and [NAudio WASAPI recorder](https://github.com/naudio/NAudio/blob/main/Docs/WasapiRecorder.md).
