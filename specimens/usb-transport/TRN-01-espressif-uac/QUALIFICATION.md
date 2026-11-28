# TRN-01 qualification record

**Record date:** 2026-11-28

**Disposition:** Draft/HOLD — Board A's installed USB-IN-paced `mic-1ms` image now passes strict 12 s exact identity and a 180 s sustained exclusive full-duplex test. The 10 ms baseline remains a recorded failure. A newer candidate adds two DSP effects and a synth; it builds and passes local numerical tests but is not yet installed or physically qualified.

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)

**Candidate PR:** [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23)

This record distinguishes compiled evidence, Windows observations, local software tests and physical audio measurements. Board A currently runs application `690116c2…e390`, built from source `b8d61347…362a2`; it enumerates as Windows playback and recording endpoints without a vendor audio driver and passes exact identity for 11.5 seconds and 179.5 seconds after the 500 ms pre-roll. Current source snapshot `1d7596a59e0f98ae061f6e8ca0fd2f2958a860f7` builds candidate application `5b3c4cd5…f9efa`, which adds a soft clipper, bounded delay and deterministic stereo synth. That image has not yet been installed.

## Target and exact dependencies

- ESP32-S3, native USB full-speed, UAC2, stereo PCM16 at 48,000 Hz.
- ESP-IDF `v5.5.6`, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`.
- Espressif `usb_device_uac` `1.3.2`, TinyUSB `0.19.0~3`, `cmake_utilities` `1.4.1`; see [dependencies.lock](firmware/dependencies.lock).
- Xtensa compiler `14.2.0_20260121`, Python `3.12.10`, esptool `4.14.0`.
- Windows tool: .NET SDK `10.0.402`, NAudio `3.3.0`, HidSharp `2.6.4`, locked in `packages.lock.json`.

The USB-IN-paced baseline app SHA-256 is `4dc68059c51022695281f99672282c1421eddbebd36905ee100bb3477fbd7ff1`; installed `mic-1ms` app SHA-256 is `690116c2bed1cd7339c8460ba580662927031f75209ab7d41684a870e7bee390`. They were built from source `b8d61347f5cad935a3361f78d8d52ae3d4c362a2`; the matched `mic-1ms` image is physically tested below. Candidate source commit `019579c07d26a7093e5f17f036f63746a69a0b5b` builds DSP-mode app SHA-256 `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa` with the same pinned ESP-IDF v5.5.6, profile, and 261-byte descriptor shape. Its artifact is [trn01-uac2-48k-stereo-pcm16-mic-1ms-dsp-modes.bin](evidence/artifacts/trn01-uac2-48k-stereo-pcm16-mic-1ms-dsp-modes.bin); current build and descriptor receipts are [mic-1ms-build.json](evidence/mic-1ms-build.json) and [mic-1ms-descriptor-evidence.json](evidence/mic-1ms-descriptor-evidence.json). Hosted CI for the new source commit is pending. Board A's installed app remains the earlier `mic-1ms` image; its readback receipt is [board-a-install-mic-1ms-20261128-084218.json](evidence/hardware/board-a-install-mic-1ms-20261128-084218.json). The baseline install receipt is [board-a-install-baseline-20261128-082506.json](evidence/hardware/board-a-install-baseline-20261128-082506.json). Cross-host binary identity is not claimed.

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

Board A was identified as ESP32-S3 QFN56 revision 0.2 with XMC 4 MiB flash and 2 MiB PSRAM detected in pre-write inspection. Read-only security inspection found secure boot and flash encryption disabled and ROM recovery enabled. The original 4 MiB flash was backed up privately and its size and SHA-256 verified. The standard ESP-IDF bootloader, partition table and baseline application were initially installed and readback-verified; Board A was then updated to the USB-IN-paced `mic-1ms` predecessor, app SHA-256 `690116c2bed1cd7339c8460ba580662927031f75209ab7d41684a870e7bee390`, as recorded in [board-a-install-mic-1ms-20261128-084218.json](evidence/hardware/board-a-install-mic-1ms-20261128-084218.json). The newer DSP/synth candidate app SHA-256 `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa` is built and hosted-validated, but not installed. Board B remains untouched. The mission has written no eFuses. Board B remains reserved and untouched.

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

The [Windows evaluator](../../../tools/windows-uac-control/README.md) explicitly selects render, capture and optional HID interfaces. For generator capture, the evaluator now checks the deterministic stereo PRNG sample sequence bit-for-bit, polls HID status continuously, rejects status older than 500 ms at capture stop, and ignores zero-frame callbacks for position continuity while retaining them in metadata. It checks negotiated format, endpoint association, fresh control acknowledgements, host capture positions and raw PCM. Exclusive event capture initializes WASAPI with the required nonzero periodicity, resets the HID counter baseline near stream start, and drains queued capture packets after playback stops. `--render-tail-ms` keeps the endpoint streaming after the comparison window; its value is recorded separately and does not extend the compared source interval. Sample comparison uses a fixed source-to-capture position after one initial correlation anchor, so later blocks cannot be independently realigned to conceal sample slips. Identity, waveshaper and delay runs use their respective exact PCM references. HID timing is INCONCLUSIVE when status sequence or phase coverage is incomplete; event-wait timeouts alone do not prove audio loss.

Trials used conservative deterministic stereo PCM, exclusive-mode PCM16/48 kHz in both directions, requested 40 ms WASAPI buffers, and identity routing. No host monitoring was enabled. The 40 ms setting is a requested host buffer duration, not measured roundtrip latency.

| Trial | Current disposition | Result |
| --- | --- | --- |
| [Exclusive event, 8 s, evaluator v2 short trial](evidence/physical/exclusive-event-40ms-8s-fail/qualification-record.json) | **FAIL** | 529,951 mismatched scalar samples, maximum absolute difference 13,095 LSB, zero WASAPI device-position gaps/overlaps. The old evaluator attributed 48 underflow frames to steady state, but its armed baseline preceded WASAPI setup; the PCM mismatch is valid, the exact counter phase is not relied on. |
| [Exclusive event, 8 s, repeat 2](evidence/physical/exclusive-event-40ms-8s-partial-exact/qualification-record.json) | **INCONCLUSIVE** | 715,274 compared samples matched exactly, but only 357,637 of 360,000 required active frames (7.4508 of 7.5 s) were compared. The remaining 2,363 source frames (49.2 ms) were unverified, so the prior evaluator's PASS is not a qualification PASS. |
| [Exclusive event, 180 s, earlier evaluator](evidence/physical/exclusive-event-40ms-180s-fail/qualification-record.json) | **FAIL** | Strict sample comparison found 23,113 mismatched scalar samples and two unaligned capture blocks; only 8,609,797 active frames were compared where 8,611,200 were required. WASAPI position gaps and overlaps were zero. The prior counter phase attribution has the same baseline limitation. |
| [mic-1ms, 8 s, exclusive event](evidence/physical/mic-1ms-exclusive-event-40ms-8s-fail/qualification-record.json) | **FAIL** | 2,112 mismatched scalar samples at the active-signal tail; the earlier interval matched exactly. |
| [mic-1ms, 12 s, exclusive event](evidence/physical/mic-1ms-exclusive-event-40ms-12s-fail/qualification-record.json) | **FAIL** | 304,806 mismatched scalar samples after the capture-source callback rate temporarily fell to about 24,000 frames/s and the playback ring filled. |
| [mic-1ms, 12 s, repeat](evidence/physical/mic-1ms-exclusive-event-40ms-12s-repeat-fail/qualification-record.json) | **FAIL** | 876,635 mismatched scalar samples; the callback-rate reduction recurred at a different time. |
| [USB-IN-paced baseline, 12 s, exclusive event](evidence/physical/usb-paced-baseline-exclusive-event-40ms-12s-fail/qualification-record.json) | **FAIL** | 1,014,646 of 1,104,000 PCM16 scalars mismatched; maximum error 13,079 LSB, RMS 5,128.67 LSB, and zero WASAPI device-position gaps/overlaps. HID intervals attributed 960 underflow frames to steady state; total underflow was 14,880 including startup/stop/post-playback. Ring watermarks were 0–576 frames. |
| [Installed mic-1ms, 12 s, exclusive event, 100 ms render guard](evidence/physical/mic-1ms-exclusive-event-40ms-render-tail-100ms-12s-pass/qualification-record.json) | **PASS** | All 552,000 active stereo frames (1,104,000 scalar samples) matched exactly; max/RMS error 0, no capture-position gaps/overlaps or capture flags, and 0 steady-state underflow. Relative correlation drift was 0 ppm across 12 one-second points. |
| [Installed mic-1ms, 180 s, exclusive event, 100 ms render guard](evidence/physical/mic-1ms-exclusive-event-40ms-render-tail-100ms-180s-pass/qualification-record.json) | **PASS** | All 8,616,000 active stereo frames (17,232,000 scalar samples; 179.5 s after pre-roll) matched exactly. Zero capture-position gaps/overlaps, event timeouts, capture flags, steady underflow, stale or dropped frames; relative correlation drift was 0 ppm across 180 one-second points. |
| [Installed mic-1ms, 12 s, shared raw capture](evidence/physical/mic-1ms-shared-raw-40ms-12s-fail/qualification-record.json) | **FAIL exact identity** | Both directions streamed at PCM16 stereo/48 kHz, but 412,970 scalar samples differed by at most 2 LSB (RMS 0.679 LSB); one capture block had the WASAPI discontinuity flag. No position gap was reported and steady-state firmware underflow was 0. This does not pass strict bit identity in shared mode; Windows shared-path processing is a plausible but unisolated cause. |
| [Installed mic-1ms, 5 s generated-noise capture](evidence/physical/mic-1ms-generator-noise-5s-pass/qualification-record.json) | **PASS** | Exclusive WASAPI captured 240,000 stereo frames; after 491 startup frames, all 239,509 compared frames (479,018 scalar samples) exactly matched the deterministic stereo PRNG reference. Zero capture-position gaps/overlaps, discontinuity/timestamp flags, timeouts, firmware underflows/drops/stale frames; fresh firmware count was 237,504 frames, 2,496 below host frames and within the 3,840-frame FIFO tolerance. Fifty-two monotonic HID statuses remained continuous; the final pre-stop sample was 56.314 ms old. Identity mode restored with fresh HID acknowledgement. |

Each trial's raw source/capture PCM, gzip-compressed callback-position metadata and redacted structured result are retained under [evidence/physical](evidence/physical). Decompress `capture-blocks.json.gz` to recover the exact callback metadata bytes. Private original trial directories, endpoint identifiers and machine paths are not published. The new 12-second and 180-second host-side QPC estimates were 61.922 ms and 61.5586 ms; the shared run's estimate was 32.7053 ms. These estimates combine Windows audio-clock position, host polling and capture packet QPC timestamps; they are not calibrated hardware measurements and do not isolate USB frame, firmware block, host engine or endpoint buffering latency.

The first strict 12-second mic-1ms trial without a render guard failed only in the final 20 ms, where captured samples were zero while the host called `Stop()` at the comparison boundary. Keeping render active for an additional recorded 100 ms yielded exact identity without changing the 11.5-second comparison interval. The guard addresses source truncation at the test boundary; it does not waive any frame in the requested comparison. The 180-second repeat confirms sustained exact sample transport under the same guarded setup.

The USB-IN-paced 10 ms baseline's PCM correlation estimated relative sample-position drift at 89.62 frames/s (1,867 ppm); the one-second correlation windows still had correlation 1.0. This is a Windows playback-to-capture result, not an independent USB SOF or oscillator measurement. The installed event-paced `mic-1ms` image reports 0 ppm at every one-second correlation anchor over both 12 s and 180 s trials, with exact PCM comparisons and no steady-state ring underflow. These measurements do not isolate either endpoint oscillator or prove USB SOF clock drift. The earlier periodic-task 1 ms image's callback-rate collapse remains historical and is not reproduced by the current USB-IN-paced image.

## Capture-cadence experiment

The baseline capture producer requests 480 frames every 10 ms. The `mic-1ms` profile requests 48 frames every 1 ms. Both profiles retain a 22-max-packet IN FIFO (4,312 bytes), so this A/B changes producer cadence without shrinking the host-facing FIFO. The half-FIFO prefill remains about 11.2 ms; this profile is not a 1 ms endpoint-buffer or low-latency configuration.

The three earlier `mic-1ms` trials used the periodic-task firmware and failed. The USB-IN-paced patch wakes capture production only after TinyUSB admits the previous complete block to its IN FIFO; empty/error callbacks retain a bounded retry. The installed USB-IN-paced 1 ms image now passes strict identity and 180 s streaming as reported above. Current candidate source adds soft clip, a 120 ms bounded stereo delay, and a deterministic stereo six-note synth. Local target build, native C DSP regression, and Windows utility positive/negative self-check pass; the DSP image passes local and hosted CI on PR head `157b907` and awaits physical installation/measurement. Both 10 ms and 1 ms UAC descriptors remain compiled 261-byte full-speed profiles. The latest candidate build/descriptor receipts are [mic-1ms-build.json](evidence/mic-1ms-build.json) and [mic-1ms-descriptor-evidence.json](evidence/mic-1ms-descriptor-evidence.json).

## Acceptance gates

| Gate | State | Evidence / remaining work |
| --- | --- | --- |
| Pinned firmware build | PASS local and hosted on current PR head `157b907` | Source `1d7596a…860f7`, ESP-IDF 5.5.6/commit `880a203…5e9e`, application SHA `5b3c4cd5…f9efa`. Current push and PR workflows [46131806746](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46131806746) and [46131811120](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46131811120) passed on head `157b907`. |
| Numerical identity, DSP and buffering tests | PASS local and hosted on current PR head `157b907` | Direct GCC native C test pass, including exhaustive PCM16 unity, randomized/concurrent ring, lifecycle, soft clip transfer reference, delay taps and synth determinism/frequency; Windows utility offline tests pass. |
| Descriptor validation | PASS compiled candidate ELF | 261-byte descriptor extracted from the new ELF; no on-wire capture. |
| Windows utility build and offline tests | PASS local and hosted on current PR head `157b907` | .NET Release build: 0 warnings, 0 errors. Offline negatives cover frame loss/insertion, wrong selection, stale/unapplied control and incomplete active tail; new processor reference checks pass. |
| Physical Windows UAC enumeration | PASS on installed mic-1ms image | Exact PCM16 stereo/48 kHz render and capture endpoints and selected HID share a PnP container. New DSP image not yet installed. No wire capture. |
| Stereo playback | PASS, exact exclusive full-duplex trials | Deterministic signal transported in 12 s and 180 s strict trials. |
| Stereo capture | PASS, exact exclusive full-duplex trials | Host-playback capture matched PCM in duplex, and a separate 5-second generator-only capture passed exact comparison after 491 startup frames. |
| Simultaneous duplex | PASS, 12 s and 180 s exclusive | Both directions ran concurrently with complete exact comparison. |
| Exact digital identity | PASS on installed mic-1ms SHA `690116c2…e390` | 552,000/8,616,000 active frames matched exactly in the guarded 12 s and 180 s runs. Shared-mode exact identity separately FAILS with low-level errors/one capture flag. |
| Sustained streaming | PASS, 180 s exclusive | 8,616,000 active frames exact, zero steady underflow, no capture gaps/flags, no relative drift at 180 one-second anchors. |
| Stream stop/restart, suspend/resume and reconnect recovery | NOT-RUN | Exercise on the USB-IN-paced build. |
| Useful onboard DSP effect | BUILT_NOT_PHYSICALLY_QUALIFIED | Waveshaper and delay modes have numerical references and candidate firmware; physical output comparison remains. |
| Internally generated instrument | BUILT_NOT_PHYSICALLY_QUALIFIED | Deterministic stereo six-note synth and capture tool are implemented; physical recording remains. |
| Internally generated deterministic audio | PASS, 5 s exclusive capture | Stereo PRNG generator bit-matched 237,637 frames after 443 startup frames; this does not qualify the separate synth mode. |
| DAW routing / native ASIO | NOT-RUN / NOT-CLAIMED | Test ordinary endpoint routing in an available DAW. UAC enumeration does not imply ASIO. |
| Wireless expansion | OPTIONAL / NOT-RUN | Board B remains untouched and reserved. |

The next physical gate is to install the committed DSP candidate on Board A, repeat strict identity to ensure the base mode remains unchanged, then exercise the waveshaper, delay and synth via selected Windows endpoints. Board A currently retains the exact-tested app SHA-256 `690116c2bed1cd7339c8460ba580662927031f75209ab7d41684a870e7bee390`. Board B remains untouched. Keep PR #23 Draft/HOLD; do not merge automatically.
