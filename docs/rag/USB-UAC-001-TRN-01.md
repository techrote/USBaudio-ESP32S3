---
id: RAG-USB-UAC-001-TRN-01
version: 0.4.0
date: 2026-11-28
status: draft-hold
source_repository: https://github.com/techrote/USBaudio-ESP32S3
source_commit: b8d61347f5cad935a3361f78d8d52ae3d4c362a2
predecessor_source_commit: 8bf823d8479631e30f43f8282ef289e06f68f7cf
candidate: TRN-01
---

# USB-UAC-001 — TRN-01 initial stereo specimen

## USB-UAC-001R — current software and physical evidence

Historical sections below still contain the state as of their recorded source commits. This amendment is the current 2026-11-28 qualification snapshot and supersedes older `NOT-RUN`, erased-flash and pre-install statements.

### USB-UAC-TRN01-PHYSICAL-004 — ENUMERATED / STREAMING NOT QUALIFIED

**Physical observation:** Board A has the baseline image `d1a162aff130f487f2b4e3137efa8c428b604c35306bd9d1c8b9307ff812e055` installed and readback-verified. Its native USB connection enumerated Windows Audio render and capture endpoints plus optional HID diagnostics. Exclusive WASAPI opened both directions at exact stereo PCM16/48 kHz without a vendor audio driver. The selected render, capture and HID functions had matching Windows PnP `ContainerId` values. This establishes Windows function grouping but is not an independently captured USB parent chain. No on-wire descriptor capture is available.

**Exclusive event trials, 40 ms requested WASAPI duration:**

- An 8-second run failed with 529,951 mismatched scalar PCM samples, maximum absolute error 13,095 LSB, and no WASAPI device-position gaps/overlaps. Its original evaluator attributed 48 frames to steady underflow, but the armed HID baseline preceded WASAPI setup. The PCM mismatch is evidence of a failed identity run; that exact counter phase attribution is not relied on.
- Another 8-second run matched 715,274 scalar samples exactly, but compared only 357,637 of 360,000 required active frames (7.4508 of 7.5 seconds). Its former PASS is now `INCONCLUSIVE`; 2,363 frames (49.2 ms) remain unverified. The run reported zero WASAPI device-position gaps/overlaps.
- A 180-second trial failed with 23,113 mismatched scalar samples and two unaligned blocks. The strict comparator covered 8,609,797 of 8,611,200 required active frames. WASAPI device-position gaps/overlaps were zero. The older evaluator's counter phase attribution has the same setup-baseline limitation.

The per-trial raw playback/capture PCM, gzip-compressed capture-position metadata, hashes and redacted structured records are retained in the specimen's `evidence/physical/` directory. Decompress `capture-blocks.json.gz` to restore the exact UTF-8 JSON bytes. No endpoint IDs, container GUIDs, HID paths, user paths or private flash images are published.

**Engineering interpretation:** A 48-frame shortage fits the baseline 10 ms capture task requesting 480 frames while the playback ring has 432 visible frames; the remaining 48 are zero-filled. The ring read snapshots available frames and does not wait for data published just after the snapshot. This is a plausible failure mechanism, not a proven scheduler trigger. TinyUSB's `AUDIO_FEEDBACK_METHOD_FIFO_COUNT` regulates host playback using OUT FIFO occupancy; it does not discipline the application loopback ring or capture task. The device-to-host IN FIFO follows a separate TinyUSB path. There is no instrumentation yet for OUT packet lengths, ring occupancy at read, mic-task wake lateness or IN FIFO depth/packet choice. No oscillator-rate or clock-drift conclusion is established.

**Cadence experiment:** the separately configured `mic-1ms` profile requests 48 frames each millisecond while holding the TinyUSB IN FIFO at 22 maximum packets (4,312 bytes), equal to the 10 ms baseline. Three exclusive Windows trials on its earlier firmware build failed: the 8-second capture had 2,112 mismatched scalar samples at the active-signal tail; the first 12-second capture had 304,806 mismatches; a 12-second repeat had 876,635 mismatches. Windows device-position gaps/overlaps remained zero. In both long trials, HID interval snapshots showed the capture-source callback temporarily delivering about 24,000 frames/s while the 1,024-frame playback ring filled and dropped frames. This is associated evidence for producer starvation/backpressure, not proof of a single scheduler root cause.

### USB-UAC-TRN01-PACING-005 — PINNED BUILD / PHYSICAL NOT RUN

The candidate now includes a fourth version-checked patch for Espressif `usb_device_uac` 1.3.2. The old capture task produced a block and then used `vTaskDelayUntil(MIC_INTERVAL_MS)`, independent of endpoint FIFO consumption. In the corrected source, `tud_audio_tx_done_isr` notifies the producer task only after the staged block has been admitted to the TinyUSB IN FIFO; the task prepares the next complete block on that event and waits indefinitely while a block is pending. Empty or failed source callbacks retain a bounded cadence retry. TinyUSB invokes this audio transfer callback while servicing its device task; the application callback remains out of the hardware ISR.

Both baseline and `mic-1ms` profiles built locally from source `b8d61347f5cad935a3361f78d8d52ae3d4c362a2` with ESP-IDF 5.5.6 and extracted the same 261-byte descriptor shape. The patch application/idempotence regression passed locally. The new baseline image SHA-256 is `4dc68059c51022695281f99672282c1421eddbebd36905ee100bb3477fbd7ff1`; the new `mic-1ms` image SHA-256 is `690116c2bed1cd7339c8460ba580662927031f75209ab7d41684a870e7bee390`. At this evidence point Board A still has the earlier baseline image `d1a162aff130f487f2b4e3137efa8c428b604c35306bd9d1c8b9307ff812e055`. The event-paced correction is not yet installed or physically measured, so it has no accepted continuity or latency result.

**Next experiment:** install the event-paced baseline on Board A, repeat the strict 12-second identity test and extend any exact result to a several-minute run. If loss recurs, instrument the source callback rate, OUT receive sizes, ring occupancy at each read, task wake reason, IN FIFO depth and packet cadence before changing feedback policy.

**Host-side timing:** the 8-second runs estimate 69.02 and 69.47 ms; the 180-second run estimates 71.15 ms from Windows playback position polling and capture packet QPC timestamps. These estimates include Windows/driver/endpoint behavior and are not calibrated hardware latency, USB-frame timing or firmware-only latency. The requested 40 ms WASAPI duration is not the measured roundtrip.

**Evidence:** [current qualification record](../../specimens/usb-transport/TRN-01-espressif-uac/QUALIFICATION.md), [baseline install/readback receipt](../../specimens/usb-transport/TRN-01-espressif-uac/evidence/hardware/board-a-install.json), and the raw trial folders under `specimens/usb-transport/TRN-01-espressif-uac/evidence/physical/`. Board B remains reserved and unmodified.

### USB-UAC-TRN01-BUILD-003 — PROFILED

The baseline remains pinned ESP-IDF v5.5.6 / commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, `usb_device_uac` 1.3.2, TinyUSB 0.19.0~3, Xtensa compiler `esp-14.2.0_20260121`. Baseline app SHA-256 remains `d1a162…e055`. The experimental 1 ms profile has its own `sdkconfig`, build directory, app hash `3d8127121292590f69173229edf61ac1e44085268c9374efadaa72fbab1639ec`, and compiled 261-byte UAC configuration validated against the same interface/endpoint shape. Exact profile build and ELF receipts are separate from baseline receipts. Its build alone does not establish physical improvement.

### USB-UAC-TRN01-HOST-003 — EVALUATOR CORRECTIONS

The Windows tool's strict comparison anchors once to the WASAPI device position and does not re-align later capture blocks. Offline negatives reject a one-frame source drop with continuous device positions and HID samples that are sparse, sequence-gapped or span multiple timing boundaries. Exclusive capture waits for successful `IAudioClient.Start()`, drains packets on stop and counts event-wait timeouts. It requires complete active-signal coverage for an exact-identity PASS; incomplete HID attribution and event timeouts alone are not converted into a steady-state audio FAIL. The updated Release build and synthetic positive/negative checks passed locally; hosted CI must be rerun on the current source commit.

### USB-UAC-TRN01-DEFECT-003 — INTERMITTENT FRAME SHORTAGE

**Confirmed:** baseline physical identity is intermittent: one short run contains extensive PCM mismatches and the 180-second run contains mismatches; a second short run was exact only over an incomplete interval. The former evaluator's `steady underflow` bucket is not treated as precise because its cumulative counter baseline predates WASAPI setup.

**Likely but not proven:** 10 ms mic-task snapshot phase relative to USB OUT callback cadence, potentially combined with relative rate mismatch.

**Corrected evaluator defects:** exclusive capture start race, stop-time queue drain, sparse HID attribution, and block-wise re-alignment that could hide source slips.

**Next experiment:** matched Board A `mic-1ms` A/B, then several-minute sustained exact comparison. The standalone UAC baseline is not yet qualified. DSP, instrument and wireless work remain subordinate.

---

## USB-UAC-001R amendment — historical software and pre-write hardware baseline

This amendment reflected source commit `ad7c26e7a21f8096bbcadaf35429a76238a30ce4`, before the Board A install. It is retained for history and is superseded by PHYSICAL-004 above.

### USB-UAC-TRN01-CORRECTION-002 — PHYSICAL-REPORTED / NO UAC INSTALL YET

**Correction:** a fresh read-only pre-write inspection on 2026-11-28 found that Board A / COM22 flash was not all `0xFF`. It contained a prior ESP-IDF 4.4.7 `arduino-lib-builder` application. A complete 4 MiB private pre-write backup was captured and verified; its contents and hash remain outside the public repository. The former statement that Board A was blank is invalidated. The prior claim that ordinary bootloader/partition-table installation was unauthorized is also superseded: the owner explicitly authorized those standard ESP-IDF image writes for Board A. No write has occurred at the time of this record.

Windows PnP currently identifies COM22 and COM23 as ESP32-S3 native USB Serial/JTAG functions (`VID:PID 303A:1001`), not USB-UART bridges. Board A was read as ESP32-S3 QFN56 revision 0.2 with XMC 4 MiB flash and 2 MiB AP_3v3 PSRAM. Secure boot and flash encryption were disabled; ROM/USB recovery remained available. eFuses were read only. Board B / COM23 is reserved and was not flashed; its current flash contents were not re-read in this mission. No device serial, MAC, private flash data or backup hash is published.

**Evidence boundary:** this is read-only physical identification and flash inspection. It does not show that TRN-01 has booted, enumerated or transported audio. UAC enumeration remains NOT-RUN.

### USB-UAC-TRN01-BUILD-002 — BUILD-REPRODUCED

The corrected firmware source commit is `ad7c26e7a21f8096bbcadaf35429a76238a30ce4`. It builds for `esp32s3` with ESP-IDF v5.5.6 source commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, compiler `xtensa-esp-elf-gcc 14.2.0_20260121`, Python 3.12.10 and esptool 4.14.0. Locked components are `usb_device_uac` 1.3.2, Espressif TinyUSB 0.19.0~3 and `cmake_utilities` 1.4.1.

The committed Windows application is 241,936 bytes, SHA-256 `d1a162aff130f487f2b4e3137efa8c428b604c35306bd9d1c8b9307ff812e055`; the local ELF SHA-256 is `09813751b877c976294f4e2a194f054dac8490e7b32363aeb797f802350d7499`. A stale ignored local `sdkconfig` had set the component playback restart interval to 10 ms while the committed profile specifies 100 ms; the earlier Windows image hash `373c713ea2d148a34cf37f163881e60c9d893ea488ef10a45adaef073d1ea2c9` is superseded. After local configuration alignment, a full 1,071-step build and repeat build produced the same Windows image. The normalized `sdkconfig` hash is `81d45ade93850d1601225eced7e7cfd098d7343d3ed5da510f68d6f99fcec7bb`.

The successful Linux hosted build from commit `add7ba26392c126066b6ceaf320619f68603a4cb` used the same ESP-IDF commit, Xtensa release `esp-14.2.0_20260121`, and normalized `sdkconfig` content, but its application hash was `11897dd812b4c861cae4115ba924d33765d09e197ab55ae4ee12aae9ee65a0a9` and bootloader hash was `0871eb63247ef2dabae2b028a2a9a845f9678a408ca836478e9ab3855ddb1ac9`. Both hosted PR and push runs passed: [push run](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46111166939), [PR run](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46111170955). The cross-host hash difference remains unexplained; only Windows-local repeated-build identity is claimed. The committed Windows hashes above are what the guarded Board A installer checks and writes.

### USB-UAC-TRN01-DESC-002 — BUILD-REPRODUCED-ELF-SYMBOLS

The current ELF contains the same intended 261-byte configuration shape: four interfaces, 93-byte AudioControl collection, OUT `0x01` playback (196 B), feedback IN `0x81` (4 B), capture IN `0x82` (196 B) and HID status IN `0x83` (64 B). Both PCM Type-I descriptors are stereo PCM16 in two-byte subslots, fixed 48,000 Hz. The clock source is fixed-rate and advertises read-only frequency/validity controls. Exact bytes and parser checks are in `evidence/descriptor-evidence.json`; `onWireCapture` remains null.

### USB-UAC-TRN01-CORE-002 — HOSTED NATIVE TEST PASS

The source contains a separate audio core with Q16.16 exact-unity bypass, saturated symmetric non-unity gain, channel routing, mute, a 1,024-frame power-of-two SPSC ring with a per-frame lifecycle epoch, and explicit stream state. Its test source covers all 65,536 PCM16 values in identity mode, representative gain/routing, complete-frame admission, empty/full/overflow/underflow/wraparound, randomized chunks, concurrent producer/consumer traffic and lifecycle stale-data recovery. The local Windows host lacks `pthread.h`, so this native test did not run locally. The first hosted run caught and led to correction of a test expectation error: the wraparound scenario admits frames 5–12, while the assertion expected 4–11. Corrected CTest passed on [hosted run 46110759991](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46110759991).

The pinned UAC component is adapted by four version-checked source patches. They add alternate-setting and mount/suspend/resume/disconnect lifecycle callbacks, invalidate pending capture blocks by generation, avoid overwriting a capture block until consumed, pass playback into the bounded application sink from TinyUSB task context, and wake the capture producer when a staged block is admitted to the IN FIFO. These are source-level corrections that still require physical streaming and scheduling evidence.

### USB-UAC-TRN01-HOST-002 — HOST-REPRODUCED SOFTWARE CHECKS / CI RETRY PENDING

The Windows evaluator's locked restore and Release build pass with .NET SDK 10.0.402, NAudio 3.3.0 and HidSharp 2.6.4; the build reports 0 warnings and 0 errors. Its offline self-check passes determinism, sample correlation/equality, startup-versus-steady counter bucketing and 18 negative cases including corrupt PCM, channel swaps, truncation, inserted/dropped/duplicated frames, silence, wrong endpoint selection and stale/failed/unavailable HID acknowledgement. No audio device or hardware is opened by this self-check. Physical WASAPI remains NOT-RUN.

Hosted run [46110759991](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46110759991) passed the Windows utility build/self-check and the ESP32-S3 target compile. Descriptor extraction failed because the separate shell step invoked system Python, which has no `pip`; the workflow now reactivates the pinned ESP-IDF Python environment before installing the hash-locked parser. The original self-check-field mismatch was also corrected. Hosted descriptor validation is pending another retry; local ELF extraction passed, while on-wire evidence remains absent.

### USB-UAC-TRN01-PHYSICAL-002 — AUTHORIZED / NOT-RUN

Board A installation is authorized and prepared in `firmware/flash.ps1`, which only accepts COM22. It validates the committed build/descriptor receipts and all three artifacts, reidentifies chip and flash, checks read-only security state, rejects concurrent flash/debug processes, makes a new private 4 MiB backup, writes the normal ESP-IDF images, and reads back their hashes. No flash write, eFuse change, driver install or wiring change has happened yet. Board B remains reserved and unprogrammed by this mission.

The next gate is physical installation followed by Windows UAC class binding, endpoint/format/channel inspection, stereo playback and capture, simultaneous duplex, exact identity and channel tests, WASAPI shared/exclusive comparison, latency/drift measurement, sustained streaming and stop/restart/reconnect/recovery. Raw captures and structured results are not available yet. DSP effects, instrument firmware and wireless expansion remain deferred until the single-board audio baseline passes.

The component registry release notes continue to apply: the component documents host-platform compatibility constraints and a single build is not a universal Windows/Linux claim. UAC2 full-speed enumeration does not imply ASIO or DAW success. Relevant primary references: [Espressif usb_device_uac 1.3.2](https://components.espressif.com/components/espressif/usb_device_uac/versions/1.3.2), [pinned USB device guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/peripherals/usb_device.html), [Microsoft USB Audio 2.0 driver documentation](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/usb-2-0-audio-drivers).

---

## Historical v0.1 candidate record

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
