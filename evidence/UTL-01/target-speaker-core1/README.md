# UTL-01 speaker-core1 comparison image

This package is a controlled scheduling discriminator for the current UTL-01
UAC2 stereo PCM16/48 kHz diagnostic firmware. It changes the UAC speaker worker
affinity to core 1 at priority 5. TinyUSB remains on core 0 at priority 5; the
microphone worker remains on core 1. Audio descriptors and packet profiles are
unchanged.

## Build identity

- Application: `utl01_sequence.bin`, 226,976 bytes
- Application SHA-256: `8166743c460e00d921c472231e00de54bf3e6439d8dace0bf2a2dfa702533003`
- ESP-IDF: v5.5.6, `880a203ae603d08a94d06aa01e0d6761958e5e9e`
- UAC component: 1.3.2
- TinyUSB: `0.19.0~3`
- Compiler/toolchain: Xtensa GCC 14.2.0, `esp-14.2.0_20260121`
- Source tree SHA-256: `0aed03058e4722dd61b4a3926b4a0e5d4b426a9700142f18208a94b6118bdde3`

The exact generated `sdkconfig`, dependency lock, source manifest, build
receipt, compiler and toolchain receipt, compiled descriptor audit, and
bootloader/partition-table artifacts accompany the app. `PACKAGE-SHA256SUMS`
covers every package file except itself.
The build receipt's component overlay hash ties the image to the checked
microphone-lifecycle patch; the scheduler profile files are listed in the
source manifest.

Rebuild with the pinned ESP-IDF PowerShell environment from the firmware
directory:

```powershell
.\build-speaker-core1.ps1
```

The script creates a separate `build-speaker-core1` directory and does not
change the default build profile. The compiled descriptor audit passes. That
is a build result; it does not establish Windows enumeration or streaming.

## App-only installation and readback

With the marked Sharpie board in ROM download mode, identify its present ROM
COM port from the disappearance of that board's UTL endpoints. Do not identify
the target by COM number alone. In the activated pinned ESP-IDF PowerShell
environment, from this package directory, write only the application at
`0x10000` and verify the readback:

```powershell
$romPort = "COMxx" # substitute the ROM port mapped to Sharpie
$readback = Join-Path $env:TEMP "utl01-speaker-core1-readback.bin"
python -m esptool --chip esp32s3 --port $romPort --before no_reset --after no_reset write_flash --verify 0x10000 .\utl01_sequence.bin
if ($LASTEXITCODE -ne 0) { throw "application write failed" }
python -m esptool --chip esp32s3 --port $romPort --before no_reset --after no_reset read_flash 0x10000 226976 $readback
if ($LASTEXITCODE -ne 0) { throw "application readback failed" }
Get-FileHash $readback -Algorithm SHA256
```

The readback must contain 226,976 bytes and match the application SHA-256
above. Then release BOOT and tap RESET to start the image. This procedure does
not write the bootloader, partition table, or eFuses.

## Physical comparison status

## Physical comparison result

This image was app-only written to Sharpie at `0x10000`; independent readback
verified all 226,976 bytes against SHA-256
`8166743c460e00d921c472231e00de54bf3e6439d8dace0bf2a2dfa702533003`. The
installation receipt is in `../physical/speaker-core1-install-20261205/`.
No bootloader, partition table or eFuse was written.

A 10-second exclusive WASAPI output-only run at 480-frame callbacks verified
the audio/HID PnP ContainerId binding and exact current host-source hashes. The
host generated 480,000 frames over 1,000 callbacks with zero output-underflow
callbacks and zero measured host callback deadline misses. Callback service-time
p50/p95/p99/max was 237/389/416/1,532 μs. The firmware callback verdict was
**FAIL**: 238,336 missing frames, 238,336 reordered frames and 238,728 sequence
mismatches; duplicate frames, invalid bytes and firmware callback-budget
overlaps were zero. The sanitized receipt is in
`../physical/playback-only-core1-10s-20261205/`. These are callback-level
counters, not USB-wire or acoustic measurements. The core1 affinity change
alone did not resolve the observed playback callback failure. Physical
playback continuity is **FAIL** and full-duplex remains **NOT-QUALIFIED**.

The package build receipt retains `physical_qualification: NOT-RUN` as its
build-time value; the later physical result above is separate. For future
app-only comparisons, write at `0x10000`; do not write the bootloader,
partition table or eFuses.
