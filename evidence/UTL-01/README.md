# UTL-01 evidence index

## Exact-head target build snapshot — `afca8cac`

- Evidence PR head: `afca8cacdade46f05e5607e9b9b59bf9499d90f7`; target main: `97c9d036da506c86df4f71d4beca2a2802865cba`. The UAC firmware source is unchanged from implementation commit `76c8bbc9`; later commits on the PR update evidence/docs without changing the audio implementation.
- Exact-head hosted checks passed **8/8**: UTL [run 47473146465](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146465) passed 6/6 target/descriptor, Windows host, GCC, Clang, sanitizers and docs jobs; RAG [run 47473146459](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146459) passed 2/2. WLD was not triggered for this head.
- Target bundle [15911669921](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146465/artifacts/15911669921): 1,991,254 bytes; GitHub artifact metadata SHA-256 `d990d0f61c7beb1841de2475701f95052a3403b204e1b22d463afe795925b3d2`. All six inner `SHA256SUMS` entries were independently rehashed and matched.
- Application: 226,560 bytes, SHA-256 `7419a03c5dcffaf1ab7522bf7ba72f0305068c7d6225a57c50786b3734401fe2`. Bootloader SHA-256 `beea3da83ca9f9a0ffe95313391c8225af442ccc1cc036e4ed56783fc2f8f8b8`; partition table SHA-256 `7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820`.
- At this historical exact-head snapshot, compiled descriptor evidence was from the ELF, not a USB wire capture, and the hosted Windows CI did not exercise live PnP binding or audio. The unidentified pre-V5 current-image observations below do not qualify hosted V5; a later hosted-image app-only write/readback and capture-only result is recorded in its own section. Keep #75 Draft/HOLD.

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

The receipts are `sharpie-native-wasapi-exclusive-10ms-5min-{A,B,C}.receipt.json`; sequence results are in the matching `*.sequence-v2*.json` files under [`physical/`](physical/). The native recorder deliberately reports `strictOutcome: INCONCLUSIVE` because its receipt does not embed the independent sequence oracle; Trial C's scoped PASS is the conjunction of its WASAPI receipt and separate v2 sequence assessment. Its QPC metric is the delta between successive packet first-frame timestamps, not an event-wake interval; those timing deltas alone are not a missed-sample verdict. The device-position and sequence checks found no gap in C.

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

Timing telemetry is not yet qualified. The reported values are deltas between successive packet first-frame `GetBuffer` QPC timestamps associated with device positions: 397/1,000 observations in the 10-second capture and 11,983/30,002 in the 300-second capture exceed 10 ms; maxima are 11.005 ms and 11.030 ms. These are not event-wake intervals. The p95/p99 ranks fall in the histogram's `>10,000 μs` overflow bucket, so exact percentile values are unavailable. The separate host packet-service function (from before `GetBuffer` through `ReleaseBuffer`) ran within 872 μs / 660 μs maximum and counted zero service-duration deadline misses, but excludes event-wait/wake latency. The QPC deltas alone establish neither missed samples nor late host service. Do not infer a stable 10 ms profile from the continuity result. A follow-up should record event-wait return, first `GetBuffer`, device position, frame count and QPC timestamp per packet to measure wake-to-service delay and compare sample-clock progression with QPC.

## Post-reset hosted V5 capture qualification — 2026-12-05

After the hosted V5 app was app-only written and readback-verified against SHA-256 `15fa9b8d09dbb18837af58873e3f9880553cca364a8eb59960114940810368af`, the owner reset Sharpie and its UTL-01 endpoint returned. Two new exclusive capture-only trials used the explicitly selected owner-marked UTL endpoint, 48 kHz stereo PCM16, a 10 ms requested period, and no host playback or monitoring. The per-run receipts, separate boundary assessments and full machine-readable result are [`sharpie-pr75-after-reset-qualification-20261205.json`](physical/sharpie-pr75-after-reset-qualification-20261205.json), [`10 s receipt`](physical/sharpie-pr75-after-reset-native-wasapi-10s.public.receipt.json), [`10 s sequence assessment`](physical/sharpie-pr75-after-reset-native-wasapi-10s.sequence-boundary.json), [`5 min receipt`](physical/sharpie-pr75-after-reset-native-wasapi-5min.public.receipt.json), and [`5 min sequence assessment`](physical/sharpie-pr75-after-reset-native-wasapi-5min.sequence-boundary.json).

| Duration | UTL sequence result | WASAPI continuity counters | Timing limits |
|---|---|---|---|
| 10 s | **PASS_FOR_THIS_CAPTURE**; 479,989 indexed frames, 491 leading silence and 11-frame stop shortfall within the 48-frame bound; no sequence errors | 480,480 frames; zero position gaps/overlaps, discontinuities, timestamp errors, silent packets, buffer errors, event timeouts or packet-service deadline misses | 374/1,000 successive packet-first-frame QPC deltas above 10 ms; maximum 11.006 ms; exact p95/p99 unavailable in `>10,000 μs` overflow bucket |
| 5 min | **PASS_FOR_THIS_CAPTURE**; complete 14,400,000-frame window plus 949 ordered drain frames within 960; no sequence errors | 14,401,440 frames; the same WASAPI counters all zero | 11,431/30,002 successive packet-first-frame QPC deltas above 10 ms; maximum 11.089 ms; exact p95/p99 unavailable in `>10,000 μs` overflow bucket |

The native recorder still reports `strictOutcome: INCONCLUSIVE` because the UTL oracle was run separately; the scoped passes above combine its WASAPI receipt with the independent UTL sequence assessment. At a requested 10 ms period the recorder waits up to 30 ms on its event, so zero event timeouts does not establish a 10 ms wake cadence. Packet QPC values are first-frame timestamps, not event-wake times; the service-duration counter excludes event-wait/wake latency. These QPC deltas alone establish neither missing samples nor late host servicing. The new WAV and raw PCM hashes exactly match the earlier deterministic captures and are already present in the draft bundle; no duplicate large blobs were added. For these capture-only trials, the per-run audio/HID ContainerId association and playback/duplex/lifecycle/reconnect/suspend measurements were not performed; the follow-up below records later duplex experiments and preliminary relative-rate estimates. Calibrated drift and latency remain unqualified. The local-only V5 build with SHA-256 `707a5f88…` is a distinct metadata-stamped image and was not the image used for this trial.

The pre-V5 PortAudio experiment establishes sequence errors in that host capture path, but does not locate the fault in firmware, USB, Windows, PortAudio or the recorder. It is counterevidence to treating PortAudio blocking capture as a definitive physical continuity oracle. A matched, hash-identified alternating API comparison remains useful. This pre-V5 experiment does not qualify playback, duplex, lifecycle recovery, clock drift or latency, and is separate from the later hosted-V5 capture-only results.

The sanitized [`sharpie-host-path-comparison-20261205.json`](physical/sharpie-host-path-comparison-20261205.json) binds the per-run receipts, sequence assessments, WAV/raw sizes and hashes, native recorder executable hash and the explicitly unrecorded per-run audio/HID ContainerId join. The post-reset [PnP recheck](physical/sharpie-pnp-postreset-recheck-20261205.json) confirms the marked board's UAC2/HID endpoints returned but does not identify its app image. The full captures are excluded from Git and retained in the [draft release bundle](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-821270ba1d4935ba91ae/utl01-current-image-host-path-20261205-v2.zip) (43,189,473 bytes, SHA-256 `985283a4160869dedc6d3045ffac83e02fec6bf936573f5d48170385091ae94c`). Its embedded `SHA256SUMS` validates the WAV/raw payloads and sanitized receipts. The earlier v1 bundle is retained in the same draft release; v2 is authoritative because it includes the final summary and manifest.

An earlier local follow-up regression run passed 75 Python/descriptor tests and the native C++17 sequence tracker after the duplex output-underflow correction; its historical receipt is [`host-tests-underflow-flag-20261205-final/receipt.json`](host-tests-underflow-flag-20261205-final/receipt.json). The current dirty worktree passes 91 Python tests, the native C++17 suite, and the pinned TinyUSB FIFO integration harness; the result is [`offline-tests.json`](../local-20261205-queue-final/offline-tests.json). The playback-queue profile target build and compiled descriptor audit PASS; its image is packaged at [`target-speaker-playback-queue/`](target-speaker-playback-queue/). Its later Sharpie installation and physical results are recorded under [Speaker playback-queue build and physical campaign](#speaker-playback-queue-build-and-physical-campaign--2026-12-05); hosted CI for the current dirty worktree has not run.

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

Subsequently, the hosted target artifact (`15fa9b8d…`) was app-only written and
readback-verified on Sharpie. The owner reset it, and the post-reset capture-only
tests above passed the 10 s and 5 min continuity gates. The local image identified
in this section (`707a5f88…`) remains distinct and physically untested.

## Post-reset 30-minute capture and duplex investigation — 2026-12-05

The same hosted V5 candidate was left running after the owner reset Sharpie. The
capture-only 30-minute native WASAPI run recorded 86,406,720 complete stereo
frames (1,800.14 s of WAVE data). Device-position gaps/overlaps, discontinuity
and timestamp flags, silent packets, buffer errors, event timeouts, and measured
packet-service deadline misses were all zero; maximum measured packet service
was 674 μs. The native recorder's `recordingDisposition` is PASS, while its
strict result is `INCONCLUSIVE` because the sequence oracle ran separately.

The independent oracle found a contiguous sequence over 86,406,229 indexed
frames, starting at sequence 0 after 491 startup-silence frames. Invalid,
mismatched, missing, duplicated, and reordered frame counts were all zero, so
internal sequence continuity is `PASS_FOR_THIS_CAPTURE`. The frozen 1,800-second
boundary expected 86,400,000 indexed frames and allowed at most 960 contiguous
post-window frames. The final index was 86,406,228, 6,229 frames past the target;
the predeclared boundary result is **FAIL**. The window was not widened after
this observation. The WAVE is 345,626,926 bytes (SHA-256
`3d76c4587c0d3d54d7a19ff19110530078742776818307d0d9dfebdf57b24df7`); raw PCM
SHA-256 is `a97dc9035f0e36bb6e641e31503c7fe6e93cf54c174d66462b2f6f49230ec330`.
The full capture and separate assessments are indexed in the
[machine-readable qualification record](physical/sharpie-pr75-after-reset-qualification-20261205.json).

The first-to-last packet QPC calculations for the 5-minute and 30-minute runs
estimate relative frame rates of approximately +92.9 ppm and +74.5 ppm against
nominal 48 kHz. This is an uncalibrated host-relative estimate, not proof of an
ESP32 oscillator error; timestamp mapping and endpoint service behavior remain
possible contributors. It is consistent with the 30-minute nominal-window
overrun and needs an independent timing reference before a clock claim can pass.

Two 10-second PortAudio blocking duplex trials also **failed** the sequence
oracle. Both used the Sharpie playback/capture pair and had a verified Windows
PnP ContainerId join to its HID interface. The low-latency request reported
14,808 missing, 246 duplicated, and 1,706 reordered frames; the high-latency
request reported 14,028 missing, 149 duplicated, and 1,899 reordered frames.
Both captured exactly 480,000 host frames and reported zero PortAudio overflow
or underflow flags, but the loop serialized `write(480)` then `read(480)` and
took 10.294 s / 10.283 s respectively; measured median loop service was 14.990
ms / 14.319 ms against a 10 ms block. The host receipt has no WASAPI device
positions, and the HID callback verdict is INCONCLUSIVE because the observed
active generation did not match the evaluator's single-increment assumption.
These are real failures of these measured runs; attribution between blocking
host servicing, Windows/PortAudio buffering, and firmware remains unresolved.

A separate 10-second PortAudio blocking capture-only run on the reported V5
installation also **failed**: 11,788 missing, 202 duplicated, and 1,846
reordered frames; 587 startup-silence frames exceeded the fixed 528-frame
allowance; and the final sequence exceeded the expected endpoint by 9,461
frames. PortAudio reported zero input-overflow and evidence-queue-overflow
blocks, while median loop service was 15.232 ms for 480-frame/10 ms blocks.
This supports the blocking capture path as a major contributor without
localizing any particular missing frame to PortAudio, Windows, USB, or firmware.
The utility source hash is not bound in this run receipt; the CLI working tree
was being updated concurrently, so this trial is retained with that provenance
limitation rather than assigned to a source revision.

As an isolation experiment, native event-driven WASAPI capture ran for 15 s
while a separate PortAudio output-only stream sent a 10-second indexed source.
The capture sequence passed internal continuity over 719,989 indexed frames
with 491 startup-silence frames and no sequence errors; native position,
packet, buffer, timeout, and service-deadline counters were zero. The overlap
was about five seconds by command timing, but no shared-clock start/stop receipt
or per-run PnP join was captured. A single post-run HID snapshot of the last
inactive playback generation reported sequence errors; without a baseline and
timeline it is diagnostic evidence, not a strict per-run TX verdict. This split
test is not a full-duplex PASS.

The sanitized receipts, boundary/continuity JSON, and audio payload hashes are
listed under [`physical/`](physical/). The existing v2 draft-release bundle
contains the earlier 10-second and 5-minute capture payloads; it does not
contain the new 30-minute, PortAudio capture-only, blocking-duplex, or
split-client WAV/RAW files. Those newer payloads are not in Git or the existing
release asset at this evidence snapshot, so they are not retrievable from the
linked bundle; the receipts retain their hashes. Full-duplex transport,
callback-serviced host qualification, on-wire delivery, lifecycle/reconnect,
suspend/resume, calibrated clock drift, and end-to-end latency remain
unqualified. PR #75 stays Draft/HOLD.

## Callback-serviced transport and scheduler discriminator — 2026-12-05

The host evaluator now has a simultaneous PortAudio callback-serviced duplex
mode, separate bounded WAV writing, per-callback timing and status counters,
and a strict callback-deadline failure condition. Two 10-second exclusive
duplex trials ran on the selected Sharpie playback/capture endpoints at 480 and
960 frames per callback. Both produced exactly 480,000 host capture frames and
480,000 source frames. Both **failed** the capture sequence oracle: the 480
frame trial began at index 183 and contained a 640-frame forward gap; the 960
frame trial began at 182 and contained a 704-frame gap. The selected audio
endpoints and HID shared a verified Windows PnP ContainerId in each run.

The host callbacks had zero PortAudio underflow/overflow flags, zero evidence
queue overflow and zero measured callback deadline misses. Their p50/p95/p99
service times were 244/306/404 μs (maximum 482 μs) at 480 frames and
480/757/795 μs (maximum 886 μs) at 960 frames. Fresh HID reports still failed
playback sequence integrity: the 480-frame trial recorded 123,174 missing and
122,278 reordered frames; the 960-frame trial recorded 107,745 missing and
107,830 reordered frames. These HID counters are application callback
observations, not on-wire USB delivery proof. The host capture gaps and
firmware callback counters are distinct observations and do not by themselves
locate one common loss point.

An output-only 10-second callback trial then failed with no capture stream open. It sent 480,000 frames with zero host callback deadline misses or output-underflow flags, yet the firmware callback reported 238,336 missing and 238,336 reordered frames. The exploratory receipt lacked exact installed-image and host-source provenance. A fourth reusable probe reproduced those counters on the owner-reported hosted V5 image and verified the selected audio/HID ContainerId binding; its prior app SHA was not reread in-run, and its recorded 86,136-byte `utl01.py` differs from the later 86,194-byte current file. A fifth independent repeat used the current evaluator, reproduced the same callback counters, and recorded matching current host hashes; it also did not reread the app. See the [fourth sanitized receipt](physical/playback-only-reported-v5-20261205/sharpie-playback.public.receipt.json) and [fifth sanitized receipt](physical/playback-only-v5-repeat-10s-20261205/sharpie-playback.public.receipt.json). These results rule out the capture endpoint as the sole condition but do not distinguish host, USB, TinyUSB or component buffering, and they do not qualify the core-1 candidate.

## Speaker-core1 scheduler comparison — 2026-12-05

The core1 image has application SHA-256
`8166743c460e00d921c472231e00de54bf3e6439d8dace0bf2a2dfa702533003`.
It moves the speaker worker to core 1 at priority 5 while TinyUSB remains on
core 0 at priority 5; the microphone worker is also on core 1. The UAC2 stereo
PCM16/48 kHz plus HID compiled descriptor audit passes. Its source profile uses
ESP-IDF v5.5.6 at `880a203ae603d08a94d06aa01e0d6761958e5e9e` and Xtensa GCC
14.2.0 (`esp-14.2.0_20260121`). The source snapshot digest is
`0aed03058e4722dd61b4a3926b4a0e5d4b426a9700142f18208a94b6118bdde3` over base
commit `0c6543373789f7bc2f6f23069c380c3689a85d4a` plus the profile files. The
manifest's one apparent patcher-byte difference from HEAD is only a CRLF ending
change; the other listed component/config files normalize to HEAD. The package
source and image checksums verify. See [`target-speaker-core1/`](target-speaker-core1/)
for the application, manifests and app-only install procedure.

Sharpie was app-only written at `0x10000`; esptool write verification and an
independent readback both matched the 226,976-byte application hash above.
The private flash receipt is
[`speaker-core1-install-20261205/flash-receipt.json`](physical/speaker-core1-install-20261205/flash-receipt.json).
No bootloader, partition table or eFuse was written. After the owner reset the
board, Windows again enumerated its UTL audio endpoints.

A 10-second exclusive WASAPI output-only run used 480-frame callbacks and
verified the selected playback endpoint's PnP ContainerId association with the
selected HID diagnostic interface. The host generated exactly 480,000 source
frames over 1,000 callbacks, with zero PortAudio output-underflow callbacks and
zero measured callback deadline misses. Callback service-time p50/p95/p99/max
was 237/389/416/1,532 μs. Fresh firmware playback-callback status **FAILED**:
238,336 missing frames, 238,336 reordered frames, and 238,728 sequence
mismatches; duplicate frames, invalid bytes and firmware callback-budget
overlaps were zero. The run binds the exact readback hash and current host-source
hashes. See the [sanitized physical receipt](physical/playback-only-core1-10s-20261205/sharpie-playback.public.receipt.json).
This reproduces the V5 callback-level failure, so speaker-task affinity alone
did not fix it. The receipt measures application callback acceptance, not USB
OUT wire delivery or acoustic output. The physical run fails playback
continuity; it does not qualify full-duplex transport.

The raw WAV/PCM run payload remains local. The preserved build receipt's
`physical_qualification: NOT-RUN` records its original build-time state; the
later physical FAIL is recorded separately above. The core1 package therefore
remains a useful controlled discriminator, not an accepted audio profile.
The aggregate callback-serviced receipt contains six trials; the core1 run is recorded separately. Baseline WAV hashes and the receipt are in
[`physical/callback-serviced-qualification-20261205.json`](physical/callback-serviced-qualification-20261205.json).

The component source audit also found a configuration-unit defect. Kconfig
documents `CONFIG_UAC_SPK_NEW_PLAY_INTERVAL` in milliseconds and sets it to
100, while `usb_device_uac.c` compares `esp_timer_get_time()` (microseconds)
against `100 * CONFIG_UAC_SPK_NEW_PLAY_INTERVAL`. The effective silence threshold in the preserved V5/core1 images is therefore
10,000 μs (10 ms), not the documented 100 ms. After such a gap the OUT FIFO
is cleared and a 5 ms startup prefill is requested again. This can discard
audio during host scheduling gaps but does not by itself explain the observed
reorder counts. A separate queue overlay corrects the unit conversion; it is
now installed and physically tested. Its mixed target-prefix/full-stream
results are recorded in the following playback-queue campaign section.


## Speaker playback-queue build and physical campaign — 2026-12-05

The separate bounded playback-queue profile passes its pinned ESP-IDF 5.5.6 target build and compiled descriptor audit. The application is 227,936 bytes with SHA-256 `a542e5cb4817910e7b301cf4df46b4ca4c808874fd629bee9ad8128161c256da`; source-tree SHA-256 is `387792135ab948b84572d67f1a22e013d814715a2dbb4b978665bfcd1d70ee13`. Offline qualification passed 91 Python tests, the native C++17 suite and pinned TinyUSB FIFO integration before the target build. The artifact bundle, source/toolchain receipts and app-only install instructions are in [`target-speaker-playback-queue/`](target-speaker-playback-queue/).

Sharpie was app-only written with this image; the readback receipt matches the application SHA-256 above. Blankie was untouched. At campaign close Sharpie remained on the queue profile with its UTL playback, capture and HID endpoints present and playback inactive. The original build receipt's `physical_qualification: NOT-RUN` records state at build time; installation evidence is in [`flash-receipt.json`](physical/playback-queue-install-20261205/flash-receipt.json). The compiled descriptor audit remains ELF-derived evidence, not an on-wire capture. A recovered failed compile caused by staging omission of `hid_status.hpp` is retained in [`target-build-failures/queue-stage-20261205/attempt-3-missing-hid-status/`](target-build-failures/queue-stage-20261205/attempt-3-missing-hid-status/); the repeat build succeeded after the staged header was added.

### ID 3 post-source drain sweep — 2026-12-05

The six-run follow-up varied WASAPI post-source event wakes while holding the deterministic source and diagnostic firmware fixed. Every host submission passed; no strict full-source trial passed. The three 2-wake runs were consistently 353 frames short and passed the target based on error-free Report 2 spans. One 3-wake run failed inside the target; the repeat had 135 reordered frames after the source. The 12-wake run reached the source end and then produced 4,431 callback sequence mismatches. The prior ID 3-only prefix PASS labels for the clean 3-wake repeat and 12-wake run are now **INCONCLUSIVE** because no direct Report 2 control-read bracket was retained. ID 3 queue depth returned to zero and showed no cumulative full, stale, invalid-packet or sampled FIFO-overflow observations.

The 12-wake receipt and earlier [prefix adjudication](physical/queue-diag-id3-drain-sweep-20261205/drain12-target-prefix-adjudication.json) remain unchanged as historical artifacts. The current [prefix reassessment](physical/queue-diag-id3-drain-sweep-20261205/prefix-reassessment-after-control-bracket-review.json) records **INCONCLUSIVE / full-source FAIL**. Three subsequent [tail-wait/control-bracket trials](physical/queue-diag-id3-tailwait7-control-bracket-20261205/README.md) requested 7, 7 and 1 ms and all observed another event after about 10 ms. One failed in the target; two qualified their prefixes using ordered control Report 2 / ID 3 / Report 2 reads before failing full-source continuity with 135/136 post-prefix reorders. This does not establish on-wire delivery or qualify a drain configuration. Queue depth returned to zero and no cumulative full, stale, invalid-packet or sampled FIFO-overflow observations occurred.

PortAudio output-only queue trials at 48-, 480- and 960-frame blocks passed host-source checks but failed the firmware playback callback oracle with roughly 238k missing/reordered/mismatched frames. The retained deterministic source passed the Python and C++ offline oracles. A first native-renderer physical attempt timed out because of its own padding/partial-buffer defect and is not firmware qualification. The corrected native renderer's offline build passed with zero warnings/errors, and its self-test passed 19 assertions without opening an audio stream.

The corrected direct exclusive event-driven WASAPI 480,000-frame run submitted the exact frame count using a 480-frame buffer with zero event timeouts; the callback received 479,673 contiguous frames, 327 short at stop. Its [corrected native receipt](physical/native-wasapi-playback-queue-10s-20261205/sharpie-native-wasapi-queue-10s-trial2.public.receipt.json) records that run. Three guard runs each submitted all 482,400 frames (480,000 target + 2,400 guard) with zero event timeouts. Each passed the target prefix with zero sequence errors, but each failed the full stream: the callback ended 532/385/385 guard frames short. The deterministic 482,400-frame source oracle passed. The [campaign summary](physical/native-wasapi-queue-stop-guard-20261205/campaign-summary.json), [protocol](physical/native-wasapi-queue-stop-guard-20261205/protocol.json), [source oracle](physical/native-wasapi-queue-stop-guard-20261205/source-oracle.json), [guard receipt 1](physical/native-wasapi-queue-stop-guard-20261205/sharpie-native-wasapi-guard.public.receipt.json), [guard receipt 2](physical/native-wasapi-queue-stop-guard-20261205/sharpie-native-wasapi-guard-trial-02.public.receipt.json), and [guard receipt 3](physical/native-wasapi-queue-stop-guard-20261205/sharpie-native-wasapi-guard-trial-03.public.receipt.json) retain the evidence. The earlier failed tool attempt is in its [renderer-timeout receipt](physical/native-wasapi-playback-queue-10s-20261205/sharpie-native-wasapi-queue-10s-timeout.public.receipt.json). Full-stream FAIL and target-prefix PASS are separate results. A tail-only shortfall is consistent with stop/lifecycle queue drain but is unconfirmed. The HID Feature report ID 3 profile passes the pinned build, app-only install/readback, Windows UAC enumeration and physical Feature GET_REPORT. Three 482,400-frame trials passed their 480,000-frame prefix but failed the full source by 190/385/385 frames. Two 487,200-frame extensions passed the earlier 482,400-frame prefix and ended 353 frames short. Queue/FIFO counters were balanced and showed zero full, stale, invalid or sampled FIFO-overflow events. This supports a stop-boundary-dependent loss, not a proven USB wire result. See the [five-trial campaign summary](physical/queue-diag-id3-guard-20261205/campaign-summary.json), [strict-verdict correction](physical/queue-diag-id3-guard-20261205/trial-01-verdict-correction.json), and [extended-tail protocol](physical/queue-diag-id3-tail-extension-20261205/protocol.json). These HID reports are application callback evidence, not USB-wire proof; audible output and roundtrip latency were not measured. Bus reset/unmount/suspend/resume recovery, stop/restart callback admission, FIFO-overwrite pressure and USB-wire continuity remain open. PR #75 remains Draft/HOLD.

### Post-reset two-wake replay — 2026-12-05

Three exact 487,200-frame exclusive-WASAPI playback trials followed the owner reset of Sharpie. Each renderer passed, submitted the source/hash exactly, negotiated a 10 ms period and 480-frame buffer, and completed two required drain wakes. The host explicitly bound playback to Sharpie HID with Windows PnP ContainerId. Every Report 2 / Feature ID 3 / Report 2 bracket was stable. All three 482,400-frame target prefixes passed; all three strict full-source trials failed. Trial 1 indexed 487,140 frames with no sequence errors (60 short). Trials 2/3 indexed through the end but recorded 135 post-target reorders each, first expected 487,200 / received 486,240.

The optional nominal 7 ms wait was variable: 5.575 ms/no event, 9.960 ms/no event, 9.937 ms/one event. The first sub-timeout measurement is unexplained; it is not evidence of a reusable drain interval. Queue depth returned to zero and enqueue/dequeue byte/packet totals balanced. Cumulative full/stale/invalid-packet and sampled FIFO-overflow counters remained zero. These remain application callback and host event observations, not USB OUT wire proof. No reliability or full-source pass was achieved.

A source review found that firmware field first_discontinuity records the first valid sequence mismatch after synchronization. In the earlier target failure, expected 960 / received 0 at callback 29 is a backward sequence observation; the separate 960 invalid-codeword-frame count has no recorded positions, so chronology and cause remain unresolved. Do not call this proof of a 960-frame reset/replay. The queue prefill/high-water of 960 bytes is only 240 stereo PCM16 frames. A derived startup-silence estimate is 384 frames (8 ms) in the two early failures, clean 3-wake/7-ms repeats and post-reset repeats, and 432 frames (9 ms) in the 1-ms probe and post-reset trial 1. It is inferred from byte/index counters, not directly reported or causal evidence. See the [startup-anomaly source review](physical/queue-diag-id3-postreset-tailwait7-20261205/startup-anomaly-source-review.json).

Sharpie remains on the speaker-playback-queue-diag profile. The post-trial read-only check found its PnP-bound playback/capture endpoints present, playback inactive and queue empty. The app hash is inherited from a prior readback; no immediate pre-trial flash reread occurred. Blankie and COM16/COM27 were untouched. The [post-reset campaign folder](physical/queue-diag-id3-postreset-tailwait7-20261205/README.md) includes three declared protocols, sanitized receipts, machine-readable outcomes, final device state and source review.

## Complete capture archive and checkpoint

The [checkpoint](../../docs/UTL01-CHECKPOINT-20261205.md#evidence-recovery) provides authenticated download/verification/restore commands for all 41 WAVs. The [archive manifest](physical/wav-evidence-archive-20261205.json) pins each file and the immutable uploaded asset bytes. Full payloads are outside Git; all original local files remain. See the [current offline qualification receipt](checkpoint-20261205/offline/offline-tests.json) for the publication software check, distinct from physical trials.
