# TRN-01 — Espressif UAC2 stereo duplex

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)
**Candidate:** TRN-01, pinned Espressif USB Audio Class component
**Disposition:** Draft/HOLD. The candidate image was reflashed and verified on privately identified Board A at COM22, but Windows did not expose UAC/HID after reset. Earlier trials on the selected candidate UAC endpoint passed exclusive identity, waveshaper, delay, synth, four routing settings, 50% gain and mute; those endpoint observations were not bound to a unique silicon identity. Shared-mode strict exact identity failed. Disconnect/reconnect, suspend/resume and DAW routing remain open.

TRN-01 is a native USB Audio Class 2.0 ESP32-S3 specimen for fixed 48 kHz stereo PCM16 playback and capture. The baseline routes host playback through an internal digital frame ring or returns deterministic generated PCM. It requires no ADC, DAC, external codec, custom audio driver, serial PCM path or network connection. The optional vendor HID interface is used for diagnostics and experimental controls; ordinary audio streaming does not depend on the utility.

## Current qualification

See [QUALIFICATION.md](QUALIFICATION.md) for trial-by-trial results and limitations, and [qualification.json](evidence/qualification.json) for the machine-readable gate matrix. Raw deterministic source and captured PCM, compressed WASAPI block metadata and structured receipts are retained under [evidence/physical](evidence/physical).

The candidate image SHA-256 is `5b3c4cd53b8e7d9d973b84c65eade46d49a401b3bdaf17a4e62316862f7f9efa`, built from source `1d7596a59e0f98ae061f6e8ca0fd2f2958a860f7`. Earlier Windows observations exposed candidate playback and recording endpoints at exact PCM16 stereo/48 kHz, with no vendor audio driver. Exclusive WASAPI exact comparison covered 552,000 active frames (11.5 s) and 8,616,000 active frames (179.5 s); both had zero sample mismatches, zero capture-position gaps/overlaps, zero capture flags, zero steady-state underflow and zero measured relative PCM-position drift at the recorded one-second anchors. Candidate host-side QPC estimates were 32.0761 ms and 32.0687 ms; these are not calibrated USB or hardware roundtrip latency. The endpoint PnP container did not expose a unique silicon identifier, so these trials are not now uniquely correlated to Board A.

A shared-mode candidate trial recorded 416,688 mismatching scalar samples (maximum 2 LSB, RMS 0.677736 LSB) and one WASAPI discontinuity flag. The mismatch source has not been isolated; shared mode is not bit-exact qualified.

A separate 5-second exclusive capture-only test selected Board A's standard UAC microphone endpoint and optional HID control interface. The deterministic stereo noise source produced 240,000 frames; 239,509 frames after a 491-frame startup interval matched the firmware PRNG reference bit-for-bit (479,018 scalar samples, zero mismatches). No capture position discontinuity, flags or event timeouts occurred. The tool restored identity mode with a fresh acknowledgement. The six-note synth is physically qualified for this capture-only demonstration; controllability, DAW routing and long-duration instrument behavior remain untested.

The deterministic soft clipper (waveshaper), bounded feedback delay, six-note stereo synth and physical routing/gain/mute matrix were demonstrated on the selected candidate UAC endpoint, as recorded in [QUALIFICATION.md](QUALIFICATION.md); those captures lack a unique chip identity. The latest Board A reflash and failed post-reset enumeration are recorded in [board-a-reflash-com22-20261128.json](evidence/hardware/board-a-reflash-com22-20261128.json) and [windows-post-com22-reflash-20261128.json](evidence/physical/windows-post-com22-reflash-20261128.json). Candidate source commit and app hash are in [mic-1ms-build.json](evidence/mic-1ms-build.json). Compiled descriptor evidence is 261 bytes; no independent USB wire capture exists. The Windows evaluator Release build/offline checks and both pinned firmware profiles passed the latest PR and push workflows on head `272dc66` ([PR](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46140464387), [push](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46140457808)).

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

Board A was privately identified at COM22; its latest bootloader, partition-table and application writes passed esptool verification. Windows then showed COM22 USB Serial/JTAG but no TRN-01 UAC/HID after reset, so Board A's runtime mode is unknown. No new backup was taken for this reflash per owner direction; the original private Board A flash backup remains outside the repository. During an earlier COM25 ROM session, a candidate write occurred on a different S3 that did not match the private Board A allowlist. The other currently connected S3 is visible on COM23; read-only inspection reports `USB_PHY_SEL=0`, while its app hash and runtime profile remain unvalidated. The selected UAC endpoint from earlier tests is not correlated to either current chip. Standard ROM download recovery is retained; no eFuses were written.

Disconnect/reconnect and suspend/resume, shared-mode exact behavior, DAW routing, hardware-calibrated latency, USB wire capture, alternate rates/formats and wireless expansion remain unqualified. UAC enumeration alone does not imply ASIO support.
