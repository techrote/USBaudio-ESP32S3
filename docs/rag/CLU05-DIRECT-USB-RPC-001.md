---
id: CLU05-DIRECT-USB-RPC-001
version: 1.3.0
as_of: 2026-12-04
status: DRAFT-HOLD
tags: [esp32-s3, usb-host, tinyusb, vendor-bulk, rpc, dsp-offload]
---

# CLU-05 direct ESP32-S3 USB bulk RPC

This note records the software implementation and CI evidence for [issue #15](https://github.com/techrote/USBaudio-ESP32S3/issues/15) and [Draft PR #49](https://github.com/techrote/USBaudio-ESP32S3/pull/49). It does not claim direct peer communication or physical qualification.

## CLU05-BUILD-001 — Pinned host and worker images

**BUILD-REPRODUCED.** CI run [47223419297](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47223419297) built the separate ESP32-S3 USB Host and TinyUSB vendor-bulk worker projects from source commit `81c0da136186fb55429823d807c99c8baefb1c2d`.

- SDK: ESP-IDF v5.5.6, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`.
- Compiler: `xtensa-esp-elf-gcc 14.2.0`.
- Host app: 221,552 bytes; SHA-256 `6239c2f74c47d0daf89985eceaf65670351891ba892f6fc2b8db7a46dc87d963`.
- Worker app: 218,528 bytes; SHA-256 `540152bcd459ac6c6241ca6e95e4780ddcca3197b608822cf924dfbea2759e8b`.
- Host artifact: [bundle](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47223419297/artifacts/15783520209), archive SHA-256 `b262cff16ed6a002e029549db8ec0e14563c6e0e220515b86cc43ccee27ca50a`.
- Worker artifact: [bundle](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47223419297/artifacts/15783360815), archive SHA-256 `8f7fa120b301627cb896f8260d823501921f492d0f8e4d17a285fe325f1178c5`.

Both build receipts, SDK configuration, dependency locks, bootloader, partition table, ELF/map files and application images were extracted from CI artifacts. Every receipt-listed file present in the bundle was rehashed locally; byte lengths and SHA-256 values matched the receipts and `SHA256SUMS`.

## CLU05-HOST-001 — Portable protocol oracle

**HOST-REPRODUCED.** [Native test artifact](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47223419297/artifacts/15783215352) records CTest 1/1 passing with GCC warnings-as-errors, AddressSanitizer and UndefinedBehaviorSanitizer. Tests cover frame encoding and CRC, parser fragmentation/corruption recovery, session and transaction validation, FIR reference vectors, and USB packet-multiple request sizing for TinyUSB's terminating ZLP.

The wire protocol uses versioned little-endian frames, CRC-32, a HELLO-established session, strictly increasing transaction IDs, bounded parsing and an 8-tap Q15 FIR job with a separate host numerical reference. Passing these native tests establishes codec/oracle behavior; it does not establish USB enumeration or on-wire exchange.

## CLU05-REPLAY-002 — Golden offline transcript and response-fault injection

**HOST-REPRODUCED** at local source commit `8eec07071dddd12c85e822f5056bb6a41f3819c1`, after ordinary merge commit `c978c55905bcb719ea98ec32659faca1415630b3` integrated current `main` `21ec077427e4faac0a88d757763e86d1d671fb52`.

- Fixture: [`clu05-v1-session.hex`](../../specimens/usb-cluster/CLU-05-direct-usb-rpc/tests/fixtures/clu05-v1-session.hex), six direction-tagged frames (HELLO, then FIR transactions 1 and 2), fixed session ID `0xA1B2C3D4`, deterministic inputs and zeroed timing fields. Replies are generated from the production `clu05_frame_encode` and `clu05_execute_request` behavior and checked byte-for-byte. This is an offline golden transcript, **not a physical USB capture**.
- Replay: native tests fragment and feed request/reply bytes through `clu05_parser_feed`; the worker oracle executes decoded requests. The host side validates response opcode, session, transaction, sample count and payload length through `clu05_validate_response`, now shared with host firmware.
- Injected cases: corrupted CRC followed by valid recovery; no response; duplicate transaction 1 while waiting for transaction 2; transaction 2 arriving before transaction 1; and responder loss after a partial frame. The missing/lost cases advance a deterministic test clock to the shared `CLU05_RPC_TIMEOUT_MS` (2,000 ms) boundary; they do not sleep or call USB transfer APIs.
- Local checks: after the repository-root lookup correction in commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b`, CMake 3.31.6/CTest with MSVC 19.38.33145 passed 2/2, including a test configured to run from repository root. Direct execution of `build/Debug/clu05_protocol_tests.exe` from repository root passed. GCC 13.3.0 in WSL passed from repository-root working directory with `-Wall -Wextra -Wpedantic -Werror`, AddressSanitizer and UndefinedBehaviorSanitizer. Output: `CLU-05 protocol tests: PASS`.
- Hosted baseline: exact-head run [47275489093](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275489093) passed 3/3 native, host firmware and worker firmware jobs on prior head `d461fdd`; [RAG 47275489069](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275489069) passed 2/2 and [WLD 47275489092](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275489092) passed 1/1. These runs predate the replay work.
- Hosted follow-up: exact-head run [47334193401](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47334193401) at pre-fix head `7822f50` passed host and worker ESP-IDF firmware builds and CTest, then failed only when its post-CTest direct executable launch ran from repository root. The loader at that head tried the build-directory filename and specimen-relative `tests/fixtures` path, but not `specimens/usb-cluster/CLU-05-direct-usb-rpc/tests/fixtures`. Commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b` adds that repository-root candidate and a CTest regression that runs from repository root. The original failed exact-head result is preserved. Corrected head `c96b29dd6f371893caa4838ba8a5388af1520ea9` passed the native, host firmware and worker firmware jobs in [run 47335857283](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283); RAG and WLD checks passed in [runs 47335857295](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857295) and [47335857572](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857572). Documentation-only commits `ce0173b4df7154cbf523b190fa829fe1f3eb6e95` and `4c06776549b67ec7256f869ec2e186591abd4ef9` each passed exact-head native and target builds and RAG/WLD checks: [47338660726](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47338660726), [47338660579](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47338660579), [47338660560](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47338660560); and [47340282427](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47340282427), [47340282270](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47340282270), [47340282448](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47340282448).
- Downloaded/rehashed hosted target-artifact snapshot: source `66760390f260dfc47e500dbfe003e58179d213dc`, tree `4733fddf6fbcd79d01ae470e9a9c48ab8a742053`. Host app 221,568 bytes, SHA-256 `d006d0a1ea46fe33eca0bdef4229e8371d71652b97afb3014914367ae97db68a`, [artifact 15845342914](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944069/artifacts/15845342914), archive SHA-256 `4733057895f0180e860667a2f307c8daae3510cef05d12c8d2e81595778dd70e`; worker app 218,528 bytes, SHA-256 `79aa8baaebf848e29f79f5aaae71da004dc1429445dafba14c9fbdf449467a00`, [artifact 15845183209](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944069/artifacts/15845183209), archive SHA-256 `06b6893b84eb2bcdc88de29196ae1e90c696052e6b5a580fcd9d60f4e5bc13a4`. Both receipts identify ESP-IDF v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, Xtensa GCC 14.2.0 and target esp32s3; the image files were downloaded and rehashed against both receipts and SHA256SUMS.
- Exact-head hosted checks at this source snapshot: [CLU-05 run 47343944069](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944069) passed native protocol and both target firmware jobs; [RAG run 47343944216](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944216) passed 2/2; [WLD run 47343943823](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343943823) passed 1/1. The 418d artifact tuple recorded in the earlier review is preserved in the specimen history; earlier exact build tuples at `4c067765`, `ce0173b` and `c96b29d` remain listed in the specimen README.
- Target status: a local ESP-IDF rebuild is **NOT-RUN** because ESP-IDF export reports its required tool registrations as uninstalled in this environment. Hosted target builds passed at the exact PR head. The application is still unqualified on physical USB hardware.

This evidence covers host-side framing, parser recovery, request execution and response correlation only. It does not exercise USB transfer timeout callbacks, host-controller fault handling, electrical behavior or board reset/re-enumeration.

## CLU05-MEASURE-001 — Measurement harness, results not yet collected

**BUILD-REPRODUCED; physical measurements NOT-RUN.** The host firmware schedules 25 sequential exchanges for each 1-, 16-, 64- and 256-sample request. It reports RPC RTT nearest-rank p50/p95/p99/max, worker final-chunk queue wait and compute time, validated-harness sample rate, byte totals, mismatch/transfer failures, and host free/largest internal heap and host-task stack high-water mark. These are implemented telemetry fields; no S3 runtime values, CPU utilization, worker stack margin, in-flight-depth comparison or single-S3 matched baseline has been measured. The host response-validator refactor in `8eec070` and unchanged worker built at corrected exact heads `c96b29d`, `ce0173b` and `4c06776` in hosted runs `47335857283`, `47338660726` and `47340282427`. No physical runtime measurements are represented by those builds.

## CLU05-RECOVERY-001 — Bounded host fault response

**SOURCE-REVIEWED; hardware NOT-RUN.** The application waits up to two seconds for each submitted transfer's completion callback. It does not call the pinned ESP-IDF endpoint halt/flush/clear APIs in that fault path: endpoint flush is documented as potentially blocking, and the pinned HCD halt implementation waits for a port-max task notification. If callbacks have not retired by the deadline, the host application stops while retaining the USB-owned transfer buffers; resetting the host board is the documented manual recovery.

Pinned sources: [ESP-IDF v5.5.6 USB Host API](https://github.com/espressif/esp-idf/blob/880a203ae603d08a94d06aa01e0d6761958e5e9e/components/usb/include/usb/usb_host.h#L542-L560), [DWC HCD halt command](https://github.com/espressif/esp-idf/blob/880a203ae603d08a94d06aa01e0d6761958e5e9e/components/usb/hcd_dwc.c#L1771-L1787), [blocking HCD pipe-event wait](https://github.com/espressif/esp-idf/blob/880a203ae603d08a94d06aa01e0d6761958e5e9e/components/usb/hcd_dwc.c#L710-L724). A software reset/re-enumeration trial has not been executed.

## CLU05-PHYSICAL-001 — Direct peer qualification

**NOT-RUN.** Board-specific native connector routing, VBUS source/current capability, backfeed behavior and physical roles have not been admitted. No cable was connected between boards. Host/worker enumeration, RPC result exchange, disconnect/reconnect, transfer fault injection, sustained operation and on-device performance/resource measurement remain outstanding. Do not infer computational offload or useful throughput from source, native execution or firmware compilation.

This is a vendor-specific USB bulk compute experiment, not USB Audio Class, USB audio continuity qualification or a real-time audio deadline guarantee. Keep the candidate Draft/HOLD until owner-approved electrical admission and physical evidence exist.
