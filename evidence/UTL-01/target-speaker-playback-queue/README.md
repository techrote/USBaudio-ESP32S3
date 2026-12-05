# UTL-01 speaker playback-queue profile

This is a separate UTL-01 comparison image that adds a bounded application-side handoff queue for TinyUSB speaker OUT packets. It retains the UAC2 stereo PCM16/48 kHz descriptors and the V5 lifecycle overlay. The queue uses the existing 2,156-byte payload allocation as 11 slots of up to 196 bytes, with 88 bytes of metadata. It primes 5 ms before making packets available to the consumer.

## Build identity

- Application: `utl01_sequence.bin`, 227,936 bytes
- Application SHA-256: `a542e5cb4817910e7b301cf4df46b4ca4c808874fd629bee9ad8128161c256da`
- ESP-IDF: v5.5.6, `880a203ae603d08a94d06aa01e0d6761958e5e9e`
- UAC component: 1.3.2
- TinyUSB: `0.19.0~3`
- Compiler: Xtensa GCC 14.2.0, `esp-14.2.0_20260121`
- Source tree SHA-256: `387792135ab948b84572d67f1a22e013d814715a2dbb4b978665bfcd1d70ee13`
- Compiled descriptor audit: PASS (ELF extraction; not physical on-wire capture)

The package includes the generated sdkconfig, dependency lock, descriptor audit, build receipt, exact source manifest, toolchain receipt, bootloader and partition-table build artifacts. `PACKAGE-SHA256SUMS` covers every package file except itself. The build receipt's `physical_qualification: NOT-RUN` records status when the package was built; the later installation and physical results are retained separately below.

## Rebuild

From the firmware directory in the pinned ESP-IDF 5.5.6 PowerShell environment:

```powershell
.\build-speaker-playback-queue.ps1
```

The script creates an isolated staged project under `%TEMP%`, stages the specimen root headers, applies and checks the V5 lifecycle and playback-queue overlays, builds in a separate directory, audits compiled descriptors, and writes receipts. The default build profile is not modified.

## App-only installation

When pink-marked Sharpie is in ROM download mode, map its current ROM port from its disappearing UTL device and arriving ROM serial device. Do not infer target identity from a COM number alone. From this directory in the pinned ESP-IDF PowerShell environment:

```powershell
$romPort = "COMxx" # current ROM port mapped to Sharpie
$readback = Join-Path $env:TEMP "utl01-speaker-playback-queue-readback.bin"
python -m esptool --chip esp32s3 --port $romPort --before no_reset --after no_reset write_flash --verify 0x10000 .\utl01_sequence.bin
if ($LASTEXITCODE -ne 0) { throw "application write failed" }
python -m esptool --chip esp32s3 --port $romPort --before no_reset --after no_reset read_flash 0x10000 227936 $readback
if ($LASTEXITCODE -ne 0) { throw "application readback failed" }
Get-FileHash $readback -Algorithm SHA256
```

Verify the readback is 227,936 bytes and has the SHA-256 above, then release BOOT and tap RESET. This writes only the application at `0x10000`; it does not write the bootloader, partition table, or eFuses. COM16 and COM27 are excluded.

## Qualification scope and limits

Offline testing passed before this target build: 91 Python tests, the native C++17 queue suite, and pinned TinyUSB FIFO integration. The queue-profile target build and compiled descriptor audit passed. This does not prove transport continuity.

## Physical install and queue playback campaign — 2026-12-05

Sharpie was app-only written with this package and the readback matched the application SHA-256 above; Blankie was untouched. At campaign close Sharpie remained on the queue profile with its UTL playback, capture and HID endpoints present and playback inactive. The [flash receipt](../physical/playback-queue-install-20261205/flash-receipt.json) records installation. Three PortAudio output-only trials at 48-, 480- and 960-frame blocks passed the host-source check but failed the firmware playback callback oracle with roughly 238k missing/reordered/mismatched frames. The deterministic source passes the Python and C++ offline oracles. The first native renderer attempt timed out due to its own padding/partial-buffer defect and is not a firmware qualification. The corrected renderer offline build passed with zero warnings/errors; its no-device self-test passed 19 assertions.

In the corrected direct exclusive event-driven WASAPI run, the host submitted exactly 480,000 frames through a 480-frame buffer with zero event timeouts; the callback received 479,673 contiguous frames, 327 short at stop. See the [corrected native receipt](../physical/native-wasapi-playback-queue-10s-20261205/sharpie-native-wasapi-queue-10s-trial2.public.receipt.json). Three guard runs submitted all 482,400 frames each (480,000 target + 2,400 guard) with zero event timeouts. All three have **target-prefix PASS** with zero sequence errors and **full-stream FAIL** with 532/385/385 trailing guard frames absent. The deterministic 482,400-frame source oracle passed. See the [campaign summary](../physical/native-wasapi-queue-stop-guard-20261205/campaign-summary.json), [declared protocol](../physical/native-wasapi-queue-stop-guard-20261205/protocol.json), [source oracle](../physical/native-wasapi-queue-stop-guard-20261205/source-oracle.json), [guard receipt 1](../physical/native-wasapi-queue-stop-guard-20261205/sharpie-native-wasapi-guard.public.receipt.json), [guard receipt 2](../physical/native-wasapi-queue-stop-guard-20261205/sharpie-native-wasapi-guard-trial-02.public.receipt.json), and [guard receipt 3](../physical/native-wasapi-queue-stop-guard-20261205/sharpie-native-wasapi-guard-trial-03.public.receipt.json). The initial renderer timeout is in this [failed-attempt receipt](../physical/playback-queue-install-20261205/sharpie-native-wasapi-queue-10s-timeout.public.receipt.json).

The repeated tail-only shortfall follows the stop boundary in the ID 3 experiment: the entire earlier 482,400-frame source passed when followed by another 100 ms of valid frames, while 353 frames were still short at the longer stream's end. The app, readback, Windows UAC enumeration and Feature GET_REPORT pass; the [campaign summary](../physical/queue-diag-id3-guard-20261205/campaign-summary.json) retains all five playback-only trials. Queue and sampled TinyUSB OUT-FIFO counters showed no overflow or backlog, but HID callback diagnostics do not prove USB OUT wire delivery or identify the exact host/transport stop cause. Roundtrip latency and audible output were not measured. Queue and lifecycle generation behavior remains limited to `SET_INTERFACE`; bus reset, unmount, suspend and resume recovery are not qualified. A callback already admitted can finish after stop/restart. Queue saturation can leave data in TinyUSB's overwritable FIFO; the `full_events` counter is not an exact dropped-frame count. These remain explicit follow-up gates, and PR #75 remains Draft/HOLD.
