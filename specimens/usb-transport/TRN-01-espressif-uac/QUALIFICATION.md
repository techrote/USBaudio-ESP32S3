# TRN-01 qualification record

**Record date:** 2026-11-28

**Disposition:** Draft/HOLD — Board A is privately identified on COM22. Its current `phy-diag` image enumerates as UAC2 plus HID after a physical RESET without BOOT. Exact exclusive duplex passed for 180 s at a requested 10 ms WASAPI buffer; waveshaper, delay, synth and routing/gain/mute controls passed on the Board A-matched PnP container. Shared-mode identity did not pass strict exactness. Playback-only, cable reconnect, suspend/resume, DAW routing, on-wire descriptor capture and sub-10 ms buffer search remain open.

The Windows evaluator's exclusive-capture implementation was corrected after those physical runs to use a single MTA-owned WASAPI client and `GetBuffer`/`ReleaseBuffer` servicing. The corrected utility builds and passes its offline self-check; physical captures have **not yet been repeated with this host implementation**. Historical physical results below retain their original evaluator and criteria.

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)

**Candidate PR:** [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23)

This record separates compiled evidence, Windows observations, local software tests and physical measurements. Board A currently runs application SHA-256 `75a5024ac251db04f9a483c4b14bed6d4d7d4a0be97c067f9e7641c800c7ded9`, profile `phy-diag`, built from source `2a6e82d650f3a192ec5a9a671f494b4a12b23b9a`. Its COM22 chip identity matches the current UAC composite USB identity; selected render, capture and HID endpoints share a PnP container. The install receipt is [board-a-phy-diag-reflash-com22-20261128.json](evidence/hardware/board-a-phy-diag-reflash-com22-20261128.json); current Windows evidence is [windows-com22-uac-physical-reset-20261128.json](evidence/physical/windows-com22-uac-physical-reset-20261128.json).

## Target and exact dependencies

- ESP32-S3, native USB full-speed, UAC2, stereo PCM16 at 48,000 Hz.
- ESP-IDF `v5.5.6`, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`.
- Espressif `usb_device_uac` `1.3.2`, TinyUSB `0.19.0~3`, `cmake_utilities` `1.4.1`; see [dependencies.lock](firmware/dependencies.lock).
- Xtensa compiler `14.2.0_20260121`, Python `3.12.10`, esptool `4.14.0`.
- Windows tool: .NET SDK `10.0.402`, NAudio `3.3.0`, HidSharp `2.6.4`, locked in `packages.lock.json`.

## Host exclusive-capture servicing correction (2026-11-28)

Microsoft documents `IAudioCaptureClient::GetNextPacketSize` as shared-mode only. The direct exclusive recorder now drains `GetBuffer` until the returned frame count is zero, releases each non-empty lease on the same dedicated MTA thread, retries only `AUDCLNT_E_BUFFER_ERROR` on the next event pass, and allows device invalidation or resource failures to fail the run. Recording storage and packet metadata are preallocated; file writes occur after capture. The receipt includes MMCSS registration, buffer-empty/error counts, event timeouts, host callback service-time and QPC packet-arrival distributions, maxima and deadline misses. These metrics describe host servicing and are not evidence of on-wire USB delivery.

Local `dotnet build tools/windows-uac-control/windows-uac-control.csproj --no-restore -c Release` and `dotnet run --project tools/windows-uac-control/windows-uac-control.csproj --no-build -c Release -- self-check` both **PASS** on this source snapshot. The self-check exercises empty/available/invalid packet classification, retryable buffer error and fatal device invalidation, in addition to the existing PCM, control, alignment and negative qualification cases. Physical requalification using this corrected host path is **NOT-RUN**; all previously recorded physical outcomes remain historical results from their stated run receipts.

## SYN-PHY-001 renderers on TRN-01 (2026-11-28)

The compile-time `syn-r1`, `syn-r2` and `syn-r3` profiles now call the original instrument render algorithms through the TRN-01 capture callback. A native GCC host check passed for all three: 960 frames per renderer were deterministic after reset, one 20 ms render matched two 10 ms render calls exactly, partial stereo frames were rejected, and measured peaks were R1 1,697, R2 7,496 and R3 27,524 PCM16 counts. The same check passed with AddressSanitizer and UndefinedBehaviorSanitizer. Existing audio-core native tests also passed in the host compiler. These are host results only. Pinned ESP-IDF profile builds and descriptor checks are pending hosted CI; no instrument profile has been flashed or physically qualified. Source hashes and port semantics are in [INSTRUMENT-PORTS.md](INSTRUMENT-PORTS.md).

Source review found that `usb_device_uac` 1.3.2 ignored the return value from `usb_new_phy()`. The version-checked `apply_uac_usb_phy_result_patch.py` now propagates PHY acquisition failure before TinyUSB initialization; patch regression tests and the pinned target build pass. The patch is included in the installed Board A image. The later physical result showed that the earlier no-UAC snapshot followed a USB Serial/JTAG monitor reset which left the chip in ROM DOWNLOAD mode. A physical RESET without BOOT launched the app and UAC enumerated; the earlier snapshot was not evidence that the application had failed its PHY initialization.

The installed local `phy-diag` build and exact binary hashes are in [phy-diag-build.json](evidence/phy-diag-build.json); the compiled descriptor evidence is 261 bytes and remains distinct from an on-wire capture. Hosted push run [46147133067](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46147133067) and PR run [46147145817](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46147145817) passed baseline, mic-1ms and phy-diag builds, descriptor validation, native core tests, and Windows utility build/offline tests on source snapshot `260f884`. The installed image was built locally when HEAD was `2a6e82d` with the `phy-diag` defaults now committed in that snapshot; the local and hosted app/bootloader hashes differ. Normalized SDKCONFIG values and parsed descriptor content match, but cross-host byte identity is not established and the hosted image was not flashed. See [the build comparison receipt](evidence/phy-diag-build-comparison.json).

## Board A physical qualification — current `phy-diag` image (2026-11-28)

Board A's verified diagnostic-profile app has SHA-256 `75a5024ac251db04f9a483c4b14bed6d4d7d4a0be97c067f9e7641c800c7ded9`. The bootloader, partition table and application hashes are recorded in the [install receipt](evidence/hardware/board-a-phy-diag-reflash-com22-20261128.json). A monitor-triggered USB Serial/JTAG reset left the S3 in ROM DOWNLOAD; a physical RESET press without BOOT started the app. Windows then enumerated the UAC composite device and HID on the same PnP container as the selected stereo render and capture endpoints. The device identity was privately matched to COM22; raw identifiers are withheld. A second UAC device was visible but did not match the Board A/HID container and was excluded from these tests.

| Board A trial | Result | Measured evidence |
| --- | --- | --- |
| [UAC2 enumeration and format](evidence/physical/windows-com22-uac-physical-reset-20261128.json) | **PASS** | Windows USB Audio 2.0 class driver, no vendor audio driver. Stereo PCM16/48 kHz exact support in shared and exclusive WASAPI; selected PnP container associates render, capture and HID. Compiled descriptor 261 bytes; USB wire capture NOT-RUN. |
| [Identity, exclusive, 40 ms request, 4 s](evidence/physical/board-a-com22-diag-identity-exclusive-40ms-4s-capture-2/result.json) | **PASS** | 168,000 compared frames, zero mismatches, gaps, overlaps or steady-state underflow. |
| [Identity, exclusive, 40 ms request, 180 s](evidence/physical/board-a-com22-diag-identity-exclusive-40ms-180s/result.json) | **PASS** | 8,616,000 compared frames (179.5 s), zero mismatches, gaps, overlaps, event timeouts, steady underflow or stale frames. Playback-stop-boundary and post-playback underflow were 1,632 and 11,424 frames, retained separately by the evaluator. |
| [Identity, exclusive buffer sweep](evidence/physical/board-a-com22-diag-identity-exclusive-10ms-180s/result.json) | **PASS at 10 ms requested** | 20 ms/4 s, 10 ms/4 s, 10 ms/12 s and 10 ms/180 s all passed exact PCM. The 180 s run compared 8,616,000 frames; zero mismatches, capture position gaps/overlaps, event timeouts, or steady underflow/stale/drop/invalid-byte deltas. Ring high-water was 240 frames. Stop-boundary/post-playback underflow: 1,344/11,616 frames, retained separately. Less than 10 ms was not tested. |
| [Waveshaper](evidence/physical/board-a-com22-diag-waveshaper-exclusive-40ms-12s/result.json) and [120 ms delay](evidence/physical/board-a-com22-diag-delay-exclusive-40ms-12s/result.json), exclusive 12 s | **PASS** | Each compared 552,000 frames with zero mismatches against an independent host integer reference. |
| [Stereo synth capture](evidence/physical/board-a-com22-diag-synth-capture-exclusive-40ms-5s/result.json), exclusive capture-only 5 s | **PASS** | 240,000 frames captured; 237,600 generated; left/right measured tones 262.5/392.5 Hz; no capture-position gap/overlap, discontinuity or event timeout. |
| Routing, gain and mute, exclusive 4 s each | **PASS** | Swap, left-to-both, right-to-both, mono-sum and 50% gain each matched 168,000 frames exactly; mute matched its exact-silence reference. Fresh HID acknowledgements matched each request. See `board-a-com22-diag-control-*/result.json`. |
| [Identity/unmuted restoration](evidence/physical/board-a-com22-diag-identity-restore-exclusive-40ms-4s/result.json) | **PASS** | Fresh HID status confirms identity route, 100% gain, mute off, USB mounted and not suspended. |

The 10 ms exclusive sweep host-side QPC estimates were 31.393 ms (4 s), 31.3462 ms (12 s), and 31.3558 ms (180 s); the 20 ms/4 s estimate was 42.1574 ms. The 40 ms run estimates were 61.9308 ms (4 s) and 62.1569 ms (180 s); waveshaper/delay were 62.0588/62.0032 ms. These include Windows, driver and endpoint buffering and do not measure USB frame time, firmware-only latency or acoustic/electrical roundtrip latency. Requested WASAPI buffer duration is not itself measured latency.

| Board A shared-mode trial | Result | Measured evidence |
| --- | --- | --- |
| [Shared, default capture path, 40 ms request, 12 s](evidence/physical/board-a-com22-diag-identity-shared-40ms-12s/result.json) | **FAIL exact qualification** | Correct Board A PnP association and PCM16 stereo/48 kHz formats opened. 586,080 frames captured; no initial source correlation, one WASAPI data-discontinuity flag, and zero device-position gaps/overlaps. Zero frames could be admitted to exact identity comparison. |
| [Shared, raw capture, 40 ms request, 12 s](evidence/physical/board-a-com22-diag-identity-shared-raw-40ms-12s/result.json) and [repeat](evidence/physical/board-a-com22-diag-identity-shared-raw-40ms-12s-repeat/result.json) | **FAIL strict exactness** | Both runs compared 552,000 frames; each had 412,970 mismatched scalar samples, max error 2 LSB, RMS error 0.678869 LSB, one discontinuity flag, and zero device-position gaps/overlaps. Host QPC estimates were 32.6931/32.6999 ms. Repeated low-level error is consistent with a shared-path conversion/processing difference, but its Windows/driver/endpoint cause is not isolated. |

These host-side latency estimates include Windows, driver and endpoint buffering. They are not USB-frame, firmware-only or calibrated electrical/acoustic latency. The requested 10/20/40 ms WASAPI buffer is a host API setting, not a measurement of device roundtrip latency. Shared-mode exact identity failed on Board A and remains an open compatibility limitation. USB suspend/resume, cable reconnect, playback-only operation and DAW routing also remain open.

The read-only Board A `USB_PHY_SEL` value is `0`. This field selects the internal PHY's default route; it is not a UAC enable fuse. Board A's current UAC enumeration demonstrates the firmware's runtime route to USB-OTG. Windows also shows a different, unassigned UAC device; its physical board and eFuse state are unknown, so it may be the previously observed device but is not attributed. No eFuse was written.

## Earlier selected-endpoint campaign (silicon attribution unresolved)

The following trial set used the earlier DSP application `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa` from source `1d7596a59e0f98ae061f6e8ca0fd2f2958a860f7`. Its recorded no-UAC PnP snapshot followed a reset that left the chip in ROM DOWNLOAD and is superseded by the Board A result above. The audio tests below remain valid for the selected UAC device but were not uniquely silicon-correlated at the time; do not conflate them with the new COM22-matched tests.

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

The older exclusive, shared, DSP, synth and control measurements below are retained as historical evidence from a selected endpoint whose silicon identity was unresolved at the time. The first post-reflash PnP snapshot showed no UAC/HID because the USB Serial/JTAG monitor reset had left the S3 in ROM DOWNLOAD mode; the later physical RESET result and COM22-matched Board A trials above supersede that interpretation. Do not use those historical endpoint trials as evidence for Board A's current gates.

A Windows evaluator defect initially rejected valid firmware DSP mode values 2–4 because its HID parser accepted only 0–1. The parser now accepts modes 0–4 and rejects 5; the offline self-check covers the full range. Later fresh HID reports confirmed waveshaper and delay mode. Initial inconclusive/no-run attempts remain as evaluator-defect evidence and are not firmware transport failures.

## Descriptor and Windows enumeration evidence

The [descriptor evidence](evidence/phy-diag-descriptor-evidence.json) is extracted from the compiled ELF. It is not a USB wire capture. The current Board A configuration is 261 bytes with four interfaces, a UAC2 clock, playback and capture terminals, alternate settings, explicit playback feedback, and an optional HID diagnostic interface:

| Endpoint | Function | Compiled maximum packet size |
| --- | --- | ---: |
| `0x01` OUT | Host playback to device | 196 bytes per USB frame |
| `0x81` IN | Explicit playback feedback | 4 bytes per USB frame |
| `0x82` IN | Device capture to host | 196 bytes per USB frame |
| `0x83` IN | Optional HID diagnostics | 64 bytes per USB frame |

Stereo PCM16 payload is 192 bytes per millisecond in each direction; 196 bytes leaves room for one extra stereo frame. Windows enumerated the COM22-matched Board A render/capture endpoints and optional HID; shared and exclusive WASAPI opened PCM16 stereo/48 kHz, while exact identity passed only in exclusive mode. The selected interfaces share a Windows PnP `ContainerId`, which is endpoint association evidence, not an independently captured USB parent chain. The [current Windows receipt](evidence/physical/windows-com22-uac-physical-reset-20261128.json) records this boundary. No USBPcap/USBView trace is available, and no USB capture driver was installed.

The current COM22 UAC identity is privately matched to Board A, and its selected render, capture and HID endpoints share a PnP container. Espressif documents that USB-OTG and USB Serial/JTAG share the internal S3 PHY, which firmware can route at runtime; `USB_PHY_SEL` is a default-route eFuse rather than a UAC enable bit. Board A and the other identified chip at COM23 both read `USB_PHY_SEL=0`; Board A nevertheless enumerated UAC after the application booted. Windows also shows a distinct UAC device which is not matched to either selected Board A endpoint; its board and eFuse state are unknown. No eFuse was written. References: [Espressif USB PHY overview](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_phy.html), [USB-OTG download guide](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_otg.html), and [ESP-IDF USB-OTG console limitations](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-otg-console.html).

## Boards, private backup and recovery

Board A was identified as ESP32-S3 QFN56 revision 0.2 with XMC 4 MiB flash and 2 MiB PSRAM in pre-write inspection. Its original 4 MiB contents remain backed up privately from the first install; no new backup was taken for this update, per owner direction. The current `phy-diag` application SHA-256 is `75a5024ac251db04f9a483c4b14bed6d4d7d4a0be97c067f9e7641c800c7ded9`; esptool verified its bootloader, partition-table and app writes in [the install receipt](evidence/hardware/board-a-phy-diag-reflash-com22-20261128.json). No eFuses were written. During the earlier COM25 ROM session, a candidate write occurred on the selected S3 after the owner directed flashing it; that chip did not match Board A's private allowlist. The identified other S3 remains available on COM23 with `USB_PHY_SEL=0`; its flash/profile were not revalidated during this campaign. A separate unassigned UAC device is present, but it was not selected or modified.

The read-only receipts show `USB_PHY_SEL=0` for Board A and the identified COM23 chip. This fuse controls the default internal-PHY route; `0` does not prevent firmware from switching the shared PHY to USB-OTG at runtime. Board A's current UAC enumeration confirms runtime routing. The second UAC device in Windows has not been correlated to a COM port or physical board, so its eFuse state is unknown and it may be the previously observed device. No fuse state was inferred from enumeration alone.

When a UAC profile is running, it owns the native PHY, so the COM assignment may disappear. The earlier no-UAC observation is now understood: the USB Serial/JTAG monitor reset had left COM22 in ROM DOWNLOAD mode; a physical RESET without BOOT launched the application and Windows enumerated UAC/HID. To install another profile, use Board A's BOOT/RESET controls to enter ROM download mode, then identify the newly enumerated native Serial/JTAG COM port. The identity helper performs read-only chip and flash checks and stores the Board A chip identity only in a private file outside the repository. The guarded installer compares that private allowlist before any write, requires the pinned clean IDF checkout and committed matching profile receipts, takes and hashes a full-flash backup, checks read-only security state, writes standard images, and verifies exact readback. It fails closed if the selected chip is not the recorded Board A.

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
| Pinned firmware build | PASS local and hosted | Hosted baseline, mic-1ms and phy-diag passed on `260f884`; the installed local `phy-diag` application SHA is `75a5024ac251db04f9a483c4b14bed6d4d7d4a0be97c067f9e7641c800c7ded9` (see exact receipt for the full value and artifact comparison). Hosted app/bootloader bytes differ; descriptor and normalized config values match. |
| Numerical identity and buffering tests | PASS local and hosted on source `2a6e82d` | Exhaustive PCM16 identity, frame-aligned ring, randomized/concurrent buffering, lifecycle, DSP reference, synth and USB PHY patch regression. |
| Descriptor validation | PASS compiled ELF; on-wire capture NOT-RUN | 261-byte descriptor evidence; no USBPcap/USBView trace. |
| Windows utility build and offline tests | PASS local and hosted on `2a6e82d` | Release build: 0 warnings/errors. Self-check accepts modes 0–4, rejects 5, verifies route/gain/mute references, and passes 36 negative checks. |
| Physical Windows UAC enumeration | PASS on Board A | Windows USB Audio 2.0 class driver enumerated stereo render/capture and HID on the COM22-matched device. No vendor audio driver. |
| Stereo playback | PASS on Board A | Exact exclusive full-duplex identity for 180 s demonstrates host playback reached the device. Playback-only lifecycle trial remains NOT-RUN. |
| Stereo capture | PASS on Board A | Exact exclusive duplex and separate synth capture at PCM16 stereo/48 kHz. |
| Simultaneous duplex | PASS on Board A | Exact comparison over 8,616,000 active frames (179.5 s). |
| Exact digital identity | PASS exclusive / FAIL shared exactness on Board A | Exclusive 4 s, 12 s and 180 s at requested 10 ms: zero mismatches. Shared raw capture repeated 412,970 scalar mismatches at max 2 LSB and one discontinuity flag; default shared capture could not correlate. Cause is unresolved. |
| Sustained streaming | PASS on Board A at 10 ms requested WASAPI buffer | 8,616,000 compared frames; zero mismatches, steady underflow/stale/drop/invalid-byte deltas, position gaps/overlaps, or event timeouts. Stop/post-playback counter increments are recorded separately. No buffer below 10 ms was tested. |
| Stream stop/restart and lifecycle recovery | PARTIAL | Stream starts/stops, control mode changes and physical reset startup pass. Cable disconnect/reconnect and suspend/resume NOT-RUN. |
| Useful onboard DSP effect | PASS on Board A | Waveshaper and delay each matched independent integer references for 552,000 frames with zero mismatches. |
| Internally generated instrument | PASS on Board A | Stereo synth capture generated 237,600 frames; left/right measured tones 262.5/392.5 Hz; no position discontinuity. |
| Gain/mute/channel-routing acceptance | PASS on Board A | Swap, left/right-to-both, mono-sum and 50% gain each matched 168,000 frames exactly; mute matched exact silence; fresh HID acknowledgements passed. |
| DAW endpoint routing | NOT-RUN | No DAW trial. |
| Native ASIO | NOT-CLAIMED | UAC enumeration does not imply ASIO support. |
| Wireless expansion | OPTIONAL / NOT-RUN | No wireless work; it is not required for this specimen. |

Board A's COM22 identity was privately allowlist-matched. The current `phy-diag` app, bootloader and partition table were written and hash-verified on COM22 with no new backup per owner instruction; the original private prewrite image remains preserved outside the repository. The application is now running as UAC2/HID, so its Serial/JTAG COM port is absent while it owns the PHY. A physical RESET without BOOT starts the app; the USB Serial/JTAG monitor reset instead returns the ROM to DOWNLOAD mode. The current COM23 device is the non-Board-A S3; its current application hash/profile was not revalidated. An earlier owner-authorized COM25 session wrote a candidate to a non-Board-A chip, but its COM25-to-current-COM23 physical correlation is not established; that write is not used as Board A evidence. A separate UAC device is present but unassigned. Keep PR #23 Draft/HOLD; do not merge automatically.
