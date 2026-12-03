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

The `perf-control` and `perf` profiles share the 48 kHz stereo PCM16 transport, 1 ms capture callback, microphone task pinned to core 1, fixed 240 MHz CPU clock and disabled power management. `perf-control` leaves timing collection off; `perf` enables HID Feature report 3 with elapsed PCM-processing cycles, processed frames, deadline misses and a bounded service-budget histogram. This matched pair exposes any continuity change caused by measurement instrumentation. The Windows utility reads the report with `trn01-uac perf --hid-id <exact HID path>`. Resetting HID counters also clears the performance snapshot. Cross-core callback samples are excluded and flagged as INCONCLUSIVE because the ESP32-S3 cycle counter is core-local. Elapsed cycles include interrupt and higher-priority preemption, so they are not exclusive CPU time. The additional callback-to-metrics-lock-entry observation includes lock acquisition delay and preemption but stops before counter and histogram updates. Deadline classification therefore uses a lower-bound service estimate that excludes the rest of metrics collection and callback return. Service utilization is rounded up to the next whole permille, so any positive overrun is reported above the `<=1000` bin instead of being truncated into it. Firmware counters saturate at their wire-format limits and set a saturation flag; the host then returns INCONCLUSIVE and withholds histogram percentiles. These firmware callback estimates do not report callback-arrival jitter, host scheduling, or confirmed USB delivery. Physical results remain NOT-RUN until both profiles are installed and measured on an identified board.

Local compiled evidence is retained in [the matched-profile build receipt](evidence/perf-profile-build-receipt.json), [the instrumented profile descriptors](evidence/perf-descriptor-evidence.json), and [the control profile descriptors](evidence/perf-control-descriptor-evidence.json). These pin source revision `f6bd659737f10473f1223eda1655ae21a5f66910`, sdkconfig hashes, toolchains, image hashes, and HID layout.

The local Windows builds and hosted Linux builds for `perf` and `perf-control` use the same source revision and normalized sdkconfig. Their bootloader and partition images match byte-for-byte. Each app image has exactly 65 differing bytes: the embedded ELF SHA-256 at offset `0xb0`, plus the final 33-byte checksum and validation-hash trailer; all other app bytes match. All eight ELF load segments and fourteen allocated ELF sections match, although hosted ELF files include 140 additional bytes of debug metadata. Both local and hosted images pass `esptool image_info`. The exact hosted artifacts in [PR qualification run 47170186016](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47170186016) are canonical for physical qualification; their hashes and the full comparison are in the [profile build receipt](evidence/perf-profile-build-receipt.json).

The local linker-map comparison shows callback telemetry adds 1,072 bytes to the app image, 1,012 bytes of flash text, 64 bytes of flash read-only data, and 72 bytes of static data/BSS versus `perf-control`. Both profiles report the configured 16,384-byte static IRAM region fully occupied. These are link-time footprint measurements only; runtime CPU overhead and physical streaming continuity remain NOT-RUN. The PR qualification run 47170186016, push qualification run 47170160962, and RAG convergence run 47170186000 passed for source `f6bd659`.

See [renderer port provenance and interface details](INSTRUMENT-PORTS.md).

Hosted push run [46147133067](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46147133067) and PR run [46147145817](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46147145817) passed baseline, mic-1ms and phy-diag builds, descriptor validation, native tests, and the Windows utility checks. The hosted phy-diag app hash differs from the locally built image installed on Board A. Normalized SDKCONFIG values and parsed descriptor content match; the hosted image was not flashed, and cross-host byte identity is not established. See [the local/hosted build comparison](evidence/phy-diag-build-comparison.json) and the build/install receipts for exact hashes.

## Remaining gates

Board A playback-only operation, cable disconnect/reconnect, USB suspend/resume, shared-mode exactness, sub-10 ms buffer stability, on-wire descriptor capture and ordinary DAW routing remain NOT-RUN or unresolved. Shared-mode raw-capture results repeat the same mismatch count and one discontinuity flag; the specific Windows/driver/endpoint processing cause is not isolated. Native ASIO is not claimed. Wireless expansion is optional and not started.
