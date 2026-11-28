# TRN-01 — Espressif UAC2 stereo duplex

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)
**Candidate:** TRN-01, pinned Espressif USB Audio Class component
**Source:** see the exact source commit in the build and physical evidence receipts.
**Disposition:** Draft/HOLD. Board A has the earlier baseline app installed and physically enumerates as UAC, but exact identity is intermittent and sustained integrity fails. A USB-IN-paced correction now builds locally; physical qualification is pending.

TRN-01 is a native USB Audio Class 2.0 ESP32-S3 specimen for fixed 48 kHz stereo PCM16 playback and capture. It routes host playback through an internal digital frame ring or returns deterministic generated PCM. The baseline needs no ADC, DAC, external codec, custom driver, serial PCM path or network connection. Vendor HID is an optional control/diagnostic interface; ordinary UAC streaming does not depend on running the host utility.

## Current qualification state

| Gate | State | Evidence boundary |
| --- | --- | --- |
| Source implementation | IMPLEMENTED | Fixed-rate UAC2 profile, bounded DSP controls, deterministic generator, identity ring and stream lifecycle. |
| Pinned firmware build | PASS locally | USB-IN-paced baseline and mic-1ms profiles build from source b8d61347f5cad935a3361f78d8d52ae3d4c362a2; hosted runs are pending. |
| Compiled descriptor validation | PASS | Exact descriptor arrays extracted from the ELF and checked; no on-wire capture. |
| Numerical and ring regression suite | PASS, hosted previously | Exhaustive PCM16 identity and randomized/concurrent SPSC/lifecycle tests passed hosted CTest; the new component-patch regression passes locally. |
| Windows utility | PASS locally; hosted update pending | Locked .NET Release build and strict offline positive/negative self-check pass. |
| Board A install | PASS, earlier baseline | Original flash backup is private; latest earlier baseline, bootloader and partition table were read back and hash-verified. The USB-IN-paced image is built but not installed. |
| Windows UAC enumeration | PASS | Render/capture endpoints opened at exact PCM16 stereo/48 kHz; selected audio and HID functions share a PnP container. No USB wire trace. |
| Simultaneous duplex | PASS, short only | Both exclusive WASAPI directions ran together in short tests. |
| Exact identity and sustained integrity | FAIL / INCONCLUSIVE | One short run mismatched 529,951 samples; an exact short comparison covered 7.4508 s of the required 7.5 s and is now INCONCLUSIVE; a prior 180 s trial failed exact comparison. |
| mic-1ms earlier build | FAIL, three trials | 8 s and two 12 s strict exclusive trials failed; callback-rate snapshots showed a temporary fall to about 24,000 frames/s during the longer runs. |
| Lifecycle, DSP and instrument demonstration | NOT-RUN | Continue after stable transport is established. Firmware PRBS generation exists but generator-only capture is untested. |
| DAW / ASIO | NOT-RUN / NOT-CLAIMED | UAC enumeration does not imply ASIO support. |

The current measured gates and limitations are in [QUALIFICATION.md](QUALIFICATION.md) and [qualification.json](evidence/qualification.json). Build hashes are in [build-receipt.json](evidence/build-receipt.json), and ELF descriptor bytes/checks in [descriptor-evidence.json](evidence/descriptor-evidence.json). The mic-1ms profile is a separate cadence experiment. An earlier build was installed for three strict trials and failed; the latest event-paced image remains uninstalled.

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

The pinned component is Espressif usb_device_uac 1.3.2 with Espressif TinyUSB 0.19.0~3. Version-checked patches add alternate-setting and bus-lifecycle notifications, invalidate capture blocks across lifecycle changes, prevent overwrite of unconsumed blocks, deliver playback synchronously from TinyUSB task context, and wake capture production after the previous block is admitted to the IN FIFO. The event-paced producer replaces vTaskDelayUntil pacing for published blocks; continuity benefit remains subject to physical measurement.

ESP32-S3 USB-OTG and USB Serial/JTAG share the internal PHY. The observed native USB-C port exposes UAC and HID while the TinyUSB firmware owns that PHY; the Serial/JTAG COM interface disappears during the audio application. Espressif documents that TinyUSB switches the internal PHY connection at runtime and that Serial/JTAG download requires manually entering ROM download mode in that state. This mission has not burned `USB_PHY_SEL` or any other eFuse. See Espressif's [USB PHY overview](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_phy.html), [ESP32-S3 USB-OTG guide](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_otg.html) and [ESP-IDF USB-OTG console limitations](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-otg-console.html).

The baseline requests 480 frames per 10 ms; the mic-1ms comparison requests 48 frames per 1 ms. Both retain the same 22-packet, 4,312-byte IN FIFO. Its nominal half-FIFO prefill is about 11.2 ms, so the 1 ms setting is not a 1 ms endpoint-buffer configuration. Earlier mic-1ms physical trials failed. The USB-IN-paced correction is now built in both profiles, but has not been physically tested. TinyUSB's FIFO-count feedback regulates host playback OUT FIFO and does not discipline the application loopback ring. Host-side QPC estimates near 69.5 ms are not hardware or firmware latency measurements.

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

The initial capture producer callback batches 10 ms (480 stereo frames). The separate `mic-1ms` build profile is a cadence experiment that requests 48 frames per millisecond while preserving the same 22-max-packet (4,312-byte) TinyUSB IN FIFO cushion. It uses its own `sdkconfig.mic-1ms`, `build-mic-1ms` directory, image hashes and descriptor evidence:

```powershell
cmd /d /c build.cmd mic-1ms
```

This profile is an experiment, not the accepted baseline. Install it only after its exact build and descriptor receipts are committed, using `flash.ps1 -Profile mic-1ms`; the default install remains the baseline profile.

The checked application, bootloader and partition-table binaries are in [evidence/artifacts](evidence/artifacts). Their offsets, sizes and SHA-256 values are in [build-receipt.json](evidence/build-receipt.json). The event-paced baseline app is 241,776 bytes and leaves 806,800 bytes in the 1 MiB application partition. The ELF stays as a generated build output and its hash is recorded in the receipt. The hosted workflow builds both baseline and mic-1ms profiles and checks each effective Kconfig interval against the selected profile.

## Board allocation and approved install

Fresh pre-write inspection identified Board A on COM22 and Board B on COM23 as ESP32-S3 native USB Serial/JTAG interfaces (`VID:PID 303A:1001`), not USB-UART bridge interfaces. Board A's 4 MiB XMC flash contained a prior ESP-IDF 4.4.7 `arduino-lib-builder` app, contrary to an older report that it was erased. A complete 4 MiB pre-write backup was verified and remains private. Board B / COM23 is reserved and has not been programmed. With UAC active, Board A's Serial/JTAG COM port is now absent; COM numbers can be reassigned and are not sufficient board identity.

The owner explicitly authorized ordinary ESP-IDF bootloader, partition-table and application writes to Board A, with read-only eFuse/security inspection and a private pre-write backup. `identify-board-a.ps1` records the chip MAC privately after the owner selects Board A and puts it in ROM download mode. `flash.ps1` accepts an enumerated native USB Serial/JTAG COM port only after matching that private MAC allowlist, checking the ESP32-S3/flash/eFuse state and validating profile-specific receipts and artifacts. Each install gets a unique receipt, a fresh private full-flash backup, standard image writes at `0x0000`, `0x8000` and `0x10000`, and exact readback comparison. It does not burn eFuses or alter secure-boot, flash-encryption or ROM-download settings.

After the source, artifact and receipt commits are present, manually enter ROM download mode on Board A with its BOOT/RESET controls, then use private identity and backup files outside the repository:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
$private = Join-Path $env:LOCALAPPDATA 'USB-UAC-001R\private\2026-11-28'
$identity = Join-Path $private 'board-a-identity.json'
$backup = Join-Path $private 'flash-backups'
$romPort = 'COMxx'  # use the port observed after manually entering Board A ROM download mode
.\identify-board-a.ps1 -Port $romPort -BoardIdentityFile $identity
.\flash.ps1 -Port $romPort -Profile baseline -BoardIdentityFile $identity -BackupDirectory $backup
```

The installation script emits a unique `board-a-install-<profile>-<timestamp>.json` receipt with image hashes and readback results. Private flash data, logs, device serials and MAC addresses remain outside the repository. It compares the read-only chip MAC with the private Board A allowlist before writing. The flash and ROM recovery procedure is documented in [QUALIFICATION.md](QUALIFICATION.md).

ESP32-S3 USB-OTG and USB Serial/JTAG share the internal PHY. Windows UAC enumeration was observed on the connected native port; while mounted, UAC owns the PHY and Serial/JTAG disappears. Re-enter ROM download mode with BOOT/RESET before reflashing; the firmware does not expose a DFU updater. No `USB_PHY_SEL` or other eFuse was burned. See Espressif's [USB PHY overview](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_phy.html), [USB-OTG download guide](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_otg.html) and [USB Serial/JTAG guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-serial-jtag-console.html).

## Windows evaluation

The [Windows utility](../../../tools/windows-uac-control/README.md) uses explicit WASAPI render/capture endpoint IDs and optional HID selection. It reports device association as TRUE/FALSE/UNKNOWN using Windows Container ID; this groups functions but is not independent USB-parent proof. The utility retains raw playback and capture PCM, validates format/length/channel order, checks fresh control acknowledgements, reports startup and steady-state counter intervals separately, and labels QPC-derived host estimates as estimates. No calibrated hardware latency is claimed.

The offline self-check covers deterministic source output, sample correlation and exact equality plus rejection of bad PCM, channel swaps, silence, truncation, inserted/dropped/duplicated frames, hidden source-frame drops with continuous device positions, sparse HID samples, incorrect endpoint selection and failed/stale/unavailable control. Physical exclusive-mode duplex and exact 48 kHz formats have been exercised; shared-mode attribution, generator-only capture, DAW routing, lifecycle recovery and hardware send/return remain outstanding. Do not infer ASIO support from UAC enumeration.

The component's pinned documentation notes platform compatibility constraints: a single build cannot claim universal Windows/Linux support. This specimen currently targets Windows qualification; other host platforms remain untested. Multichannel, 44.1/96 kHz, packed-24, MIDI, multiple virtual buses, DSP effects, synthesis and wireless experiments remain outside the qualified initial profile.
