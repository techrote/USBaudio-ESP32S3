# TRN-01 — Espressif UAC2 stereo duplex

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)
**Candidate:** TRN-01, pinned Espressif USB Audio Class component
**Source:** `a3b718687f3079a06f56c3a5c8a7dfac58f16169`
**Disposition:** Draft/HOLD. Firmware builds and the compiled descriptors validate. Board A has not yet been programmed with this candidate; physical UAC operation is NOT-RUN.

TRN-01 is a native USB Audio Class 2.0 ESP32-S3 specimen for fixed 48 kHz stereo PCM16 playback and capture. It routes host playback through an internal digital frame ring or returns deterministic generated PCM. The baseline needs no ADC, DAC, external codec, custom driver, serial PCM path or network connection. Vendor HID is an optional control/diagnostic interface; ordinary UAC streaming does not depend on running the host utility.

## Current qualification state

| Gate | State | Evidence boundary |
| --- | --- | --- |
| Source implementation | IMPLEMENTED | Fixed-rate UAC2 profile, bounded DSP controls, deterministic generator, identity ring and stream lifecycle. |
| Pinned firmware build | PASS | ESP-IDF 5.5.6 build; local clean rebuild reproduced the same app image hash. |
| Compiled descriptor validation | PASS | Exact descriptor arrays extracted from the ELF and checked; no on-wire capture. |
| Numerical and ring regression suite | IMPLEMENTED; CI PENDING | Exhaustive PCM16 identity and randomized/concurrent SPSC tests are present. Local Windows host lacks `pthread.h`; hosted CI is the execution gate. |
| Windows utility | PASS, software-only | Locked .NET Release build and offline positive/negative self-check pass without opening hardware. |
| Board A install | AUTHORIZED; NOT-RUN | Board A has been reidentified and privately backed up; no firmware write has occurred yet. |
| Windows UAC enumeration / WASAPI | NOT-RUN | No target UAC endpoint or on-wire descriptor evidence yet. |
| Duplex integrity, latency, drift, soak and recovery | NOT-RUN | No physical capture or streaming measurements yet. |
| DSP / instrument demonstration | NOT-RUN | Defer until the standalone transport baseline passes its physical integrity gates. |
| DAW / ASIO | NOT-RUN | UAC enumeration does not imply ASIO support. |

The machine-readable status is in [qualification.json](evidence/qualification.json), build hashes in [build-receipt.json](evidence/build-receipt.json), and ELF descriptor bytes/checks in [descriptor-evidence.json](evidence/descriptor-evidence.json). Build evidence is not physical qualification.

## USB profile

- UAC2, native ESP32-S3 USB full-speed, fixed 48,000 Hz stereo PCM16.
- Host playback enters device OUT endpoint `0x01`; device recording leaves through IN endpoint `0x82`.
- Playback has an explicit isochronous feedback IN endpoint `0x81`.
- Audio streaming alternate settings 0 and 1 represent zero and active bandwidth.
- The 261-byte configuration advertises four interfaces: AudioControl, playback, recording and vendor HID.
- Stereo channels are Front Left and Front Right. The speaker feature unit offers master mute and volume; no unsupported microphone feature controls are advertised.
- Each audio endpoint allows 196 bytes per full-speed USB frame; nominal 48 kHz stereo PCM16 payload is 192 bytes/ms per direction. These are descriptor/arithmetic limits, not measured transport throughput.
- The internal SPSC ring stores 1,024 complete stereo frames (21.33 ms, 8 KiB of PCM plus frame epochs). It never admits a partial stereo frame.

The audio core implements exact PCM16 identity at Q16.16 unity, symmetric round-to-nearest and saturation for non-unity gain, mute, channel swap, left/right duplication and mono averaging. Lifecycle generations invalidate stale ring data across stream changes, suspend/resume, disconnect and mode changes. The deterministic generator restarts from a known seed when its epoch changes.

The pinned component is Espressif `usb_device_uac` 1.3.2 with Espressif TinyUSB `0.19.0~3`. Version-checked patches add alternate-setting and bus-lifecycle notifications, invalidate capture blocks across lifecycle changes, prevent a producer from overwriting an unconsumed capture block, and deliver playback synchronously from TinyUSB task context to the bounded application ring. The last change removes the component's overwrite-prone single-slot playback handoff. These changes remain subject to physical streaming and scheduling measurement.

The capture producer interval is initially 10 ms. Startup buffering, host buffering, callback scheduling and actual roundtrip latency are separate quantities and remain unmeasured. Feedback is FIFO-count based; physical clock drift and host synchronization remain qualification work.

## Pinned build and artifacts

- ESP-IDF `v5.5.6`, source commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`.
- `usb_device_uac` `1.3.2`; Espressif TinyUSB `0.19.0~3`; `cmake_utilities` `1.4.1`. Exact component identities and content hashes are in `firmware/dependencies.lock`.
- Compiler `xtensa-esp-elf-gcc 14.2.0_20260121`, Python `3.12.10`, esptool `4.14.0`.
- `CONFIG_APP_COMPILE_TIME_DATE` is disabled so identical source/configuration builds do not embed different dates.

Build from Windows with the pinned ESP-IDF installation:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
cmd /d /c build.cmd
```

The checked application, bootloader and partition-table binaries are in [evidence/artifacts](evidence/artifacts). Their offsets, sizes and SHA-256 values are in [build-receipt.json](evidence/build-receipt.json). The app image is 241,936 bytes and leaves 806,640 bytes in the 1 MiB application partition. The ELF stays as a generated build output and its hash is recorded in the receipt.

## Board allocation and approved install

Fresh pre-write inspection identifies COM22 and COM23 as ESP32-S3 native USB Serial/JTAG interfaces (`VID:PID 303A:1001`), not USB-UART bridge interfaces. Board A is COM22. Its 4 MiB XMC flash contains a prior ESP-IDF 4.4.7 `arduino-lib-builder` app, contrary to an older report that it was erased. A complete 4 MiB pre-write backup was verified and remains private. Board B / COM23 is reserved and has not been programmed.

The owner explicitly authorized ordinary ESP-IDF bootloader, partition-table and application writes to Board A, with read-only eFuse/security inspection and a private pre-write backup. The prepared script is limited to COM22. It rechecks the USB device, chip/flash identity, recovery/security state and the committed artifact hashes; takes a fresh full-flash backup; writes the standard ESP-IDF images at `0x0000`, `0x8000` and `0x10000`; then reads back and compares each image hash. It does not burn eFuses or alter secure-boot, flash-encryption or ROM-download settings.

After the source, artifact and receipt commits are present and the hosted checks pass, install Board A using a private backup directory outside the repository:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
$backup = Join-Path $env:LOCALAPPDATA 'USB-UAC-001R\private\2026-11-28'
.\flash.ps1 -Port COM22 -BackupDirectory $backup
```

The installation script publishes only the image hashes and readback result in `evidence/hardware/board-a-install.json`; private flash data, logs, device serials and MAC addresses remain outside the repository. The flash and ROM recovery procedure is documented in [QUALIFICATION.md](QUALIFICATION.md).

ESP32-S3 USB-OTG and USB Serial/JTAG share the internal PHY. While mounted UAC owns that PHY, the Serial/JTAG interface disappears; after reset the ROM downloader remains available. The board's connector trace/label and successful UAC path still require physical confirmation. See Espressif's [ESP32-S3 USB device guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/peripherals/usb_device.html) and [USB Serial/JTAG guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-serial-jtag-console.html).

## Windows evaluation

The [Windows utility](../../../tools/windows-uac-control/README.md) uses explicit WASAPI render/capture endpoint IDs and optional HID selection. It reports device association as TRUE/FALSE/UNKNOWN using Windows Container ID; this groups functions but is not independent USB-parent proof. The utility retains raw playback and capture PCM, validates format/length/channel order, checks fresh control acknowledgements, reports startup and steady-state counter intervals separately, and distinguishes host timestamp estimates from measured device latency.

The offline self-check covers deterministic source output, sample correlation and exact equality plus rejection of bad PCM, channel swaps, silence, truncation, inserted/dropped/duplicated frames, incorrect endpoint selection and failed/stale/unavailable control. This is software-only evidence. Target endpoint enumeration, shared/exclusive WASAPI behavior, Windows mixing/conversion, DAW routing and hardware send/return remain NOT-RUN. Do not infer ASIO support from UAC enumeration.

The component's pinned documentation notes platform compatibility constraints: a single build cannot claim universal Windows/Linux support. This specimen currently targets Windows qualification; other host platforms remain untested. Multichannel, 44.1/96 kHz, packed-24, MIDI, multiple virtual buses, DSP effects, synthesis and wireless experiments remain outside the qualified initial profile.
