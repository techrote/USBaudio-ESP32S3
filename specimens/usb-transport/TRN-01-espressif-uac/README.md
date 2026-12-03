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
cmd /d /c build.cmd perf
cmd /d /c build.cmd syn-r1
cmd /d /c build.cmd syn-r2
cmd /d /c build.cmd syn-r3
```

## SYN-PHY-001 renderer profiles

The TRN-01 project now has compile-time `syn-r1`, `syn-r2` and `syn-r3` renderer profiles. Each uses the same TRN-01 USB descriptors, UAC callbacks, frame accounting, HID controls and lifecycle generations as the baseline; only the PCM render function changes. R1 preserves the eight-voice phase-modulation score, R2 preserves Fault Toaster, and R3 preserves Arcing Toaster in the Bath. A lifecycle generation change resets the selected renderer explicitly, so a callback timing gap is not used as the stream lifecycle signal. Route, gain and mute are still applied by the common transport after rendering. The default build remains the built-in TRN-01 profile.

Hosted IDF CI builds each renderer as a separate profile and checks the active Kconfig choice before accepting the build. The native renderer regression test compares one 20 ms render against two 10 ms callback renders, checks bit-exact reset repeatability, rejects partial stereo frames, and verifies non-silent output remains below full scale. These are build/host results only. The three profiles have **not** been installed or physically qualified; the current Board A firmware is unchanged.

## Callback-budget diagnostic profile

The `perf-control` and `perf` profiles share the 48 kHz stereo PCM16 transport, 1 ms capture callback, microphone task pinned to core 1, fixed 240 MHz CPU clock and disabled power management. `perf-control` leaves timing collection off; `perf` enables HID Feature report 3 for elapsed PCM-processing cycles, processed frames, deadline misses and a bounded service-budget histogram, plus optional report 4 for callback-entry interarrival timing. This matched pair exposes any continuity change caused by measurement instrumentation. The Windows utility reads these reports with `trn01-uac perf --hid-id <exact HID path>`. Resetting HID counters also clears both timing snapshots. Cross-core callback samples are excluded and flagged because the ESP32-S3 cycle counter is core-local. Report 3's elapsed cycles include interrupt and higher-priority preemption, so they are not exclusive CPU time. Its additional callback-to-metrics-lock-entry observation includes lock acquisition delay and preemption but stops before counter and histogram updates. Deadline classification therefore uses a lower-bound service estimate that excludes the rest of metrics collection and callback return. Service utilization is rounded up to the next whole permille, so any positive overrun is reported above the `<=1000` bin instead of being truncated into it. Both reports saturate wire-format fields and set a flag; the host returns INCONCLUSIVE for saturation and withholds affected percentiles. No host or physical timing measurements are claimed.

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

### Current software qualification

For the current local source state, pinned ESP-IDF 5.5.6 `perf` and `perf-control` builds PASS; focused native `trn01_callback_metrics_test` PASS; descriptor and normalized sdkconfig checks PASS; and the Windows utility Release build and offline `self-check` PASS. A broader local MSVC native-suite build failed on `<stdatomic.h>` compile errors in the unrelated `audio_core` target; the focused callback-metrics target passed. The compiled receipts and hosted results linked below remain historical evidence for source revision `f6bd659737f10473f1223eda1655ae21a5f66910`; they do not qualify this report 4 implementation. Physical firmware timing telemetry remains NOT-RUN because the serial ports are reserved.

#### Rebuilt local profile comparison

The current local `perf` and telemetry-disabled `perf-control` artifacts have these software build identities:

| Artifact | Size | SHA-256 |
| --- | ---: | --- |
| `perf` application | 246,256 B | `61332e3877859b55dbc5af0abe99df3196519a933939f93c5c0c0519211cdea3` |
| `perf-control` application | 244,304 B | `531ee25d841857360a5233bf75d1eb23e34ac18842a285056c3c32c58548999b` |
| Bootloader | 20,416 B | `6417be4d368fdd4439d07fa0d2693ffd5922aa206c1ed8c9f5e4c358f47374c9` |
| Partition table | 3,072 B | `7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820` |

Both application images passed local `esptool image_info`. Descriptor extraction found the same 261-byte configuration descriptor for both profiles; the HID report descriptor is 47 bytes in `perf` and 31 bytes in `perf-control`, with report 4's 480-bit Feature present only in `perf`. The normalized sdkconfig check passed. These are compiled-artifact checks and do not establish on-wire behavior.

Static `idf.py size` comparison reports `perf` adds 1,864 Flash Code bytes, 96 Flash Data bytes and 176 DIRAM bytes over `perf-control`; IRAM is 16,384/16,384 bytes in both. The application image delta is 1,952 B. This is the combined static footprint of reports 3 and 4 versus telemetry-disabled control, not runtime cost and not report-4-only attribution. These results are software-only; no host timing measurement was made, and physical firmware timing telemetry remains NOT-RUN while the serial ports are reserved.

The report 4 candidate's compiled evidence is in the [report 4 build receipt](evidence/perf-report4-build-receipt.json), the [instrumented descriptor extract](evidence/perf-report4-descriptor-evidence.json), and the [telemetry-disabled control descriptor extract](evidence/perf-control-report4-descriptor-evidence.json). The receipt identifies source commit `fc001801b8c7274b0ac1a7931529ad0cc803b217`, exact local images and descriptor layouts; the ELF extracts are compiled-symbol evidence, not an on-wire USB capture.

Historical compiled evidence is retained in [the matched-profile build receipt](evidence/perf-profile-build-receipt.json), [the instrumented profile descriptors](evidence/perf-descriptor-evidence.json), and [the control profile descriptors](evidence/perf-control-descriptor-evidence.json). These pin source revision `f6bd659737f10473f1223eda1655ae21a5f66910`, sdkconfig hashes, toolchains, image hashes, and the earlier HID layout.

The local Windows builds and hosted Linux builds for `perf` and `perf-control` use the same source revision and normalized sdkconfig. Their bootloader and partition images match byte-for-byte. Each app image has exactly 65 differing bytes: the embedded ELF SHA-256 at offset `0xb0`, plus the final 33-byte checksum and validation-hash trailer; all other app bytes match. All eight ELF load segments and fourteen allocated ELF sections match, although hosted ELF files include 140 additional bytes of debug metadata. Both local and hosted images pass `esptool image_info`. The exact hosted artifacts in [PR qualification run 47170186016](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47170186016) are canonical for physical qualification; their hashes and the full comparison are in the [profile build receipt](evidence/perf-profile-build-receipt.json).

The local linker-map comparison shows callback telemetry adds 1,072 bytes to the app image, 1,012 bytes of flash text, 64 bytes of flash read-only data, and 72 bytes of static data/BSS versus `perf-control`. Both profiles report the configured 16,384-byte static IRAM region fully occupied. These are link-time footprint measurements only; runtime CPU overhead and physical streaming continuity remain NOT-RUN. The PR qualification run 47170186016, push qualification run 47170160962, and RAG convergence run 47170186000 passed for source `f6bd659`.

See [renderer port provenance and interface details](INSTRUMENT-PORTS.md).

Hosted push run [46147133067](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46147133067) and PR run [46147145817](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46147145817) passed baseline, mic-1ms and phy-diag builds, descriptor validation, native tests, and the Windows utility checks. The hosted phy-diag app hash differs from the locally built image installed on Board A. Normalized SDKCONFIG values and parsed descriptor content match; the hosted image was not flashed, and cross-host byte identity is not established. See [the local/hosted build comparison](evidence/phy-diag-build-comparison.json) and the build/install receipts for exact hashes.

## Remaining gates

Board A playback-only operation, cable disconnect/reconnect, USB suspend/resume, shared-mode exactness, sub-10 ms buffer stability, on-wire descriptor capture and ordinary DAW routing remain NOT-RUN or unresolved. Shared-mode raw-capture results repeat the same mismatch count and one discontinuity flag; the specific Windows/driver/endpoint processing cause is not isolated. Native ASIO is not claimed. Wireless expansion is optional and not started.
