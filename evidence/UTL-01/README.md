# UTL-01 evidence index

## Exact-head target build snapshot — `afca8cac`

- Evidence PR head: `afca8cacdade46f05e5607e9b9b59bf9499d90f7`; target main: `97c9d036da506c86df4f71d4beca2a2802865cba`. The UAC firmware source is unchanged from implementation commit `76c8bbc9`; later commits on the PR update evidence/docs without changing the audio implementation.
- Exact-head hosted checks passed **8/8**: UTL [run 47473146465](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146465) passed 6/6 target/descriptor, Windows host, GCC, Clang, sanitizers and docs jobs; RAG [run 47473146459](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146459) passed 2/2. WLD was not triggered for this head.
- Target bundle [15911669921](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146465/artifacts/15911669921): 1,991,254 bytes; GitHub artifact metadata SHA-256 `d990d0f61c7beb1841de2475701f95052a3403b204e1b22d463afe795925b3d2`. All six inner `SHA256SUMS` entries were independently rehashed and matched.
- Application: 226,560 bytes, SHA-256 `7419a03c5dcffaf1ab7522bf7ba72f0305068c7d6225a57c50786b3734401fe2`. Bootloader SHA-256 `beea3da83ca9f9a0ffe95313391c8225af442ccc1cc036e4ed56783fc2f8f8b8`; partition table SHA-256 `7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820`.
- At this historical exact-head snapshot, compiled descriptor evidence was from the ELF, not a USB wire capture, and the hosted Windows CI did not exercise live PnP binding or audio. The later 2026-12-05 current-image observations are recorded below; they do not qualify the hosted V5 image. Keep #75 Draft/HOLD.

## Historical exact-head implementation build — `76c8bbc9`

- Implementation source commit: `76c8bbc9d5210032a807a1a58c2953fc5dcfe5d3`; that PR head was based on main `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` for this build receipt. It remains useful as an independently traceable source snapshot; the firmware source is unchanged on current head.
- That exact-head hosted check set passed **9/9**: UTL [run 47469407476](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407476) passed target/descriptor, Windows host, documentation, GCC, Clang and sanitizer jobs (6/6); WLD [47469407537](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407537) passed 1/1; RAG [47469407434](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407434) passed 2/2.
- Local Windows offline suite: **68/68 PASS**. The pinned `sounddevice` 0.5.6 smoke finds `PaWasapi_GetIMMDevice` and checks 64-bit SDK layouts: `PROPVARIANT` 24 bytes, `PROPERTYKEY` 20 bytes, and both SetupAPI data structures 32 bytes. It opened no audio stream and enumerated/opened no HID interface.
- Independent Luna6 Max review caught and corrected an initial undersized 64-bit `PROPVARIANT` in commit `76c8bbc9`; local Windows SDK 10.0.26100.0 inspection and the CI ABI guard now agree. The audio/HID PnP lookup itself remains mocked in offline tests and unexecuted on a connected device.
- Target bundle [15911655164](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407476/artifacts/15911655164): 1,991,252 bytes; GitHub artifact metadata SHA-256 `e0d69698a9b53e5505c72b9d55622bce257b673402193967f9f25aeb67ec7576`. All six `SHA256SUMS` entries were independently rehashed and matched. App: 226,560 bytes, SHA-256 `d9bbb76ff66515662938c929ff707c659fb343dbe4ccbc15adf908249d0d04b9`. This historical source-stamped image from `76c8bbc9` differs from the current head's source-stamped artifact.
- Physical Windows qualification remains **NOT-RUN**. The actual capture/playback/HID PnP join, endpoint enumeration, audio transport, lifecycle, recovery and latency have not been exercised against a physical device; #75 remains Draft/HOLD.

## Previous exact-head hosted build — PR #75 at `6720b201`

- Prior PR head: `6720b2015f98ce45200ea955716c2e1fcacc1351`; target main: `c1460f645814a6bdd661bf61ae7bbdcd62abe27a`.
- Its hosted UTL [run 47465892865](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465892865), WLD [run 47465892738](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465892738), and RAG [run 47465893019](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465893019) passed **9/9**.
- Target bundle [15909111462](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465892865/artifacts/15909111462) is 1,991,290 bytes, ZIP SHA-256 `488839c2ab1982c8be34a5b7ce02ff9d77ffd493027cd9c6517f1fd16325f728`; all six `SHA256SUMS` entries were independently rehashed. Its 226,560-byte app SHA-256 is `a6f60e20eaa648554168c715b74adab7f4894da6de4702d42144b27bcb1c836a`.
- This previous host version still used friendly-name serial substring association. The durable package below is from source `66a2967`, has a distinct source-stamped binary, and remains a separate reproducibility artifact.

## Historical pre-HID target build — `fc4b3943`

- Firmware source commit: `fc4b39439a6a5413d11671a8521dcc16ab0a1d31`.
- ESP-IDF source commit: `880a203ae603d08a94d06aa01e0d6761958e5e9e` (ESP-IDF 5.5.6).
- Components: `espressif/usb_device_uac` 1.3.2; `espressif/tinyusb` `0.19.0~3`.
- Target: ESP32-S3, UAC2, 48 kHz, stereo PCM16.
- Application image: 207,264 bytes, SHA-256 `68e98812fb1ef2ff759676b1aecbdb6904a8124749f3d2cdf37ef681702fb834`.
- Build receipt and SHA256SUMS bind the app, bootloader, partition table, sdkconfig, dependency lock and compiled descriptor receipt. The small firmware artifacts are retained in `target/` for local verification.
- Compiled ELF descriptor audit: PASS; configuration length 236 bytes, playback/capture interfaces and endpoints parsed, AudioControl entity graph validated. USB-wire descriptor capture: NOT-RUN.
- Size report: DIRAM 62,995 / 341,760 bytes (18.43%); IRAM 16,384 / 16,384 bytes allocated in this configuration; final `.bin` is 207,264 bytes. This is build-time accounting, not runtime headroom.

## Historical HID-enabled hosted build — `66a2967`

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

## Physical evidence boundary — historical snapshot

At the earlier exact-head build snapshot above, no board had been identified, flashed, streamed, or measured for that candidate. This statement records that snapshot and is superseded only for the specific physical capture tests recorded below. Playback, duplex identity, lifecycle/reconnect, suspend/resume, latency, clock drift and sustained transport remain unqualified. No USB bus trace was captured. Keep the specimen Draft/HOLD; a target build is not physical qualification.

## Native WASAPI sequence baseline — 2026-12-05

Three five-minute capture-only trials were made on the pink-marked Sharpie using the pre-fix UTL-01 application image, SHA-256 `efcd2297b6f5c366ab0e11607cb6a40fb2913f33c1d0133bb98c52d32fbe7338` (app at `0x10000`, readback verified). This is a baseline for the pending-microphone-slot correction; it is **not** a result from the new image. Profile: event-driven WASAPI exclusive, stereo PCM16 at 48 kHz, requested 10 ms period / 480-frame buffer, capture-only, 300 seconds, MMCSS Pro Audio registered. The v2 boundary policy remains fixed in [`qualification-policy-v2.md`](physical/qualification-policy-v2.md).

| Trial | Result | Key evidence |
|---|---|---|
| A | **FAIL** | One 480-frame WASAPI device-position gap and a matching 480-frame sequence gap; 14,400,960 captured frames; no host service deadline misses. Raw SHA-256 `508773c5a183497f1cc1f8f50c68e498909b83dff79503d807ebc76bb48c5300`. |
| B | Exploratory clean run; not promoted to formal qualification | Zero device-position gaps and zero sequence errors; 950 post-window frames were within the declared 960-frame drain boundary. Raw SHA-256 `8c72a68eb45dbee726b4482fadf176a6f4e703bd0035338ccc58aed5ae99e0c3`. |
| C | **PASS for this five-minute capture under policy v2 when the two receipts are read together** | 14,401,440 frames captured; the requested 14,400,000-frame window was contiguous from sequence 0, with 491 leading prefill-silence frames and 949 sequential post-window drain frames. The native WASAPI receipt reports zero position gaps/overlaps, discontinuity/timestamp flags, buffer errors, silent packets, event timeouts, and host service deadline misses. Sequence JSON reports zero missing, duplicate, reordered, invalid or mismatched frames. Raw SHA-256 `01d5ecb6ee2b382bbdfbbf0369c164da488f9c55af36bf678e5e7e80bba158da`. |

The receipts are `sharpie-native-wasapi-exclusive-10ms-5min-{A,B,C}.receipt.json`; sequence results are in the matching `*.sequence-v2*.json` files under [`physical/`](physical/). The native recorder deliberately reports `strictOutcome: INCONCLUSIVE` because its receipt does not embed the independent sequence oracle; Trial C's scoped PASS is the conjunction of its WASAPI receipt and separate v2 sequence assessment. Packet QPC interarrival excursions are timing observations, not by themselves a missed-sample verdict; the device-position and sequence checks found no gap in C.

Trial C establishes one clean five-minute host-capture result for the old image. It does not erase Trial A's failure, meet the repeated-trial or endurance targets, localize a loss to a particular USB transaction, or qualify the pending-slot fix. The next comparable capture must use the rebuilt image and the same declared host profile. Playback, duplex, lifecycle/recovery and suspend/resume remain NOT-RUN in this evidence set. The complete A/B/C WAVE and raw PCM files, receipts, assessments and frozen policies are preserved in the [pre-fix baseline release bundle](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-821270ba1d4935ba91ae/utl01-pre-fix-native-wasapi-baseline-20261205.zip) (119,557,656 bytes, SHA-256 `3f3177883c8f07e91e5c86bdef143910c582feab4496e7e7e7205e1fbb369a68`). The bundle's SHA256SUMS was verified locally and the uploaded asset was downloaded and hash-checked.

## Windows endpoint and format-support probe — 2026-12-05

After the owner reset Sharpie, the pre-fix image enumerated in normal mode as USB VID:PID `303A:80FD`; Windows reported both Speakers and Microphone endpoints present and active. The selected UTL capture endpoint's mix format was IEEE float32, stereo, 48 kHz. Its WASAPI default and minimum device periods were 10 ms and 3 ms. The capture endpoint's PCM16 stereo/48 kHz `IsFormatSupported` checks passed in both shared and exclusive modes. For the endpoint's IEEE-float mix format, the shared-mode check passed and the exclusive-mode check did not.

This was a format-support/PnP probe only: it started no audio stream and does not establish playback-format support or playback operation. Evidence: [`physical/sharpie-windows-endpoint-probe-20261205.json`](physical/sharpie-windows-endpoint-probe-20261205.json). Unique endpoint identifiers and machine-specific identifiers remain redacted there.

## Current-image host-path comparison — 2026-12-05

The pink-marked Sharpie was running an unidentified UTL-01 application image (`303A:80FD`, stereo capture endpoint). The installed application SHA-256 and source revision were not read, so these results are not attributed to the hosted V5 candidate. All trials were capture-only with monitoring disabled at 48 kHz, stereo PCM16.

| Capture path | Duration/profile | Result | Key observations |
|---|---|---|---|
| PortAudio WASAPI blocking capture | 10 s, 480-frame blocks, low requested latency | **FAIL** | 480,000 host frames recorded; sequence oracle reports 11,478 missing, 32 duplicated and 992 reordered frames, 1,126 mismatches, and 587 startup-silence frames (limit 528). PortAudio input-overflow and evidence-queue-overflow counters are zero. |
| PortAudio WASAPI blocking capture | 10 s, 480-frame blocks, high requested latency | **FAIL** | 480,000 frames recorded; 12,076 missing, 75 duplicated and 949 reordered frames, 1,129 mismatches; same 587 startup-silence frames. Overflow counters remain zero. |
| PortAudio WASAPI blocking capture | 10 s, 960-frame blocks (20 ms), low requested latency | **FAIL** | 480,000 frames recorded; 14,124 missing, 224 duplicated and 1,824 reordered frames, 2,170 mismatches; same 587 startup-silence frames. Overflow counters remain zero. |
| Native event-driven WASAPI direct client | 10 s, exclusive PCM16, 10 ms / 480-frame period | **PASS for this capture** | UTL oracle found 479,989 indexed frames, sequence 0–479,988, with no internal missing, duplicate, reorder or mismatch. There were 491 leading silence frames and an 11-frame terminal shortfall within the declared 48-frame stop boundary. WASAPI gap/overlap, packet, buffer, timeout and host-deadline counters were zero. |
| Native event-driven WASAPI direct client | 300 s, same profile | **PASS for this capture** | 14,400,000-frame scored window was contiguous from sequence 0; 14,401,440 frames captured, comprising 491 leading silence, all 14,400,000 requested frames, and a 949-frame sequential drain tail within the 960-frame bound. Sequence errors and all WASAPI gap/overlap, packet, buffer, timeout and host-deadline counters were zero. |

The native recorder's own strict result is `INCONCLUSIVE` because its built-in oracle expects the separate R3 index/CRC format. The UTL-01 28-bit sequence oracle was run over each saved WAV; the combined capture dispositions above require both that oracle and the native WASAPI position/packet/buffer/timeout/service-deadline counters. The native 300-second raw PCM SHA-256 exactly matches the earlier deterministic Trial C raw stream, while the current run has its own receipt and capture timestamp. This is consistent with the deterministic generator; it does not identify the currently installed firmware image.

Timing telemetry is not yet qualified: packet-QPC interarrival was above 10 ms for 397/1,000 observations in the 10-second capture and 11,983/30,002 observations in the 300-second capture, with maxima of 11.005 ms and 11.030 ms. The receipt's p95/p99 fields are the unavailable sentinel `-1`. The separate host packet-service function ran within 872 μs / 660 μs maximum and counted zero deadline misses. Do not conflate this execution-time counter with event-interarrival timing or infer a stable 10 ms profile from the continuity result.

The PortAudio failures establish sequence errors in that host capture path, but do not locate the fault in firmware, USB, Windows, PortAudio or the recorder. They are counterevidence to treating PortAudio blocking capture as a definitive physical continuity oracle. A matched, hash-identified alternating API comparison is still needed. The experiment does not qualify the V5 image, playback, duplex, lifecycle recovery, clock drift or latency.

The sanitized [`sharpie-host-path-comparison-20261205.json`](physical/sharpie-host-path-comparison-20261205.json) binds the per-run receipts, sequence assessments, WAV/raw sizes and hashes, native recorder executable hash and the explicitly unrecorded per-run audio/HID ContainerId join. The post-reset [PnP recheck](physical/sharpie-pnp-postreset-recheck-20261205.json) confirms the marked board's UAC2/HID endpoints returned but does not identify its app image. The full captures are excluded from Git and retained in the [draft release bundle](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-821270ba1d4935ba91ae/utl01-current-image-host-path-20261205-v2.zip) (43,189,473 bytes, SHA-256 `985283a4160869dedc6d3045ffac83e02fec6bf936573f5d48170385091ae94c`). Its embedded `SHA256SUMS` validates the WAV/raw payloads and sanitized receipts. The earlier v1 bundle is retained in the same draft release; v2 is authoritative because it includes the final summary and manifest.

The local follow-up regression run passed 75 Python/descriptor tests and the native C++17 sequence tracker test after the duplex output-underflow correction. Its source-file hashes and separate `NOT-RUN` target/FIFO gates are recorded in [`host-tests-underflow-flag-20261205-final/receipt.json`](host-tests-underflow-flag-20261205-final/receipt.json). The test suite's CLI recorder tests use a fake audio stream; this run opened no physical audio endpoint. Hosted CI for the follow-up source has not yet run.

## V5 pending-slot candidate build — 2026-12-05

The V5 handoff correction now has a clean pinned ESP-IDF build at source
`fdf595cdd0a0376443fe61f66555527d29f7f926`. The 226,976-byte application
SHA-256 is
`707a5f88b12e97cd2309ce16c06b8e5b44a4423efe4248616088fbf3eb186157`.
The build pins ESP-IDF 5.5.6 at `880a203ae603d08a94d06aa01e0d6761958e5e9e`,
`usb_device_uac` 1.3.2 at `58c2f852125cb1606c2137fc9b697efc3ce1c3d0`, and
TinyUSB `0.19.0~3`. The compiled descriptor audit and overlay invariants pass.
The Windows suite passes 74 Python checks plus native C++ and pinned TinyUSB
overwritable-FIFO handoff tests; the latter preserves an existing queued prefix
under 1,919-byte free-space pressure and then verifies A/B byte order after
space recovers. Receipts and firmware artifacts are in [`target-v5/`](target-v5/).

This is build and offline-test evidence only. At this point the board still
runs the pre-fix image. V5 physical streaming, capture-only continuity,
duplex, reconnect and lifecycle behavior remain **NOT-RUN** for this image.
The new image has not been used to revise the baseline results above.
