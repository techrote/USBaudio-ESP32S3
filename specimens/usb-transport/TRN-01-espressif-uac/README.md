# TRN-01 — Espressif UAC2 stereo duplex

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)
**Candidate:** TRN-01, pinned Espressif USB Audio Class component
**Disposition:** Draft/HOLD. Board A's installed USB-IN-paced mic-1ms image passed exact exclusive-mode digital identity in 12-second and 180-second simultaneous playback/capture trials. One shared-mode trial streamed at the advertised format but failed bit-exact comparison. A newer candidate adds two DSP modes and a six-note synthesizer; those additions are locally built and numerically tested, but still require physical qualification.

TRN-01 is a native USB Audio Class 2.0 ESP32-S3 specimen for fixed 48 kHz stereo PCM16 playback and capture. The baseline routes host playback through an internal digital frame ring or returns deterministic generated PCM. It requires no ADC, DAC, external codec, custom audio driver, serial PCM path or network connection. The optional vendor HID interface is used for diagnostics and experimental controls; ordinary audio streaming does not depend on the utility.

## Current qualification

See [QUALIFICATION.md](QUALIFICATION.md) for trial-by-trial results and limitations, and [qualification.json](evidence/qualification.json) for the machine-readable gate matrix. Raw deterministic source and captured PCM, compressed WASAPI block metadata and structured receipts are retained under [evidence/physical](evidence/physical).

The physically qualified identity image is SHA-256 `690116c2bed1cd7339c8460ba580662927031f75209ab7d41684a870e7bee390`, built from source `b8d61347f5cad935a3361f78d8d52ae3d4c362a2`. It enumerated as Windows playback and recording endpoints at exact PCM16 stereo/48 kHz, with no vendor audio driver. Exclusive WASAPI exact comparison covered 552,000 active frames (11.5 s) and 8,616,000 active frames (179.5 s); both had zero sample mismatches, zero capture-position gaps/overlaps, zero capture flags, zero steady-state underflow and zero measured relative PCM-position drift at the recorded one-second anchors. Host-side QPC estimates were 61.922 ms and 61.5586 ms; these are not calibrated USB or hardware roundtrip latency.

A shared-mode 12-second trial recorded 412,970 mismatching scalar samples (maximum 2 LSB, RMS 0.679 LSB) and one WASAPI discontinuity flag. The exact mismatch source has not been isolated; shared mode is not bit-exact qualified.

A separate 5-second exclusive capture-only test selected Board A's standard UAC microphone endpoint and optional HID control interface. The deterministic stereo noise source produced 240,000 frames; 239,509 frames after a 491-frame startup interval matched the firmware PRNG reference bit-for-bit (479,018 scalar samples, zero mismatches). No capture position discontinuity, flags or event timeouts occurred. The tool restored identity mode with a fresh acknowledgement. The six-note synth remains physically unqualified.

The candidate DSP image is built at SHA-256 `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa`, with current source commit in [mic-1ms-build.json](evidence/mic-1ms-build.json). The deterministic soft clipper, bounded feedback delay and stereo synth pass local numerical references. The image has not yet been installed or physically measured. The locally extracted compiled descriptor evidence is 261 bytes; no independent USB wire capture exists. Hosted CI for the current source is pending.

## Profile and build

- UAC2, native ESP32-S3 USB full-speed, fixed 48,000 Hz stereo PCM16.
- Playback OUT endpoint `0x01`; capture IN endpoint `0x82`; explicit playback feedback IN endpoint `0x81`; optional HID diagnostics endpoint `0x83`.
- Espressif `usb_device_uac` 1.3.2 with Espressif TinyUSB 0.19.0~3, as locked in `firmware/dependencies.lock`.
- ESP-IDF v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`.

Build the default profile or the USB-IN-paced 1 ms profile from Windows using the pinned ESP-IDF installation:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
cmd /d /c build.cmd
cmd /d /c build.cmd mic-1ms
```

The DSP candidate in the checked artifact is the 1 ms profile. Exact bootloader, partition and application artifact hashes are listed in the current build receipt. Cross-host byte-for-byte reproducibility is not claimed.

## Board status and limitations

Board A currently has the physically exact-tested predecessor mic-1ms application installed. Its install and readback evidence is [here](evidence/hardware/board-a-install-mic-1ms-20261128-084218.json). Board B is reserved and untouched. The private original Board A flash backup and hardware identity remain outside the repository. Standard ROM download recovery is retained; no eFuses were written. The physical candidate update requires Board A only to enter ROM download mode; installation scripts validate its previously recorded private identity before writing.

Stream lifecycle/reconnect/suspend recovery, shared-mode exact behavior, generator-only capture, physical DSP and synth output, DAW routing, hardware-calibrated latency, USB wire capture, alternate rates/formats and wireless expansion remain unqualified. UAC enumeration alone does not imply ASIO support.
