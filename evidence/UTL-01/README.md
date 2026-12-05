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

## Current HID-enabled hosted build

- Firmware source revision `66a296741a3b7ef713954792cf0f40beb9f54e2a` passed exact-head hosted build and qualification checks. UTL-01 [run 47465008876](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465008876), WLD [run 47465008976](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465008976), and RAG [run 47465008885](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465008885) passed **9/9 jobs**: pinned ESP-IDF target and compiled descriptor audit, three offline/native matrices, Windows host utility, documentation, WLD host qualification, and RAG computational/archive checks.
- Exact hosted target bundle [15907384774](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465008876/artifacts/15907384774) was downloaded. Its 1,991,243-byte ZIP SHA-256 is `92b10d435172e17bf27f49444b0038f2b44d7b1c39b587551de9398149c6b7b8`; the build receipt binds source `66a2967`, ESP-IDF commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, and application SHA-256. All six manifest entries were independently rehashed and matched.
- The 226,560-byte application SHA-256 is `ea98d46ae16a98212bd72918dda36382b421b2e1605cf46c35241e8a244ff847`. The retained [exact build package](target/hid-66a296741a3b7ef713954792cf0f40beb9f54e2a/) includes application, bootloader, partition table, sdkconfig, dependency lock, build receipt, lifecycle and compiled-descriptor receipts, and size/compiler reports. The earlier HID build at `f156aa6` remains retained separately under `target/hid-f156aa6efc3c2d87ea259809c17e11f687977ffa/`.
- The compiled audit reports a 261-byte, four-interface UAC2/HID configuration. It verifies HID Report ID 2, a 63-byte payload, a 64-byte wire report, interface 3 interrupt IN endpoint `0x83` at 10 ms, and preserves the stereo audio endpoints and AudioControl graph. This is extracted from the built ELF; USB-wire descriptor capture remains NOT-RUN.
- The new hosted artifact has GitHub retention through 2027-03-05; the selected reproducibility package is committed under `evidence/UTL-01/target/` for durable retrieval.
- Physical qualification in the build receipt is **NOT-RUN**. This image must not be described as Windows-enumerated, streamed, or continuity-qualified.

## Previous pre-HID hosted build retained

- The earlier candidate revision `d7468b14bef42b401828bbef0fcb0daf1551f22d` passed [exact-head run 47458848142](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47458848142) 9/9 and artifact `15905582517` was verified. Its 207,264-byte app hash is `66b7e298553c3b158054d3e42b9a945fccc237fff3957d35da4c72395fa7f87e`.
- That image predates the optional HID callback-report change. The earlier local pre-HID image and its separate receipt remain in `target/`; neither is interchangeable with the current HID artifact.

## Host and regression checks

- `host/python-tests.json`, `host/native-tests.json`, and `host/offline-tests.json` bind to firmware source commit `e368b29edee1a8f3a72d8c76660ce4a395597af4`. The optional HID status path, receipt verdicts, descriptor fixtures and offline WASAPI harness passed 54 Python tests; the native C++ regression also passed with the compiler and flags recorded in its receipt. These local software tests do not open a physical Windows audio endpoint.
- `host/python-tests.json`: 54 offline Python, descriptor and mock-host tests PASS on Windows 11 / Python 3.13.16.
- `host/descriptor-tests.json`: 8 descriptor-parser mutation tests PASS.
- `target/lifecycle-overlay-check.json`: PASS; exact postimage hashes, one generation increment per component/app stream change, lease forwarding and ordering, idempotence, and tamper rejection.
- `host/native-tests.json`: native C++17 regression PASS locally with Clang 23.1.4 (`-O2 -Wall -Wextra -Wpedantic -Werror`).
- `host/offline-tests.json` exercises a mocked PortAudio/WASAPI path and synthetic HID reports. It does not open an audio endpoint and is not a physical capture.

## Failed build retained

- First HID-enabled exact-head target attempt: [workflow run 47463369616](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47463369616) at source `230b95fcc56befd15149b2bcf5c619e21744a71f`. Compilation reached link and failed on TinyUSB's required `tud_hid_set_report_cb` symbol. The failure and scope are recorded in [`ci/hid-first-target-failure.json`](ci/hid-first-target-failure.json); no image was produced and physical qualification remained NOT-RUN.
- Corrected in `e368b29edee1a8f3a72d8c76660ce4a395597af4` with a no-op SET_REPORT callback because this status interface accepts only device-to-host diagnostic input. The corrected source is included in exact-head target run 47463908688 and its artifact 15908158930.

## Physical evidence boundary

No board was identified, flashed, streamed, or measured for this UTL-01 candidate during this run. No physical WAV or USB trace exists. Windows endpoint enumeration, format admission, playback, capture, duplex identity, lifecycle/reconnect, suspend/resume, latency, clock drift and sustained transport are all **NOT-RUN**. The host tool does not expose WASAPI device-position gaps or native discontinuity flags. Keep the specimen Draft/HOLD; a target build is not physical qualification.
