# TRN-01 — Espressif UAC2 stereo duplex

**Issue:** USB-TRANSPORT-001 (#1)

**Candidate:** TRN-01, pinned Espressif USB Audio Class component

**State:** Firmware is build-qualified from source commit `8bf823d8479631e30f43f8282ef289e06f68f7cf`; the Windows utility has passed locked restore, Release build and offline self-check in this delivery branch. Firmware has not been installed or executed; all on-device USB, host-streaming, integrity, latency and recovery gates remain NOT-RUN. See [qualification record](QUALIFICATION.md).

This is a native ESP32-S3 USB Audio Class 2.0 specimen using the Espressif `usb_device_uac` component and its bundled TinyUSB integration. It begins with fixed 48 kHz stereo PCM16 playback and recording, deterministic internally generated PCM, host-to-device receive/sink counters, simultaneous duplex, digital identity loopback, and gain, mute and channel-routing controls. It has no ADC or DAC. The vendor HID interface carries controls and counters; PCM remains on UAC endpoints. There is no serial PCM transport, network path, radio stack, or ASIO claim.

## Qualification gates

| Gate | State | Evidence boundary |
| --- | --- | --- |
| Source implementation | IMPLEMENTED | Source and exact dependency lock are in `firmware/`. |
| Firmware build | PASS | ESP-IDF 5.5.6; app image and SHA-256 are in the qualification record. |
| Compiled descriptor validation | PASS | Exact device, configuration and HID report bytes are extracted from the ELF; no on-wire capture exists. |
| Windows utility build / offline self-check | PASS | .NET 10.0.402, NAudio 3.3.0, HidSharp 2.6.4. |
| Windows host inventory | PASS, pre-install only | Two Realtek render endpoints, no active capture endpoint, no UAC or TRN-01 HID endpoints. |
| Windows UAC enumeration / WASAPI | NOT-RUN | The host has no running TRN-01 device. |
| Device execution / digital integrity / latency / drift / soak | NOT-RUN | Both verified boards have blank flash. Persistent install requires bootloader and partition-table writes. |
| DAW and ASIO | NOT-RUN | UAC enumeration does not imply ASIO support. |

Status and remaining gates are machine-readable in [qualification.json](evidence/qualification.json). Do not treat a build or generated descriptor dump as on-wire or physical evidence.

## Exact implementation profile

- USB Audio Class 2.0 function with one playback stream and one recording stream.
- USB OUT endpoint `0x01`: host playback to S3.
- USB IN endpoint `0x82`: S3 recording to host.
- Explicit asynchronous playback feedback endpoint `0x81`.
- Alternate settings 0 (zero bandwidth) and 1 (active) on both audio streaming interfaces.
- HID control/status interface 3, input endpoint `0x83`; HID output report is sent over the control pipe.
- Fixed clock source advertises only 48,000 Hz. Clock `GET_CUR`, `GET_RANGE`, and same-rate `SET_CUR` are serviced by the pinned component.
- Stereo channel configuration is Front Left + Front Right. Speaker feature unit exposes master mute and master volume only; the component callback has no channel argument. No unsupported microphone feature unit is advertised.
- Full-speed packets are sized for one extra audio sample frame: 196 bytes maximum for each 48 kHz stereo PCM16 data endpoint. Nominal payload is 192 bytes per USB frame per direction. These are descriptor and arithmetic values, not measured transfer results.
- The component uses FIFO-count explicit feedback on asynchronous playback. Its configured task intervals are initially 10 ms; host/device start-up buffering and end-to-end latency require physical measurement.

The locally adapted descriptor header is derived from the pinned Espressif/TinyUSB UAC descriptor source. It corrects the stereo channel map and removes microphone feature controls that the component does not service. See [descriptor notes](evidence/DESCRIPTORS.md) and the source-embedded MIT license.

## Toolchain and dependencies

- ESP-IDF `v5.5.6`, source commit `880a203ae603d08a94d06aa01e0d6761958e5e9`.
- Espressif `usb_device_uac` `1.3.2`, component content hash `68911d8cf5412a6620bcfe846ab97fdaecaa0718e31dbdbef87fa9e0b6fb5e26`.
- Espressif TinyUSB `0.19.0~3`, component content hash `a40b7f67df6ac254a4afd96c6401cc56f2059ae747d6d7e66b568bca53ad0edc`.
- Espressif `cmake_utilities` `1.4.1`, component content hash `afc935d5a93cda71ce3223b817de128d07484439d585e6fe613bde820e17f36a`.
- Upstream source identities recorded by the registry manifests: `esp-iot-solution` `58c2f852125cb1606c2137fc9b697efc3ce1c3d0`; Espressif TinyUSB fork `ab4a1817907ed865b10a712b5e03e5e0a9902df5`; upstream TinyUSB v0.19.0 `331c263400dd5ccf77264cab1fa6bbd9f374b44e`.
- Toolchain: `xtensa-esp-elf-gcc 14.2.0_20260121`; Python `3.12.10`; esptool `4.14.0`.
- Firmware app version: `1.0.0` (`firmware/version.txt`; source revision is recorded separately in the build receipts).
- Windows tool: .NET SDK `10.0.402`, NAudio `3.3.0`, HidSharp `2.6.4` (exact package lock in `tools/windows-uac-control/`).

`firmware/dependencies.lock` pins ESP-IDF component-manager inputs. Run `firmware\build.cmd` from PowerShell or Command Prompt with the pinned ESP-IDF v5.5.6 environment installed. The built app is included at [trn01-uac2-48k-stereo-pcm16.bin](evidence/artifacts/trn01-uac2-48k-stereo-pcm16.bin); its receipt names the exact source, ELF, bootloader and partition-table hashes.

## Board and USB path evidence

Windows currently reports COM22 and COM23 as `USB Serial Device` children at VID:PID `303A:1001`, with a corresponding `USB JTAG/serial debug unit` interface for each. These are ESP32-S3 native USB Serial/JTAG interfaces, not CP210x/CH34x USB-UART bridges. The native USB-OTG controller uses GPIO19/20 and shares the internal PHY with USB Serial/JTAG; the UAC component switches that PHY at runtime. Serial/JTAG is therefore unavailable while the UAC device owns the PHY. The exact devboard SKU, silkscreen connector name and physical D+/D− route have not been identified on the board itself; successful UAC enumeration over the selected cable remains the physical confirmation gate. See Espressif's [ESP32-S3 USB Serial/JTAG documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-serial-jtag-console.html) and [USB device/OTG documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/peripherals/usb_device.html).

Verified 4 MiB reads for both boards are blank (`FF` throughout); COM22's baseline image SHA-256 is `0dc8e79f4bbd9837d8f17e9e6050eed696530921d1fd215ab24a59458215decc`. The read files are private and are not in this repository. A persistent first install must program the normal ESP-IDF bootloader, partition table and app. The user authorized firmware writes but also explicitly prohibited boot-configuration changes. No flash write has been made; [flash.ps1](firmware/flash.ps1) requires a separate explicit switch for bootloader and partition-table writes, restricts selection to COM22/COM23, and takes a fresh private full-flash backup before invoking `idf.py flash`.

No eFuse write, boot-configuration write, driver install, or wiring change has occurred. The ROM downloader remains available through the native USB Serial/JTAG connection after reset. The full-flash read and its hash receipt are the recovery baseline; the recorded image contains only erased bytes. The install and recovery steps are in [QUALIFICATION.md](QUALIFICATION.md).

## Windows capture and controls

See [Windows utility README](../../../tools/windows-uac-control/README.md). `list` and `probe` have run on Windows 11 Pro build 26300 before UAC installation. At that time the host had two active Realtek render endpoints, no active capture endpoint and no TRN-01 HID interface. This is a host inventory baseline only. `run` and `stress` are prepared but have not been run against a TRN-01 device.

## Limitations and next work

The component is fixed to one sample rate and its pinned README says one build cannot be compatible with Windows and Linux simultaneously. Its macOS option can change compatibility and remains disabled. UAC2 on ESP32-S3 is still full-speed USB. `probe` reports whether WASAPI accepts the exact client format in shared mode, any closest format, and exact exclusive support. The Windows Audio Engine can still mix or process shared-mode streams. DAW routing, channel labels, suspend/resume, reconnect, host synchronization, clock drift, Windows exclusive buffering, and sustained audio are not yet qualified. Multichannel, 44.1 kHz, 96 kHz, packed-24, MIDI and independent virtual buses are out of scope until the initial profile passes.
