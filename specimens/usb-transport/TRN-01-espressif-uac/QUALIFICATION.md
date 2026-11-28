# TRN-01 qualification record

**Record date:** 2026-11-28

**Disposition:** Draft/HOLD — Windows UAC enumeration and short duplex operation are demonstrated; exact integrity and sustained operation are not accepted.

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)

**Candidate PR:** [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23)

This record distinguishes compiled evidence, Windows observations, local software tests and physical audio measurements. Board A currently runs the baseline UAC2 image. Windows created playback and recording endpoints and opened both at stereo PCM16/48 kHz through exclusive WASAPI without a vendor audio driver. Short full-duplex trials were run. One had many sample mismatches, one matched only part of the required interval, and a 180-second trial failed exact comparison. The device is not qualified for sustained identity processing.

## Target and exact dependencies

- ESP32-S3, native USB full-speed, UAC2, stereo PCM16 at 48,000 Hz.
- ESP-IDF `v5.5.6`, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`.
- Espressif `usb_device_uac` `1.3.2`, TinyUSB `0.19.0~3`, `cmake_utilities` `1.4.1`; see [dependencies.lock](firmware/dependencies.lock).
- Xtensa compiler `14.2.0_20260121`, Python `3.12.10`, esptool `4.14.0`.
- Windows tool: .NET SDK `10.0.402`, NAudio `3.3.0`, HidSharp `2.6.4`, locked in `packages.lock.json`.

The baseline application SHA-256 is `d1a162aff130f487f2b4e3137efa8c428b604c35306bd9d1c8b9307ff812e055`. The Board A install receipt identifies its original install source as `ad7c26e7a21f8096bbcadaf35429a76238a30ce4`; the current source revision `255fb9cfd3fa83ea79cf3f5d348e3499a824b445` rebuilds the same application image. Application, bootloader and partition-table binaries are in [evidence/artifacts](evidence/artifacts), and the current local profile records are [build-receipt.json](evidence/build-receipt.json) and [mic-1ms-build.json](evidence/mic-1ms-build.json). The `mic-1ms` profile is a separate cadence experiment and is not installed or accepted. Build hashes are exact artifact identities; do not assume ESP-IDF bootloader hashes remain identical across independent build times.

## Descriptor and Windows enumeration evidence

The [descriptor evidence](evidence/descriptor-evidence.json) is extracted from the compiled ELF. It is not a USB wire capture. The compiled configuration is 261 bytes with four interfaces, a UAC2 clock, playback and capture terminals, alternate settings, explicit playback feedback, and an optional HID diagnostic interface:

| Endpoint | Function | Compiled maximum packet size |
| --- | --- | ---: |
| `0x01` OUT | Host playback to device | 196 bytes per USB frame |
| `0x81` IN | Explicit playback feedback | 4 bytes per USB frame |
| `0x82` IN | Device capture to host | 196 bytes per USB frame |
| `0x83` IN | Optional HID diagnostics | 64 bytes per USB frame |

Stereo PCM16 payload is 192 bytes per millisecond in each direction; 196 bytes leaves room for one extra stereo frame. Windows exposed render and capture endpoints, and exclusive WASAPI accepted the exact PCM16 stereo/48 kHz format. The render, capture and HID interfaces had the same Windows PnP `ContainerId`. That is endpoint grouping evidence, not proof from an independently captured USB parent chain. The redacted [Windows enumeration receipt](evidence/physical/windows-enumeration.json) records this boundary. No USBPcap/USBView trace is available, and no USB capture driver was installed.

The observed audio endpoints belong to the ESP32-S3 native USB connection. The device also had a separate USB-UART/Serial-JTAG path before UAC startup; those paths are not interchangeable. During UAC operation, Board A's previously observed Serial/JTAG COM port disappeared. Espressif documents that USB-OTG and USB Serial/JTAG share the internal S3 PHY and that TinyUSB selects the PHY at runtime. No `USB_PHY_SEL` or other eFuse was changed. References: [Espressif USB PHY overview](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_phy.html), [USB-OTG download guide](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_otg.html), and [ESP-IDF USB-OTG console limitations](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-otg-console.html).

## Boards, private backup and recovery

Board A was identified as ESP32-S3 QFN56 revision 0.2 with XMC 4 MiB flash and 2 MiB PSRAM detected in pre-write inspection. Read-only security inspection found secure boot and flash encryption disabled and ROM recovery enabled. The original 4 MiB flash was backed up privately and its size and SHA-256 verified. The standard ESP-IDF bootloader, partition table and baseline application were installed to Board A; flash readback matched all three images. See [the historical baseline install receipt](evidence/hardware/board-a-install.json). The mission has written no eFuses. Board B remains reserved and untouched.

The live UAC application currently owns the native PHY, so do not assume the historical COM22 assignment remains present. To install another profile, use Board A's BOOT/RESET controls to enter ROM download mode, then identify the newly enumerated native Serial/JTAG COM port. The identity helper performs read-only chip and flash checks and stores the Board A chip MAC only in a private file outside the repository. The installer compares that private allowlist before any write, requires the pinned clean IDF checkout and committed matching profile receipts, takes and hashes a fresh full-flash backup, checks read-only security state, writes the standard images, and verifies exact readback. It fails closed if the selected chip is not the recorded Board A.

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
$private = Join-Path $env:LOCALAPPDATA 'USB-UAC-001R\private\2026-11-28'
$identity = Join-Path $private 'board-a-identity.json'
$backup = Join-Path $private 'flash-backups'
$romPort = 'COMxx'  # substitute the port observed after Board A enters ROM download mode
.\identify-board-a.ps1 -Port $romPort -BoardIdentityFile $identity
.\flash.ps1 -Port $romPort -Profile mic-1ms -BoardIdentityFile $identity -BackupDirectory $backup
```

To recover original Board A contents, enter ROM download mode on Board A, then use the same private identity allowlist and the guarded restore helper. It validates the private pre-write image and receipt, rechecks chip/flash/security state read-only, saves the current 4 MiB state privately, restores the original full image at offset `0x0`, and verifies a full 4 MiB readback hash.

```powershell
$original = Join-Path $private 'Board-A-COM22-prewrite-fullflash.bin'
$originalReceipt = Join-Path $private 'Board-A-prewrite-receipt.json'
$recovery = Join-Path $private 'recovery'
.\restore-board-a.ps1 -Port $romPort -BoardIdentityFile $identity `
    -BackupImage $original -BackupReceiptFile $originalReceipt `
    -RecoveryBackupDirectory $recovery
```

The backup path and hash remain private. Do not choose a port by number alone. No operation in this mission disables ROM recovery, enables secure boot/encryption, or writes eFuses.

## Windows evaluator and physical trials

The [Windows evaluator](../../../tools/windows-uac-control/README.md) explicitly selects render, capture and optional HID interfaces. It checks negotiated format, endpoint association, fresh control acknowledgements, host capture positions and raw PCM. Exclusive event capture initializes WASAPI with the required nonzero periodicity, resets the HID counter baseline near stream start, and drains queued capture packets after playback stops. Sample comparison uses a fixed source-to-capture position after one initial correlation anchor, so later blocks cannot be independently realigned to conceal sample slips. The evaluator requires coverage of the entire active deterministic signal interval before returning an exact-identity PASS. HID timing is INCONCLUSIVE when status sequence or phase coverage is incomplete; event-wait timeouts alone do not prove audio loss.

Trials used conservative deterministic stereo PCM, exclusive-mode PCM16/48 kHz in both directions, requested 40 ms WASAPI buffers, and identity routing. No host monitoring was enabled. The 40 ms setting is a requested host buffer duration, not measured roundtrip latency.

| Trial | Current disposition | Result |
| --- | --- | --- |
| [Exclusive event, 8 s, evaluator v2 short trial](evidence/physical/exclusive-event-40ms-8s-fail/qualification-record.json) | **FAIL** | 529,951 mismatched scalar samples, maximum absolute difference 13,095 LSB, zero WASAPI device-position gaps/overlaps. The old evaluator attributed 48 underflow frames to steady state, but its armed baseline preceded WASAPI setup; the PCM mismatch is valid, the exact counter phase is not relied on. |
| [Exclusive event, 8 s, repeat 2](evidence/physical/exclusive-event-40ms-8s-partial-exact/qualification-record.json) | **INCONCLUSIVE** | 715,274 compared samples matched exactly, but only 357,637 of 360,000 required active frames (7.4508 of 7.5 s) were compared. The remaining 2,363 source frames (49.2 ms) were unverified, so the prior evaluator's PASS is not a qualification PASS. |
| [Exclusive event, 180 s, earlier evaluator](evidence/physical/exclusive-event-40ms-180s-fail/qualification-record.json) | **FAIL** | Strict sample comparison found 23,113 mismatched scalar samples and two unaligned capture blocks; only 8,609,797 active frames were compared where 8,611,200 were required. WASAPI position gaps and overlaps were zero. The prior counter phase attribution has the same baseline limitation. |

Each trial's raw source/capture PCM, gzip-compressed callback-position metadata and redacted structured result are retained under [evidence/physical](evidence/physical). Decompress `capture-blocks.json.gz` to recover the exact callback metadata bytes. The private original result files, endpoint identifiers and machine paths are not published. The 180-second exact comparison's reported host-side estimate was 71.15 ms. The short trial estimates were 69.02 ms and 69.47 ms. These estimates combine Windows audio-clock position, host polling and capture packet QPC timestamps; they are not calibrated hardware measurements and do not isolate USB frame, firmware block, host engine or endpoint buffering latency.

The failure has not been reduced to clock drift. A 48-frame shortage is consistent with the 10 ms capture task requesting 480 frames when only 432 are visible in the playback ring; the remainder is zero-filled. That explains the observed sample discontinuity but does not establish why the ring was short. A late USB OUT callback, task phase or relative rate mismatch remain hypotheses. Espressif/TinyUSB playback FIFO-count feedback regulates the OUT FIFO; it does not discipline the application loopback ring. The component's capture path has separate IN FIFO scheduling and is not yet instrumented for packet-size/depth analysis. No physical clock-drift estimate is accepted.

## Capture-cadence experiment

The baseline capture producer requests 480 frames every 10 ms. The `mic-1ms` profile requests 48 frames every 1 ms. Both profiles retain a 22-max-packet IN FIFO (4,312 bytes), so this A/B changes producer cadence without shrinking the host-facing FIFO. The half-FIFO prefill remains about 11.2 ms; this profile is not a 1 ms endpoint-buffer or low-latency configuration. Its purpose is to test whether shorter ring-read batches remove the observed underflow.

Build it with `cmd /d /c build.cmd mic-1ms`. Its separate app, bootloader, partition table, effective `sdkconfig` hash and compiled descriptor receipt are recorded in [mic-1ms-build.json](evidence/mic-1ms-build.json) and [mic-1ms-descriptor-evidence.json](evidence/mic-1ms-descriptor-evidence.json). It must be physically installed and tested at matched host settings before any benefit is claimed.

## Acceptance gates

| Gate | State | Evidence / remaining work |
| --- | --- | --- |
| Pinned baseline firmware build | PASS local | Baseline and mic-1ms profiles rebuilt from source `255fb9cfd3fa83ea79cf3f5d348e3499a824b445`; profile receipts identify exact artifacts and Kconfig. Hosted workflow must pass on the published revision. |
| Numerical identity and buffering tests | PASS in prior hosted run; current hosted rerun pending | Native tests include exhaustive PCM16 identity, frame-aligned ring behavior, randomized chunks, concurrency, saturation and lifecycle checks. Local WSL lacked CMake; the workflow runs CTest on Ubuntu. |
| Descriptor validation | PASS for compiled baseline and mic-1ms | ELF extraction is not on-wire evidence. |
| Windows utility build and offline tests | PASS local | Release build: 0 warnings, 0 errors. Offline negative suite PASS, including frame loss/insertion, wrong selection, stale/unapplied control, sparse timing, incomplete active tail and event-timeout semantics. Hosted rerun pending. |
| Physical Windows UAC enumeration | PASS | Windows render/capture endpoints were observed and opened through WASAPI at exact PCM16 stereo/48 kHz; matching PnP container grouping with optional HID. No wire capture. |
| Stereo playback | PASS, short exclusive stream | Host stream opened and played deterministic signal; longer continuity not accepted. |
| Stereo capture | PASS, short exclusive stream | Device capture endpoint opened and returned PCM. Internal generator-only capture remains NOT-RUN. |
| Simultaneous duplex | PASS for short runs | Both selected WASAPI streams operated simultaneously. Sustained quality is not accepted. |
| Exact digital identity | FAIL / INCONCLUSIVE | One short run mismatched, one compared interval was exact but incomplete; 180 s run failed. |
| Sustained streaming | FAIL | The 180 s trial contained sample mismatches. Repeat after the 1 ms cadence experiment. |
| Stream stop/restart, suspend/resume and reconnect recovery | NOT-RUN | Exercise after the cadence profile is physically tested. |
| Useful onboard DSP effect | NOT-RUN | No delay, shaper or filter has been demonstrated. |
| Internally generated instrument | NOT-RUN | Firmware deterministic generation exists; generator-only host capture and instrument demonstration remain outstanding. |
| DAW routing / native ASIO | NOT-RUN / NOT-CLAIMED | Test ordinary endpoint routing in an available DAW. UAC enumeration does not imply ASIO. |
| Wireless expansion | OPTIONAL / NOT-RUN | Board B remains untouched and reserved. |

The current blocker for the next physical A/B is manual ROM-mode entry on Board A because its UAC firmware owns the native PHY. The source, guarded install path and read-only identification helper are prepared. Keep PR #23 Draft/HOLD; do not merge automatically.
