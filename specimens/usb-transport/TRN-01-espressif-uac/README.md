# TRN-01 — ESP32-S3 UAC2 stereo duplex

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)
**Candidate PR:** [#23 — Draft/HOLD](https://github.com/techrote/USBaudio-ESP32S3/pull/23)
**Disposition:** Board A enumerates as a native USB Audio 2.0 device and has passed exact exclusive duplex, DSP, synth and control tests. PR #23 remains Draft/HOLD while shared-mode exactness, reconnect/suspend, DAW routing and other open gates are resolved.

TRN-01 is an ESP32-S3 USB full-speed UAC2 specimen for 48 kHz stereo PCM16 playback and capture. It routes host audio through an internal digital frame ring, offers deterministic generated PCM, and includes a waveshaper, bounded delay, stereo synth and optional HID controls. It needs no ADC, DAC, external codec, serial PCM path or proprietary audio driver. HID is for diagnostics and controls; ordinary USB audio operates without the utility.

## Current firmware and physical result

The current Board A image is the reproducible `phy-diag` profile from source commit `2a6e82d650f3a192ec5a9a671f494b4a12b23b9a`. It is the mic-1ms DSP candidate with USB PHY error propagation and a secondary USB Serial/JTAG console. Its app SHA-256 is `75a5024ac251db04f9a483c4b14bed6d4d7d4a0be97c067f9e7641c800c7ded9`; the installed bootloader and partition table hashes are in [the build receipt](evidence/phy-diag-build.json) and [COM22 install receipt](evidence/hardware/board-a-phy-diag-reflash-com22-20261128.json).

Windows enumerated Board A as USB Audio 2.0 plus the optional TRN-01 HID interface after a physical RESET without BOOT. Render, capture and HID shared the selected PnP container, and Windows opened stereo PCM16/48 kHz in exclusive WASAPI. The app's compiled configuration descriptor is 261 bytes; a separate USB wire capture was not made. A second, unassigned UAC device is also present in Windows and was excluded from Board A trials.

At a requested 10 ms exclusive WASAPI buffer, the 180-second identity run compared 8,616,000 frames (179.5 seconds) with zero mismatches, capture-position gaps or overlaps, capture timeouts, or steady-state underflow/stale frames. Short runs at 20 ms and 10 ms also passed; buffers below 10 ms were not tested. The 10 ms trial's host-side QPC roundtrip estimate was 31.3558 ms. This estimate includes Windows, driver and endpoint buffering and is not USB-frame or firmware-only latency. A separate 40 ms trial passed for 180 seconds as well.

Board A waveshaper and 120 ms delay each matched independent host references across 552,000 frames. The synth capture contained 237,600 generated frames, with measured channel tones of 262.5 Hz and 392.5 Hz. Swap, left-to-both, right-to-both, mono-sum, 50% gain and mute passed fresh HID acknowledgement and exact reference checks. Shared-mode tests opened the same endpoints and format but did not pass strict identity: raw capture repeated a stable small error (maximum 2 LSB) and one Windows discontinuity flag; the default shared capture path could not establish an initial correlation. The device has been restored to identity route, 100% gain and unmuted state.

See [QUALIFICATION.md](QUALIFICATION.md) for the current gate matrix, limitations and historical trials. Machine-readable state is in [qualification.json](evidence/qualification.json); raw PCM/WAV captures, block metadata and results are under [evidence/physical](evidence/physical). The current Windows/PnP and stream evidence is summarized in [the physical reset receipt](evidence/physical/windows-com22-uac-physical-reset-20261128.json).

## eFuse and reset findings

Board A's read-only `USB_PHY_SEL` value is `0`. Its UAC2 device still enumerates after firmware routes the shared internal PHY to USB-OTG at runtime, so that eFuse is not required to enable UAC. Windows also shows a distinct UAC device whose physical board and eFuse state are unassigned; it may be the previously observed device, but no attribution is claimed.

The earlier “no UAC” observation followed a USB Serial/JTAG monitor reset that left COM22 in ROM DOWNLOAD mode. A physical RESET without BOOT launched the application and the UAC device took over the PHY, so COM22 disappeared as a Serial/JTAG port. To enter recovery/flash mode, hold BOOT, tap RESET, then release BOOT. No eFuse was written. The current COM23 device reads `USB_PHY_SEL=0`; its current application hash was not revalidated. An earlier owner-authorized COM25 session wrote a candidate image to a different S3 that failed the private Board A identity match, so it is not attributed to Board A or used as Board A evidence.

## Build

Pinned dependencies are ESP-IDF v5.5.6 (`880a203ae603d08a94d06aa01e0d6761958e5e9e`), Espressif `usb_device_uac` 1.3.2 and TinyUSB `0.19.0~3`; see [dependencies.lock](firmware/dependencies.lock). On Windows with the pinned ESP-IDF install:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
cmd /d /c build.cmd baseline
cmd /d /c build.cmd mic-1ms
cmd /d /c build.cmd phy-diag
cmd /d /c build.cmd perf-control
cmd /d /c build.cmd perf-report3
cmd /d /c build.cmd perf
cmd /d /c build.cmd perf-boundary
cmd /d /c build.cmd syn-r1
cmd /d /c build.cmd syn-r2
cmd /d /c build.cmd syn-r3
```

## SYN-PHY-001 renderer profiles

The TRN-01 project now has compile-time `syn-r1`, `syn-r2` and `syn-r3` renderer profiles. Each uses the same TRN-01 USB descriptors, UAC callbacks, frame accounting, HID controls and lifecycle generations as the baseline; only the PCM render function changes. R1 preserves the eight-voice phase-modulation score, R2 preserves Fault Toaster, and R3 preserves Arcing Toaster in the Bath. A lifecycle generation change resets the selected renderer explicitly, so a callback timing gap is not used as the stream lifecycle signal. Route, gain and mute are still applied by the common transport after rendering. The default build remains the built-in TRN-01 profile.

Hosted IDF CI builds each renderer as a separate profile and checks the active Kconfig choice before accepting the build. The native renderer regression test compares one 20 ms render against two 10 ms callback renders, checks bit-exact reset repeatability, rejects partial stereo frames, and verifies non-silent output remains below full scale. These are build/host results only. The three profiles have **not** been installed or physically qualified; the current Board A firmware is unchanged.

## Callback-budget diagnostic profile

The `perf-control`, `perf-report3`, `perf` and `perf-boundary` profiles share the 48 kHz stereo PCM16 transport, 1 ms capture callback, microphone task pinned to core 1, fixed 240 MHz CPU clock and disabled power management. They form a matched build ladder: `perf-control` disables telemetry, `perf-report3` enables only HID Feature report 3, `perf` enables reports 3 and 4, and `perf-boundary` adds Report 5. Hosted CI checks the effective configuration and compiled HID Feature layouts, and compares application, ELF and ESP-IDF static size reports. The comparison attributes Report 3 against control, Report 4 against Report 3, and Report 5 against `perf`. It measures static image/link-map size only; it does not measure runtime CPU cost, USB delivery or streaming continuity. The Windows utility reads reports 3/4 and optionally 5 with `trn01-uac perf --hid-id <exact HID path>`; firmware without Feature report 5 returns an unavailable/NOT-RUN diagnostic without changing the Report 3 audio verdict. Resetting HID counters clears the timing snapshots. Cross-core callback samples are excluded and flagged because the ESP32-S3 cycle counter is core-local. Report 3's elapsed cycles include interrupt and higher-priority preemption, so they are not exclusive CPU time. Its additional callback-to-metrics-lock-entry observation includes lock acquisition delay and preemption but stops before counter and histogram updates. Deadline classification therefore uses a lower-bound service estimate that excludes the rest of metrics collection and callback return. Service utilization is rounded up to the next whole permille, so any positive overrun is reported above the `<=1000` bin instead of being truncated into it. The reports saturate wire-format fields and set a flag; the host returns INCONCLUSIVE for saturation and withholds affected percentiles. No host or physical timing measurements are claimed.

#### Hosted static footprint result

The exact-source hosted comparison passed on source commit `f845fa491a7075d48af174342f74ee83e3cc29f0` in [qualification run 47235770053](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47235770053), using ESP-IDF v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`. All nine firmware profile builds and compiled-descriptor checks passed, along with native audio-core tests, the Windows utility build/self-check, and all nine static-comparison oracle cases. The [machine-readable comparison](evidence/perf-report4-static-footprint-47235770053.json) records the exact application, ELF, sdkconfig and ESP-IDF size-report hashes; its test receipt is [here](evidence/perf-report4-static-footprint-tests-47235770053.json). The Actions artifact was `trn01-static-footprint-47235770053` (SHA-256 `ca307e894d184925c4664c98f99f03602f6cf1a8cebe369f116771d3e34d2ef9`).

| Profile step | Application image delta | `idf.py size total_size` delta | Flash code | Flash read-only data | DIRAM BSS | IRAM delta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Report 3 vs `perf-control` | +1,152 B | +1,160 B | +1,096 B | +64 B | +72 B | 0 B |
| Report 4 vs Report 3 | +816 B | +816 B | +784 B | +32 B | +104 B | 0 B |

The compiled HID report descriptor grows by 8 bytes for each 480-bit feature report: 31 bytes with telemetry disabled, 39 with Report 3, and 47 with Reports 3 and 4. All three builds use the same configured 16,384-byte IRAM region; the ESP-IDF summary reports 16,384 bytes occupied in every profile. These are hosted static-link results and image-size deltas. They do not measure callback CPU overhead, heap use during streaming, on-wire delivery, PCM continuity or physical-board behavior; those gates remain NOT-RUN.

### HID Feature report 4: protocol v1

Report ID `4` contains a fixed 60-byte payload. Offsets below start at the payload's version byte and exclude the HID report-ID prefix. All multi-byte integers are unsigned little-endian values.

| Offset | Size | Field | Meaning |
| ---: | ---: | --- | --- |
| 0 | 1 | `version` | Protocol version, currently `1`. |
| 1 | 1 | `core_mask_and_flags` | Bits 0–1 mark cores observed at callback start; bit 4 marks saturation; bit 7 marks a cross-core transition that was excluded and rebased. Other bits are reserved. |
| 2 | 2 | `cpu_mhz` | Configured CPU frequency in MHz. |
| 4 | 4 | `sample_rate_hz` | Audio sample rate. |
| 8 | 4 | `nominal_interval_cycles` | Nominal callback interval in CPU cycles; 240 MHz × 1 ms is 240,000 cycles. |
| 12 | 4 | `interval_count` | Number of accepted same-core, same-lifecycle intervals. |
| 16 | 4 | `min_interarrival_cycles` | Minimum accepted callback-start interval; zero when no interval is available. |
| 20 | 4 | `max_interarrival_cycles` | Maximum accepted callback-start interval. |
| 24 | 4 | `max_absolute_deviation_cycles` | Largest absolute difference between an accepted interval and nominal. |
| 28–59 | 32 | `interval_histogram[8]` | Eight little-endian `uint32` counts, one per ratio bucket below. |

Each histogram sample is the difference between consecutive callback-entry CCOUNT values divided by `nominal_interval_cycles`, expressed in permille. The inclusive upper-bound buckets are `<=750`, `<=900`, `<=975`, `<=1025`, `<=1100`, `<=1500`, `<=2000`, and `>2000` permille. Reported percentiles use bucket upper bounds, so they are estimates rather than exact quantiles. The first callback after a counter reset or lifecycle-generation change seeds the next interval baseline and is not counted. Only same-core intervals are measured; cross-core transitions set bit 7 and rebase without subtracting core-local CCOUNT values. Unsigned subtraction handles one 32-bit CCOUNT wrap, but a gap of a full counter period is ambiguous (about 17.9 seconds at 240 MHz). Bucket thresholds are precomputed during initialization/reset, leaving at most seven 32-bit comparisons in the callback's locked interval update; this is a source-level optimization, not a measured cycle reduction. This is callback-start cadence only: it does not measure task-wake/release jitter, USB SOF timing, host timing, or USB delivery.

### Report 4 v2 software qualification

Report 4 v2 now marks and excludes a zero same-core modulo CCOUNT delta because it can represent a complete 32-bit counter period. The Windows utility accepts v1 and v2 reports; it reports legacy v1 zero-minimum snapshots as ambiguous and does not turn ambiguity into a passing telemetry verdict. A complete CCOUNT period that aliases to a nonzero delta remains undetectable. This telemetry is diagnostic only and does not change the audio verdict.

Both `perf` and `perf-control` were rebuilt from a staged local source snapshot with ESP-IDF 5.5.6 and Python 3.12.10. Their build, descriptor and sdkconfig checks passed. The local receipt records the base commit, toolchain, profile settings and exact artifact hashes in [the Report 4 v2 build receipt](evidence/perf-report4-v2-build-receipt.json). It also discloses that the dirty-source manifest for that staged snapshot was not retained and cannot be recomputed. The exact committed candidate will be rebuilt by hosted CI after this update is pushed.

### HID Feature report 5: caller-boundary elapsed time v1

Report ID `5` has a fixed 60-byte payload, enabled only in the additive `perf-boundary` profile. Its fields are version and flags at offsets 0–1; CPU MHz at 2; sample rate at 4; nominal callback interval cycles at 8; valid sample count and callback-error return count at 12 and 16; minimum and maximum caller-boundary elapsed cycles at 20 and 24; and eight little-endian histogram counts at 28–59. Histogram upper bounds are `<=100`, `<=250`, `<=500`, `<=750`, `<=1000`, `<=1500`, `<=2000`, and `>2000` permille of the nominal interval. The Windows tool reports percentile bucket upper bounds as estimates.

The pinned microphone task samples core ID and CCOUNT immediately before invoking `user_cfg.input_cb`, then samples them immediately after that call returns. The elapsed value is unsigned 32-bit CCOUNT subtraction in the same pinned task. It includes preemption during the callback and is caller-boundary elapsed time; it is not exclusive CPU time and says nothing about USB delivery. Callback error returns are included in elapsed timing and counted separately. Samples crossing a core or lifecycle/reset generation are discarded and flagged. Report 5 bit 6 records that at least one generation-crossing callback was excluded; that cumulative flag makes the snapshot `INCONCLUSIVE` even when other valid samples exist. One CCOUNT wrap is handled; zero modulo delta is ambiguous and makes the diagnostic inconclusive, while a full-period alias to a nonzero delta cannot be detected. The feature report and `perf-boundary` profile have passed software build/parser/descriptor checks only; physical callback timing, on-wire delivery, and streaming continuity with Report 5 remain NOT-RUN.

On 2026-12-04, `cmd /d /c build.cmd perf-boundary` passed on a clean committed source tree with ESP-IDF 5.5.6, after a full compile of the same firmware sources and a final profile reconfigure/build. The app image is 247,152 bytes (SHA-256 `518c06d342b5192bb0a5a6dcc14c480ad1161a9c42ff1f542e4f853d4e45200e`). Toolchain, SDKCONFIG, bootloader/partition hashes, and compiled descriptor details are in the [Report 5 build receipt](evidence/perf-boundary-build-receipt-e17f641.json) and [descriptor evidence](evidence/perf-boundary-descriptor-evidence-e17f641.json). The follow-up exact-source hosted run passed 13/13 jobs on commit `a2d033f8c2a157c0a5214b874a16f3de2003c78d` ([TRN-01 qualification](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47249673705), [RAG checks](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47249673621)). That follow-up included a workflow-path-only fix after the initial run failed before profile validation. These are software and compiled-descriptor results; no device was flashed, and Report 5 physical timing/on-wire delivery remain NOT-RUN.

Focused callback-metrics CTest passed in Debug and Release; the Release target explicitly undefines `NDEBUG`, keeping its assertion-based checks active. The Windows utility Release build and offline `self-check` passed with 0 warnings and 0 errors. A broader local MSVC native-suite build still fails in the existing `audio_core` target on `vcruntime_c11_stdatomic.h`; the focused callback-metrics target builds and passes. No physical board or serial port was accessed. Physical callback overhead, on-wire delivery, Windows streaming and continuity under this instrumentation remain NOT-RUN.

#### Historical rebuilt local profile comparison

The following local receipt predates the Report 3-only build profile. Its `perf` versus `perf-control` size delta combines Reports 3 and 4 and cannot be used to attribute Report 4 alone. The exact-source hosted workflow now emits the separate three-profile comparison artifact described above.

The local `perf` and telemetry-disabled `perf-control` v2 artifacts have these software build identities:

| Artifact | Size | SHA-256 |
| --- | ---: | --- |
| `perf` application | 246,288 B | `e53defa116b29f0281794d0a6315b0dc9570ac7fd237cadc31e4504361ab63e3` |
| `perf-control` application | 244,304 B | `531ee25d841857360a5233bf75d1eb23e34ac18842a285056c3c32c58548999b` |
| Bootloader | 20,416 B | `6417be4d368fdd4439d07fa0d2693ffd5922aa206c1ed8c9f5e4c358f47374c9` |
| Partition table | 3,072 B | `7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820` |

Both application images passed local `esptool image_info`. Descriptor extraction found the same 261-byte configuration descriptor for both profiles; the HID report descriptor is 47 bytes in `perf` and 31 bytes in `perf-control`, with report 4's 480-bit Feature present only in `perf`. The normalized sdkconfig check passed. These compiled-artifact checks do not establish on-wire behavior.

Static `idf.py size` comparison reports `perf` adds 1,884 Flash Code bytes, 96 Flash Data bytes and 176 DIRAM bytes over `perf-control`; IRAM is 16,384/16,384 bytes in both. The application image delta is 1,984 B. This is the combined static footprint of reports 3 and 4 versus telemetry-disabled control, not runtime cost and not report-4-only attribution. No host timing measurement was made.

The earlier [Report 4 v1 build receipt](evidence/perf-report4-build-receipt.json) and descriptor extracts remain historical evidence for source commit `fc001801b8c7274b0ac1a7931529ad0cc803b217`; they are not on-wire USB captures. Its 8-byte ELF-size metadata correction is recorded in the receipt. The v2 native C test emits and checks golden byte vectors; the Windows offline self-check consumes the same fixture at `firmware/tests/callback-interarrival-golden.txt`.

Historical compiled evidence is retained in [the matched-profile build receipt](evidence/perf-profile-build-receipt.json), [the instrumented profile descriptors](evidence/perf-descriptor-evidence.json), and [the control profile descriptors](evidence/perf-control-descriptor-evidence.json). These pin source revision `f6bd659737f10473f1223eda1655ae21a5f66910`, sdkconfig hashes, toolchains, image hashes, and the earlier HID layout.

The local Windows builds and hosted Linux builds for `perf` and `perf-control` use the same source revision and normalized sdkconfig. Their bootloader and partition images match byte-for-byte. Each app image has exactly 65 differing bytes: the embedded ELF SHA-256 at offset `0xb0`, plus the final 33-byte checksum and validation-hash trailer; all other app bytes match. All eight ELF load segments and fourteen allocated ELF sections match, although hosted ELF files include 140 additional bytes of debug metadata. Both local and hosted images pass `esptool image_info`. The exact hosted artifacts in [PR qualification run 47170186016](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47170186016) are canonical for physical qualification; their hashes and the full comparison are in the [profile build receipt](evidence/perf-profile-build-receipt.json).

The local linker-map comparison shows callback telemetry adds 1,072 bytes to the app image, 1,012 bytes of flash text, 64 bytes of flash read-only data, and 72 bytes of static data/BSS versus `perf-control`. Both profiles report the configured 16,384-byte static IRAM region fully occupied. These are link-time footprint measurements only; runtime CPU overhead and physical streaming continuity remain NOT-RUN. The PR qualification run 47170186016, push qualification run 47170160962, and RAG convergence run 47170186000 passed for source `f6bd659`.

See [renderer port provenance and interface details](INSTRUMENT-PORTS.md).

Hosted push run [46147133067](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46147133067) and PR run [46147145817](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46147145817) passed baseline, mic-1ms and phy-diag builds, descriptor validation, native tests, and the Windows utility checks. The hosted phy-diag app hash differs from the locally built image installed on Board A. Normalized SDKCONFIG values and parsed descriptor content match; the hosted image was not flashed, and cross-host byte identity is not established. See [the local/hosted build comparison](evidence/phy-diag-build-comparison.json) and the build/install receipts for exact hashes.

## Remaining gates

Board A playback-only operation, cable disconnect/reconnect, USB suspend/resume, shared-mode exactness, sub-10 ms buffer stability, on-wire descriptor capture and ordinary DAW routing remain NOT-RUN or unresolved. Shared-mode raw-capture results repeat the same mismatch count and one discontinuity flag; the specific Windows/driver/endpoint processing cause is not isolated. Native ASIO is not claimed. Wireless expansion is optional and not started.
