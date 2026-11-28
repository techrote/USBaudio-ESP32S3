# TRN-01 qualification record

**Record date:** 2026-11-28

**Disposition:** Draft/HOLD — COM22 was privately identified as Board A and the DSP candidate app, bootloader and partition table were reflashed with esptool verification. Windows did not expose UAC or HID after the reset; COM22's USB Serial/JTAG interface remained present. Earlier selected-UAC-device captures passed exclusive identity, DSP, synth and six control references, but their USB PnP grouping did not uniquely bind them to Board A silicon. Shared-mode strict identity failed. Disconnect/reconnect, suspend/resume and DAW routing remain untested. Earlier mic-1ms rows are predecessor history.

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)

**Candidate PR:** [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23)

This record separates compiled evidence, Windows observations, local software tests and physical measurements. Board A currently has the verified application `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa`, built from source `1d7596a59e0f98ae061f6e8ca0fd2f2958a860f7`, but after the latest reset Windows exposed no TRN-01 render, capture or HID interface. Earlier UAC endpoint tests did pass identity, DSP, synth and control references, but those endpoint captures are not uniquely correlated to Board A silicon. The install/verify receipt is [board-a-install-dsp-candidate-20261128.json](evidence/hardware/board-a-install-dsp-candidate-20261128.json); the current failure is recorded separately below.

## Target and exact dependencies

- ESP32-S3, native USB full-speed, UAC2, stereo PCM16 at 48,000 Hz.
- ESP-IDF `v5.5.6`, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`.
- Espressif `usb_device_uac` `1.3.2`, TinyUSB `0.19.0~3`, `cmake_utilities` `1.4.1`; see [dependencies.lock](firmware/dependencies.lock).
- Xtensa compiler `14.2.0_20260121`, Python `3.12.10`, esptool `4.14.0`.
- Windows tool: .NET SDK `10.0.402`, NAudio `3.3.0`, HidSharp `2.6.4`, locked in `packages.lock.json`.

Source review found that `usb_device_uac` 1.3.2 ignored the return value from `usb_new_phy()`. The new version-checked `apply_uac_usb_phy_result_patch.py` propagates PHY acquisition failure before TinyUSB initialization instead of silently continuing. Its patch regression tests and the pinned mic-1ms target build pass locally. This correction improves failure reporting; it does not yet identify the physical cause of COM22's missing UAC enumeration, and it has not yet been reflashed to Board A.

The original USB-IN-paced baseline app SHA-256 is `4dc68059c51022695281f99672282c1421eddbebd36905ee100bb3477fbd7ff1`; its predecessor `mic-1ms` image SHA-256 is `690116c2bed1cd7339c8460ba580662927031f75209ab7d41684a870e7bee390`, both from source `b8d61347f5cad935a3361f78d8d52ae3d4c362a2`. The DSP candidate was built from source `1d7596a59e0f98ae061f6e8ca0fd2f2958a860f7` with ESP-IDF 5.5.6 and retains the 261-byte descriptor shape. Its application SHA-256 is `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa`; artifact and build/descriptor receipts are linked above. Firmware profiles, native regression tests and Windows utility build/self-check all passed on PR head `272dc66316af9f6f2dc0c1b87462091bdeb14471` in the [PR workflow](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46140464387) and [push workflow](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46140457808). Cross-host binary identity is not claimed.

## Current candidate physical qualification (2026-11-28)

The candidate application `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa` was reflashed to privately identified Board A on COM22. The bootloader, partition table and application writes passed esptool `--verify`; exact image hashes and command are in the [latest reflash receipt](evidence/hardware/board-a-reflash-com22-20261128.json). After reset, Windows did not expose the TRN-01 UAC render/capture endpoints or HID. The [latest enumeration receipt](evidence/physical/windows-post-com22-reflash-20261128.json) records COM22 USB Serial/JTAG present and zero matching UAC/HID interfaces. Earlier Windows runs did expose a candidate UAC device without vendor audio driver, but PnP ContainerId grouping did not uniquely correlate that device to Board A's silicon.

| Candidate trial | Result | Measured evidence |
| --- | --- | --- |
| [Identity, exclusive, requested 10 ms, 12 s](evidence/physical/board-a-candidate-after-reset-identity-12s/result.json) | **PASS** | 552,000 active stereo frames (11.5 s after 500 ms pre-roll), 1,104,000 scalar samples, zero mismatches, max/RMS error 0, no capture gaps/overlaps/flags, zero steady underflow. |
| [Identity, exclusive, requested 10 ms, 180 s](evidence/physical/board-a-candidate-identity-exclusive-10ms-180s/result.json) | **PASS** | 8,616,000 active frames (179.5 s compared), 17,232,000 scalar samples, zero mismatches, no capture gaps/overlaps/flags, zero steady underflow/drop/stale; 180 correlation anchors at 0 frames/s relative PCM drift. Ring high-water mark 240 frames. |
| [Waveshaper, exclusive, requested 10 ms, 12 s](evidence/physical/board-a-candidate-waveshaper-exclusive-10ms-12s-qualified/result.json) | **PASS** | 552,000 compared frames and zero mismatches against the independent integer reference; no position gaps/overlaps/flags or steady underflow/stale. |
| [Delay, exclusive, requested 10 ms, 12 s](evidence/physical/board-a-candidate-delay-exclusive-10ms-12s-pass/result.json) | **PASS** | 552,000 compared frames and zero mismatches against the independent integer reference; no position gaps/overlaps/flags or steady underflow/stale. |
| [Six-note synth, exclusive capture-only, requested 40 ms, 5 s](evidence/physical/board-a-candidate-synth-exclusive-40ms-5s-pass/result.json) | **PASS** | 240,000 captured frames; firmware generated/capture counters both reached 237,456. No position gaps/overlaps, flags or event timeouts. RMS 9,927 LSB, peak 14,745 LSB; measured left/right zero-crossing frequencies 262.5/392.5 Hz. |
| [Identity, shared raw path, requested 40 ms, 12 s](evidence/physical/board-a-candidate-identity-shared-raw-40ms-12s/result.json) | **FAIL strict exactness** | 416,688 of 1,104,000 scalar samples differed; max error 2 LSB, RMS 0.677736 LSB; one WASAPI data-discontinuity flag, zero position gaps/overlaps and zero steady firmware underflow. Cause is not isolated. |

The control-aware evaluator ran six separate 4 s exclusive duplex captures on the selected candidate UAC device with a requested 10 ms WASAPI buffer. Each command was acknowledged by a fresh HID status report and the final status matched the requested route, gain and mute state. The UAC PnP container did not provide a unique silicon identity, so these results cannot now be attributed uniquely to Board A. All runs used the same independent, channel-distinct stereo source. Four route references and 50% Q16.16 gain were exact over 168,000 compared frames each. Mute produced exact PCM silence for all 203,040 captured frames.

| Physical control trial | Result | Comparison / host observation |
| --- | --- | --- |
| [Swap channels](evidence/physical/board-a-candidate-control-route-swap-exclusive-10ms-4s/result.json) | **PASS** | 168,000 frames; zero mismatches, max/RMS error 0; host-side estimate 32.0805 ms. |
| [Left to both outputs](evidence/physical/board-a-candidate-control-route-left-to-both-exclusive-10ms-4s/result.json) | **PASS** | 168,000 frames; zero mismatches, max/RMS error 0; estimate 32.0733 ms. |
| [Right to both outputs](evidence/physical/board-a-candidate-control-route-right-to-both-exclusive-10ms-4s/result.json) | **PASS** | 168,000 frames; zero mismatches, max/RMS error 0; estimate 32.0648 ms. |
| [Mono sum](evidence/physical/board-a-candidate-control-route-mono-sum-exclusive-10ms-4s/result.json) | **PASS** | 168,000 frames; zero mismatches, max/RMS error 0; estimate 32.0544 ms. |
| [50% gain](evidence/physical/board-a-candidate-control-gain-50-exclusive-10ms-4s/result.json) | **PASS** | 168,000 frames; zero mismatches, max/RMS error 0 against the integer gain reference; estimate 32.0754 ms. |
| [Mute on](evidence/physical/board-a-candidate-control-mute-on-exclusive-10ms-4s/result.json) | **PASS** | 203,040 captured frames and 406,080 scalar samples were exactly zero; no latency estimate was made for silence. |

All six had zero steady-state underflow, drop, invalid-byte or stale-frame counter deltas; zero capture-position gaps/overlaps; and zero WASAPI discontinuity/timestamp-flag blocks. Cumulative underflow and stale totals include startup/stop/post-playback intervals and are separately retained in each result; they are not substituted for steady-state deltas. The five non-silent host-side QPC estimates ranged from 32.0544 to 32.0805 ms and retain the latency limitations below. After testing, mute was freshly acknowledged off; status reported identity route, 100% gain, unmuted, USB mounted and not suspended. A subsequent Board A reset returns the candidate's default identity/unmuted state.

Exclusive identity host-side QPC estimates were 32.0761 ms (12 s) and 32.0687 ms (180 s); waveshaper/delay estimates were 32.0624/32.074 ms. Shared-mode estimate was 33.3645 ms. These are WASAPI/QPC estimates, not USB-frame, firmware-only or calibrated hardware latency. A requested 10 ms WASAPI buffer is not itself measured roundtrip latency. Relative sample-position drift of 0 frames/s does not isolate endpoint oscillators or USB SOF.

The exclusive, shared, DSP, synth and control measurements above are retained as physical evidence from the selected candidate UAC endpoint. Board A chip identity is now confirmed for COM22 by a read-only chip query; the verified reflash to that COM22 did not yield UAC/HID enumeration, so the prior endpoint-level captures are not sufficient to claim that Board A itself passed those streams. The reflash is a current failure record, not a replacement for or deletion of the prior captures.

A Windows evaluator defect initially rejected valid firmware DSP mode values 2–4 because its HID parser accepted only 0–1. The parser now accepts modes 0–4 and rejects 5; the offline self-check covers the full range. Later fresh HID reports confirmed waveshaper and delay mode. Initial inconclusive/no-run attempts remain as evaluator-defect evidence and are not firmware transport failures.

## Descriptor and Windows enumeration evidence

The [descriptor evidence](evidence/descriptor-evidence.json) is extracted from the compiled ELF. It is not a USB wire capture. The compiled configuration is 261 bytes with four interfaces, a UAC2 clock, playback and capture terminals, alternate settings, explicit playback feedback, and an optional HID diagnostic interface:

| Endpoint | Function | Compiled maximum packet size |
| --- | --- | ---: |
| `0x01` OUT | Host playback to device | 196 bytes per USB frame |
| `0x81` IN | Explicit playback feedback | 4 bytes per USB frame |
| `0x82` IN | Device capture to host | 196 bytes per USB frame |
| `0x83` IN | Optional HID diagnostics | 64 bytes per USB frame |

Stereo PCM16 payload is 192 bytes per millisecond in each direction; 196 bytes leaves room for one extra stereo frame. Windows exposed render and capture endpoints, and exclusive WASAPI accepted the exact PCM16 stereo/48 kHz format. The render, capture and HID interfaces had the same Windows PnP `ContainerId`. That is endpoint grouping evidence, not proof from an independently captured USB parent chain. The redacted [Windows enumeration receipt](evidence/physical/windows-enumeration.json) records this boundary. No USBPcap/USBView trace is available, and no USB capture driver was installed.

The observed audio endpoints belong to an ESP32-S3 native USB connection, but the Windows PnP grouping does not identify which physical S3 it was. A Serial/JTAG COM interface disappeared while that selected endpoint used USB-OTG; that observation alone does not attribute the audio endpoint to Board A. Espressif documents that USB-OTG and USB Serial/JTAG share the internal S3 PHY and supports both runtime routing and an irreversible `USB_PHY_SEL` default-route eFuse. No eFuse was changed during these experiments. The currently connected chips on COM22 and COM23 both report `USB_PHY_SEL=0`. References: [Espressif USB PHY overview](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_phy.html), [USB-OTG download guide](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_otg.html), and [ESP-IDF USB-OTG console limitations](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-otg-console.html).

## Boards, private backup and recovery

Board A was identified as ESP32-S3 QFN56 revision 0.2 with XMC 4 MiB flash and 2 MiB PSRAM in pre-write inspection. Its original 4 MiB contents remain backed up privately from the first install; no new backup was taken for this candidate update, per owner direction. The installed candidate app SHA-256 is `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa`; esptool verified the bootloader, partition-table and app writes in [the install receipt](evidence/hardware/board-a-install-dsp-candidate-20261128.json). No eFuses were written. During the earlier COM25 ROM session, the other S3 was selected and a candidate write occurred after the owner directed flashing that device; it did not match the private Board A allowlist. The other S3 currently exposes USB Serial Device COM23. A read-only inspection found `USB_PHY_SEL=0`; its app hash and runtime profile have not been revalidated. It is not audio-qualified, and no further firmware writes were made to it.

The read-only `USB_PHY_SEL` value is now recorded for both currently connected chips: COM22/Board A is `0`, and the other S3 on COM23 is also `0` ([COM23 receipt](evidence/hardware/other-s3-com23-usb-phy-readonly-20261128.json)). This fuse controls the default internal-PHY routing in boot mode; `0` does not prevent firmware from switching the shared PHY to USB-OTG at runtime. Espressif documents both the fuse-based default selection and runtime PHY configuration ([USB PHY overview](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_phy.html)). Therefore the remembered fused device is not evidenced among the two currently connected COM ports, and it remains possible that the earlier UAC endpoint was on a different device or was enabled through a runtime switch. The previous endpoint captures still lack unique silicon correlation.

When a UAC profile is running, it owns the native PHY, so the COM assignment may disappear. At the latest observation COM22 was present and no UAC/HID endpoint was visible. To install another profile, use Board A's BOOT/RESET controls to enter ROM download mode, then identify the newly enumerated native Serial/JTAG COM port. The identity helper performs read-only chip and flash checks and stores the Board A chip MAC only in a private file outside the repository. The installer compares that private allowlist before any write, requires the pinned clean IDF checkout and committed matching profile receipts, takes and hashes a fresh full-flash backup, checks read-only security state, writes the standard images, and verifies exact readback. It fails closed if the selected chip is not the recorded Board A.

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

The [Windows evaluator](../../../tools/windows-uac-control/README.md) explicitly selects render, capture and optional HID interfaces. For generator capture, the evaluator checks the deterministic stereo PRNG sample sequence bit-for-bit, polls HID status continuously, rejects status older than 500 ms at capture stop, and ignores zero-frame callbacks for position continuity while retaining them in metadata. It checks negotiated format, endpoint association, fresh control acknowledgements, host capture positions and raw PCM. Its `run` and `stress` commands can apply route, gain and mute settings and compare captured PCM against independent integer references. Exclusive event capture initializes WASAPI with the required nonzero periodicity, resets the HID counter baseline near stream start, and drains queued capture packets after playback stops. `--render-tail-ms` keeps the endpoint streaming after the comparison window; its value is recorded separately and does not extend the compared source interval. Sample comparison uses a fixed source-to-capture position after one initial correlation anchor, so later blocks cannot be independently realigned to conceal sample slips. Identity, waveshaper, delay and control runs use their corresponding references. HID timing is INCONCLUSIVE when status sequence or phase coverage is incomplete; event-wait timeouts alone do not prove audio loss.

The rows through deterministic-noise capture below are predecessor `mic-1ms` results and remain useful failure/control evidence. Current DSP-candidate results are above. Trials used deterministic stereo PCM without host monitoring; WASAPI buffer settings are requests, not measured roundtrip latency.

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

Predecessor trial raw PCM, compressed callback metadata and structured results remain under [evidence/physical](evidence/physical). Candidate result JSON, raw PCM, WAVE and callback metadata are retained with each trial. Predecessor 12-second and 180-second host-side estimates were 61.922 ms and 61.5586 ms; candidate estimates are summarized above. These are not calibrated hardware measurements and do not isolate USB frame, firmware block, host engine or endpoint buffering latency.

The first strict 12-second mic-1ms trial without a render guard failed only in the final 20 ms, where captured samples were zero while the host called `Stop()` at the comparison boundary. Keeping render active for an additional recorded 100 ms yielded exact identity without changing the 11.5-second comparison interval. The guard addresses source truncation at the test boundary; it does not waive any frame in the requested comparison. The 180-second repeat confirms sustained exact sample transport under the same guarded setup.

The USB-IN-paced 10 ms baseline's PCM correlation estimated relative sample-position drift at 89.62 frames/s (1,867 ppm); the one-second correlation windows still had correlation 1.0. This is a Windows playback-to-capture result, not an independent USB SOF or oscillator measurement. The installed event-paced `mic-1ms` image reports 0 ppm at every one-second correlation anchor over both 12 s and 180 s trials, with exact PCM comparisons and no steady-state ring underflow. These measurements do not isolate either endpoint oscillator or prove USB SOF clock drift. The earlier periodic-task 1 ms image's callback-rate collapse remains historical and is not reproduced by the current USB-IN-paced image.

## Capture-cadence experiment

The baseline capture producer requests 480 frames every 10 ms. The `mic-1ms` profile requests 48 frames every 1 ms. Both profiles retain a 22-max-packet IN FIFO (4,312 bytes), so this A/B changes producer cadence without shrinking the host-facing FIFO. The half-FIFO prefill remains about 11.2 ms; this profile is not a 1 ms endpoint-buffer or low-latency configuration.

The three earlier `mic-1ms` trials used the periodic-task firmware and failed. The USB-IN-paced patch wakes capture production only after TinyUSB admits the previous complete block to its IN FIFO; empty/error callbacks retain a bounded retry. The installed USB-IN-paced 1 ms image now passes strict identity and 180 s streaming as reported above. The candidate adds a soft clipper, bounded 120 ms stereo delay and deterministic stereo six-note synth. Target build, native C DSP regressions and hosted qualification passed on PR head `157b907`; Board A physical results are recorded above. The latest candidate build/descriptor receipts are [mic-1ms-build.json](evidence/mic-1ms-build.json) and [mic-1ms-descriptor-evidence.json](evidence/mic-1ms-descriptor-evidence.json).

## Acceptance gates

| Gate | State | Evidence / remaining work |
| --- | --- | --- |
| Pinned firmware build | PASS local and hosted for source `1d7596a` | ESP-IDF 5.5.6; app SHA `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa`. Latest evaluator parser change has local build/self-check PASS; hosted rerun pending. |
| Numerical identity and buffering tests | PASS local and hosted on previous candidate CI | Exhaustive PCM16 identity, frame-aligned ring, randomized/concurrent buffering, lifecycle, DSP reference and synth tests. |
| Descriptor validation | PASS compiled ELF; on-wire capture NOT-RUN | 261-byte descriptor evidence; no USBPcap/USBView trace. |
| Windows utility build and offline tests | PASS local and hosted on `272dc66` | Release build: 0 warnings/errors. Self-check accepts modes 0–4, rejects 5, verifies route/gain/mute references, and passes 36 negative checks. |
| Physical Windows UAC enumeration | FAIL on latest verified Board A reflash | Earlier candidate UAC endpoints were observed, but the latest COM22 Board A flash/reset left no matching render/capture/HID; see `windows-post-com22-reflash-20261128.json`. |
| Stereo playback | PASS on selected candidate UAC endpoint; Board A correlation unresolved | Verified in duplex identity trials at 12 s and 180 s. |
| Stereo capture | PASS on selected candidate UAC endpoint; Board A correlation unresolved | Duplex capture plus separate 5 s synth capture. |
| Simultaneous duplex | PASS on selected candidate UAC endpoint; Board A correlation unresolved | Exact comparison over 8,616,000 active frames. |
| Exact digital identity | PASS exclusive / FAIL shared on selected candidate endpoint; Board A correlation unresolved | Exclusive 12 s and 180 s: zero mismatches. Shared: 416,688 scalar mismatches (max 2 LSB), one discontinuity flag; cause unresolved. |
| Sustained streaming | PASS on selected candidate UAC endpoint; Board A correlation unresolved | Zero steady underflow/drop/stale; no capture gaps/overlaps/flags; ring max 240 frames. |
| Stream stop/restart and lifecycle recovery | PARTIAL; current Board A UAC startup failed | Six separate control runs exercised stream start/stop; prior mode changes/reset were observed. Latest COM22 verified flash did not re-enumerate UAC. Cable disconnect/reconnect and suspend/resume NOT-RUN. |
| Useful onboard DSP effect | PASS on selected candidate UAC endpoint; Board A correlation unresolved | Waveshaper and delay each matched independent integer references for 552,000 frames with zero mismatches. |
| Internally generated instrument | PASS on selected candidate UAC endpoint; Board A correlation unresolved | Six-note synth capture: 240,000 host frames, 237,456 firmware-generated frames; no capture discontinuity. |
| Gain/mute/channel-routing acceptance | PASS on selected candidate UAC endpoint; Board A correlation unresolved | Four route settings and 50% gain each matched exact references for 168,000 frames; mute produced exact silence for 203,040 frames; all six fresh HID acknowledgements matched and steady-state counters were zero. |
| DAW endpoint routing | NOT-RUN | No DAW trial. |
| Native ASIO | NOT-CLAIMED | UAC enumeration does not imply ASIO support. |
| Wireless expansion | OPTIONAL / NOT-RUN | No wireless work; it is not required for this specimen. |

Board A's COM22 identity was privately allowlist-matched. The latest candidate image, bootloader and partition table were written and verified on COM22 with no new backup, per owner instruction; the original Board A pre-write contents remain privately backed up. After reset, COM22 USB Serial/JTAG was present but its TRN-01 UAC/HID interfaces were absent, so runtime mode and controls are unknown. The other S3 received a candidate write during an earlier COM25 ROM session; that chip did not match Board A's private allowlist. COM23 USB Serial/JTAG is visible, but the other S3's current app hash and boot state are not revalidated. Keep PR #23 Draft/HOLD; do not merge automatically.
