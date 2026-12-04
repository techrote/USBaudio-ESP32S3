# FX-12 — Stereo Noise Gate

**USB-FX-POPULATION-001 / issue #24 · Draft/HOLD.** FX-12 is an independently
buildable ESP32-S3 stereo gate for ordinary USB audio playback and recording.
It applies downward attenuation to incoming host audio and returns the result
through the standard capture endpoint. The stereo-linked detector uses the
louder channel, so a quiet channel does not close while the other channel carries
useful signal.

## Sound and presets

| Preset | Threshold | Hysteresis | Floor | Attack / hold / release | Use |
|---|---:|---:|---:|---:|---|
| `studio-expander` | -42 dBFS | 8 dB | -60 dB | 2 / 50 / 100 ms | General cleanup with moderate opening and tail behavior |
| `gentle-room` | -55 dBFS | 12 dB | -72 dB | 8 / 180 / 350 ms | Quiet room tone and long decays |
| `percussive-gate` | -30 dBFS | 4 dB | -80 dB | 0.5 / 15 / 45 ms | Percussive material with a short tail |

The default preset is immediately usable without a host control application.
The threshold is the opening level; the closing level is `threshold -
hysteresis`. A fixed peak detector has a 0.5 ms attack and 20 ms release. The
user-controlled attack and release are one-pole gain time constants; hold begins
after the detector falls below the close threshold. The floor is attenuation
applied to the input, not generated noise. Gain never exceeds unity.
The threshold comparator allows less than 0.0009 dB relative slack so a
constant PCM level exactly at the documented threshold can open despite the
single-precision detector's finite asymptote.

The engine is allocation-free during audio processing. Parameters are bounded
and non-finite values fall back to documented defaults. Transcendental functions
are used only when controls or presets change, not per sample. Reset clears the
detector, hold and gain state. Bypass copies all PCM16 bits exactly, including
`-32768`, and supports aliased in-place buffers.

## Parameters

The native `fx12::Engine::set_params` API accepts:

| Parameter | Range | Meaning |
|---|---:|---|
| `threshold_db` | -90 to 0 dBFS | Detector level that opens a closed gate |
| `hysteresis_db` | 0 to 24 dB | Difference between opening and closing thresholds |
| `floor_db` | -96 to 0 dB | Closed-state input attenuation |
| `attack_ms` | 0 to 100 ms | Gain ramp when opening; zero is immediate |
| `hold_ms` | 0 to 2000 ms | Minimum open interval after detector falls below the close threshold |
| `release_ms` | 1 to 2000 ms | Gain ramp toward the closed-state floor |

The optional vendor HID feature report is separate from audio transport. Report
ID 1 carries eight bytes: `command, value, 0, 0, 0, 0, 0, 0`. Command 1 selects
preset 0–2, command 2 sets bypass 0/1, and command 3 resets DSP state. Report ID
2 returns a 40-byte diagnostic status record. Ordinary UAC playback and capture
do not depend on HID or a vendor utility.

## Build and native verification

The standalone project pins ESP-IDF 5.5.6 at
`880a203ae603d08a94d06aa01e0d6761958e5e9e`, Espressif `usb_device_uac` 1.3.2,
and TinyUSB `0.19.0~3`. Component hashes and transitive versions are in
`firmware/dependencies.lock`. The target is ESP32-S3, 48 kHz stereo PCM16, UAC2
full-duplex, internal RAM, and no radio, PSRAM, external codec, custom audio
driver, DAW plugin or external wiring. USB identities use repo-local PID
`303A:80FC`; this is a provisional lab identity, not an external vendor
allocation or shipping permission.

Run the native reference tests from this directory:

```sh
clang++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off tests.cpp -o fx12-tests
./fx12-tests
```

Build the application with the pinned IDF checkout exported in the environment:

```sh
cd firmware
idf.py set-target esp32s3
idf.py -DFX_DEFAULT_PRESET=0 build
```

`build.sh` rejects an ESP-IDF checkout with a different source commit. The
Windows `build.cmd` applies the same commit check. Neither script flashes a
board. Hosted workflow `FX-12 stereo gate` runs optimized and sanitizer native
tests, a pinned target build, compiled-ELF descriptor checks (including FL/FR
channel maps and master mute/volume controls), lifecycle hook linkage checks,
and uploads hash-addressed receipts. Hosted run
[47434144781](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47434144781)
passed all three native jobs and the target/ELF audits. Its application image
is 236,608 bytes, SHA-256
`b6ac8f1bba7059e9a6b3eb609f5482fee6ec544c4f42a921ae572ea04937ffc9`. The build
reports 16,384 / 16,384 bytes of IRAM used; target processing headroom remains
unmeasured. Physical USB enumeration and streaming remain **NOT-RUN**.

## Ordinary host routing and owner evaluation

On a compatible Windows audio host, select **FX-12 Stereo Noise Gate** as both
the playback output and recording input at 48 kHz, stereo, 16-bit PCM. Send a
low-level stereo test signal to playback and record capture. Do not monitor
capture back to playback. A DAW trial uses the DAW's ordinary audio endpoints;
this device does not claim native ASIO support. Windows shared mode may apply
mixing or conversion; use exclusive mode where the host supports it for exact
PCM checks.

## Owner-controlled installation and recovery

The build scripts and CI never flash hardware. For an owner-run installation,
first confirm the physical ESP32-S3 and 4 MiB flash target by read-only
inspection, keep a private verified backup of the board's existing flash, and
record the selected app SHA-256. Enter ROM download mode on that board and use
the COM port it exposes in the already-exported ESP-IDF 5.5.6 environment:

```sh
idf.py -C firmware -p COMxx flash
```

This is the ordinary ESP-IDF bootloader/partition/application flash operation;
it does not alter eFuses. After it completes, release BOOT and reset the same
board, then confirm the Windows UAC playback/capture and HID endpoints. Do not
select a target using only a remembered COM number.

For recovery, put that same board into ROM download mode and reinstall its
previous known-good firmware or restore its own verified private backup with
the owner's established ESP-IDF recovery procedure. No recovery image or board
backup is included in this specimen. The physical board and image have not yet
been qualified for this candidate.

When a board is positively identified and physical evaluation is authorized,
record the firmware image SHA-256, enumerate both endpoints, verify default
preset processing and exact bypass, then test channel-unique inputs, threshold,
hysteresis, hold, attack/release, mute, stop/restart, reconnect, and sustained
duplex capture. Keep playback levels conservative. Follow the repository's
owner-controlled flashing/recovery procedure; no automatic installer is
provided.

## Evidence boundary and limitations

Native numerical tests exercise full-domain identity, linked stereo detection,
threshold equality/hysteresis, hold, attack/release, reset, segmentation,
in-place processing, invalid parameters and full-scale bounds. They do not execute the
S3, USB bus, Windows audio engine or DAW. Hosted target build and compiled
descriptor checks are build evidence only. Physical enumeration, actual USB
stream continuity, host capture quality, target callback time, latency, CPU
headroom, reconnect and suspend/resume remain **NOT-RUN** until measured on the
identified board with the exact distributed image.

The gate is a peak-triggered downward gate with fixed detector smoothing; it is
not a multiband expander, adaptive noise estimator, transient shaper or
look-ahead processor. Preset/HID control and transport lifecycle depend on the
pinned UAC/TinyUSB integration and need physical evaluation. Keep this specimen
Draft/HOLD pending that work and owner review.

The native runner also creates a deterministic four-second PCM16/WAV source and
one output per preset. The first 0.8 seconds expose a low-level noise floor;
later sections contain distinct stereo tones at two levels. The WAVs and their
hashes are uploaded as CI artifacts. They are generated from the host renderer,
not captured from a physical board.
