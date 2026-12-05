# UTL-01 evidence index

## Exact target build

- Firmware source commit: `fc4b39439a6a5413d11671a8521dcc16ab0a1d31`.
- ESP-IDF source commit: `880a203ae603d08a94d06aa01e0d6761958e5e9e` (ESP-IDF 5.5.6).
- Components: `espressif/usb_device_uac` 1.3.2; `espressif/tinyusb` `0.19.0~3`.
- Target: ESP32-S3, UAC2, 48 kHz, stereo PCM16.
- Application image: 207,264 bytes, SHA-256 `68e98812fb1ef2ff759676b1aecbdb6904a8124749f3d2cdf37ef681702fb834`.
- Build receipt and SHA256SUMS bind the app, bootloader, partition table, sdkconfig, dependency lock and compiled descriptor receipt. The small firmware artifacts are retained in `target/` for local verification.
- Compiled ELF descriptor audit: PASS; configuration length 236 bytes, playback/capture interfaces and endpoints parsed, AudioControl entity graph validated. USB-wire descriptor capture: NOT-RUN.
- Size report: DIRAM 62,995 / 341,760 bytes (18.43%); IRAM 16,384 / 16,384 bytes allocated in this configuration; final `.bin` is 207,264 bytes. This is build-time accounting, not runtime headroom.

## Current synced hosted build

- The firmware-source tree at candidate revision `d7468b14bef42b401828bbef0fcb0daf1551f22d` built in [exact-head target run 47458848142](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47458848142). The build, descriptor audit, and all other exact-head hosted checks passed **9/9** across the target, offline/computational, and host-qualification runs.
- The downloaded [hosted target artifact 15905582517](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47458848142/artifacts/15905582517) passed all `SHA256SUMS` checks. Its application is 207,264 bytes, SHA-256 `66b7e298553c3b158054d3e42b9a945fccc237fff3957d35da4c72395fa7f87e`.
- This hosted image is distinct from the earlier local image retained in `target/` above. It predates the optional HID callback-report change now being developed on the PR branch and is **not** the HID candidate image. Its build receipt states physical qualification **NOT-RUN**. The HID firmware requires a new exact-head target build before installation.

## Host and regression checks

- `host/python-tests.json`, `host/native-tests.json`, and `host/offline-tests.json` bind to firmware source commit `e368b29edee1a8f3a72d8c76660ce4a395597af4`. The optional HID status path, receipt verdicts, descriptor fixtures and offline WASAPI harness passed 54 Python tests; the native C++ regression also passed with the compiler and flags recorded in its receipt. These local software tests do not open a physical Windows audio endpoint.
- `host/python-tests.json`: 54 offline Python, descriptor and mock-host tests PASS on Windows 11 / Python 3.13.16.
- `host/descriptor-tests.json`: 8 descriptor-parser mutation tests PASS.
- `target/lifecycle-overlay-check.json`: PASS; exact postimage hashes, one generation increment per component/app stream change, lease forwarding and ordering, idempotence, and tamper rejection.
- `host/native-tests.json`: native C++17 regression PASS locally with Clang 23.1.4 (`-O2 -Wall -Wextra -Wpedantic -Werror`).
- `host/offline-tests.json` exercises a mocked PortAudio/WASAPI path and synthetic HID reports. It does not open an audio endpoint and is not a physical capture.

## Failed build retained

- First HID-enabled exact-head target attempt: [workflow run 47463369616](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47463369616) at source `230b95fcc56befd15149b2bcf5c619e21744a71f`. Compilation reached link and failed on TinyUSB's required `tud_hid_set_report_cb` symbol. The failure and scope are recorded in [`ci/hid-first-target-failure.json`](ci/hid-first-target-failure.json); no image was produced and physical qualification remained NOT-RUN.
- Corrected in `e368b29edee1a8f3a72d8c76660ce4a395597af4` with a no-op SET_REPORT callback because this status interface accepts only device-to-host diagnostic input. A target rebuild and compiled descriptor audit of the corrected HID candidate are pending exact-head CI.

## Physical evidence boundary

No board was identified, flashed, streamed, or measured for this UTL-01 candidate during this run. No physical WAV or USB trace exists. Windows endpoint enumeration, format admission, playback, capture, duplex identity, lifecycle/reconnect, suspend/resume, latency, clock drift and sustained transport are all **NOT-RUN**. The host tool does not expose WASAPI device-position gaps or native discontinuity flags. Keep the specimen Draft/HOLD; a target build is not physical qualification.
