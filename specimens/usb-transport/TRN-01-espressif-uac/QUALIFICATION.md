# TRN-01 qualification record

**Record date:** 2026-11-28

**Disposition:** Draft/HOLD — Windows UAC enumeration and short duplex operation are demonstrated; exact integrity and sustained operation are not accepted. A USB-IN-paced capture firmware correction is built locally but has not yet been installed or physically qualified.

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)

**Candidate PR:** [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23)

This record distinguishes compiled evidence, Windows observations, local software tests and physical audio measurements. Board A currently runs the baseline UAC2 image. Windows created playback and recording endpoints and opened both at stereo PCM16/48 kHz through exclusive WASAPI without a vendor audio driver. Short full-duplex trials were run. One had many sample mismatches, one matched only part of the required interval, and a 180-second trial failed exact comparison. The device is not qualified for sustained identity processing.

## Target and exact dependencies

- ESP32-S3, native USB full-speed, UAC2, stereo PCM16 at 48,000 Hz.
- ESP-IDF `v5.5.6`, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`.
- Espressif `usb_device_uac` `1.3.2`, TinyUSB `0.19.0~3`, `cmake_utilities` `1.4.1`; see [dependencies.lock](firmware/dependencies.lock).
- Xtensa compiler `14.2.0_20260121`, Python `3.12.10`, esptool `4.14.0`.
- Windows tool: .NET SDK `10.0.402`, NAudio `3.3.0`, HidSharp `2.6.4`, locked in `packages.lock.json`.

The current USB-IN-paced baseline application SHA-256 is `4dc68059c51022695281f99672282c1421eddbebd36905ee100bb3477fbd7ff1`; the matched `mic-1ms` build is `690116c2bed1cd7339c8460ba580662927031f75209ab7d41684a870e7bee390`. Both were rebuilt locally with pinned ESP-IDF v5.5.6 from source `b8d61347f5cad935a3361f78d8d52ae3d4c362a2`; hosted CI is pending. Board A still has the previously readback-verified baseline image `d1a162aff130f487f2b4e3137efa8c428b604c35306bd9d1c8b9307ff812e055` until the new image is physically installed. Application, bootloader and partition-table binaries are in [evidence/artifacts](evidence/artifacts); profile receipts are [build-receipt.json](evidence/build-receipt.json) and [mic-1ms-build.json](evidence/mic-1ms-build.json). These identify exact artifacts; cross-host binary identity is not claimed.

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

Board A was identified as ESP32-S3 QFN56 revision 0.2 with XMC 4 MiB flash and 2 MiB PSRAM detected in pre-write inspection. Read-only security inspection found secure boot and flash encryption disabled and ROM recovery enabled. The original 4 MiB flash was backed up privately and its size and SHA-256 verified. The standard ESP-IDF bootloader, partition table and baseline application were installed and readback-verified on Board A; the latest pre-correction installation is [board-a-install-baseline-20261128-080255.json](evidence/hardware/board-a-install-baseline-20261128-080255.json). The new USB-IN-paced image is built but not installed. The mission has written no eFuses. Board B remains reserved and untouched.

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
| [mic-1ms, 8 s, exclusive event](evidence/physical/mic-1ms-exclusive-event-40ms-8s-fail/qualification-record.json) | **FAIL** | 2,112 mismatched scalar samples at the active-signal tail; the earlier interval matched exactly. |
| [mic-1ms, 12 s, exclusive event](evidence/physical/mic-1ms-exclusive-event-40ms-12s-fail/qualification-record.json) | **FAIL** | 304,806 mismatched scalar samples after the capture-source callback rate temporarily fell to about 24,000 frames/s and the playback ring filled. |
| [mic-1ms, 12 s, repeat](evidence/physical/mic-1ms-exclusive-event-40ms-12s-repeat-fail/qualification-record.json) | **FAIL** | 876,635 mismatched scalar samples; the callback-rate reduction recurred at a different time. |

Each trial's raw source/capture PCM, gzip-compressed callback-position metadata and redacted structured result are retained under [evidence/physical](evidence/physical). Decompress `capture-blocks.json.gz` to recover the exact callback metadata bytes. The private original result files, endpoint identifiers and machine paths are not published. The 180-second exact comparison's reported host-side estimate was 71.15 ms. The short trial estimates were 69.02 ms and 69.47 ms. These estimates combine Windows audio-clock position, host polling and capture packet QPC timestamps; they are not calibrated hardware measurements and do not isolate USB frame, firmware block, host engine or endpoint buffering latency.

The failure has not been reduced to clock drift. The 1 ms trials show that the capture-source callback itself can temporarily run at about half the requested average rate while USB capture is active; this is associated with the producer's fixed tick cadence and a staged block waiting for endpoint FIFO space. The data supports a scheduling hypothesis, not a complete root-cause proof. Espressif/TinyUSB playback FIFO-count feedback regulates the OUT FIFO; it does not discipline the application loopback ring. No physical clock-drift estimate is accepted.

## Capture-cadence experiment

The baseline capture producer requests 480 frames every 10 ms. The `mic-1ms` profile requests 48 frames every 1 ms. Both profiles retain a 22-max-packet IN FIFO (4,312 bytes), so this A/B changes producer cadence without shrinking the host-facing FIFO. The half-FIFO prefill remains about 11.2 ms; this profile is not a 1 ms endpoint-buffer or low-latency configuration.

The `mic-1ms` profile has been physically tested at matched host settings and failed in three runs. A new version-checked patch now wakes the capture producer only after TinyUSB admits its previous complete block to the IN FIFO; the producer no longer schedules successful blocks with `vTaskDelayUntil`. The retry timeout remains for empty or failed callbacks. This targets the observed scheduling behavior but is not yet physically tested. Both USB-IN-paced profiles pass the pinned local ESP-IDF build and compiled descriptor extraction; a host regression checks patch application and idempotence. The physical benefit remains unproven. Build the comparison profile with `cmd /d /c build.cmd mic-1ms`; its image and descriptor records are [mic-1ms-build.json](evidence/mic-1ms-build.json) and [mic-1ms-descriptor-evidence.json](evidence/mic-1ms-descriptor-evidence.json).

## Acceptance gates

| Gate | State | Evidence / remaining work |
| --- | --- | --- |
| Pinned baseline firmware build | PASS local | Baseline and mic-1ms profiles rebuilt from source `b8d61347f5cad935a3361f78d8d52ae3d4c362a2`; hosted workflow is pending. |
| Numerical identity and buffering tests | PASS in prior hosted run; current hosted rerun pending | Native tests include exhaustive PCM16 identity, frame-aligned ring behavior, randomized chunks, concurrency, saturation and lifecycle checks. Local WSL lacked CMake; the workflow runs CTest on Ubuntu. |
| Descriptor validation | PASS for compiled baseline and mic-1ms | ELF extraction is not on-wire evidence. |
| Windows utility build and offline tests | PASS local | Release build: 0 warnings, 0 errors. Offline negative suite PASS, including frame loss/insertion, wrong selection, stale/unapplied control, sparse timing, incomplete active tail and event-timeout semantics. Hosted rerun pending. |
| Physical Windows UAC enumeration | PASS | Windows render/capture endpoints were observed and opened through WASAPI at exact PCM16 stereo/48 kHz; matching PnP container grouping with optional HID. No wire capture. |
| Stereo playback | PASS, short exclusive stream | Host stream opened and played deterministic signal; longer continuity not accepted. |
| Stereo capture | PASS, short exclusive stream | Device capture endpoint opened and returned PCM. Internal generator-only capture remains NOT-RUN. |
| Simultaneous duplex | PASS for short runs | Both selected WASAPI streams operated simultaneously. Sustained quality is not accepted. |
| Exact digital identity | FAIL / INCONCLUSIVE | One short run mismatched, one compared interval was exact but incomplete; 180 s run failed. |
| Sustained streaming | FAIL | The 180 s trial contained sample mismatches. Repeat after the 1 ms cadence experiment. |
| Stream stop/restart, suspend/resume and reconnect recovery | NOT-RUN | Exercise on the USB-IN-paced build. |
| Useful onboard DSP effect | NOT-RUN | No delay, shaper or filter has been demonstrated. |
| Internally generated instrument | NOT-RUN | Firmware deterministic generation exists; generator-only host capture and instrument demonstration remain outstanding. |
| DAW routing / native ASIO | NOT-RUN / NOT-CLAIMED | Test ordinary endpoint routing in an available DAW. UAC enumeration does not imply ASIO. |
| Wireless expansion | OPTIONAL / NOT-RUN | Board B remains untouched and reserved. |

The next physical gate is installing the USB-IN-paced baseline on Board A and repeating the strict exclusive identity test. Board A currently runs the earlier readback-verified baseline; the new build and exact artifacts are ready. Board B remains untouched. Keep PR #23 Draft/HOLD; do not merge automatically.
