---
id: CLU05-DIRECT-USB-RPC-001
version: 1.0.0
as_of: 2026-12-03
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

## CLU05-MEASURE-001 — Measurement harness, results not yet collected

**BUILD-REPRODUCED; physical measurements NOT-RUN.** The host firmware schedules 25 sequential exchanges for each 1-, 16-, 64- and 256-sample request. It reports RPC RTT nearest-rank p50/p95/p99/max, worker final-chunk queue wait and compute time, validated-harness sample rate, byte totals, mismatch/transfer failures, and host free/largest internal heap and host-task stack high-water mark. These are implemented telemetry fields; no S3 runtime values, CPU utilization, worker stack margin, in-flight-depth comparison or single-S3 matched baseline has been measured.

## CLU05-RECOVERY-001 — Bounded host fault response

**SOURCE-REVIEWED; hardware NOT-RUN.** The application waits up to two seconds for each submitted transfer's completion callback. It does not call the pinned ESP-IDF endpoint halt/flush/clear APIs in that fault path: endpoint flush is documented as potentially blocking, and the pinned HCD halt implementation waits for a port-max task notification. If callbacks have not retired by the deadline, the host application stops while retaining the USB-owned transfer buffers; resetting the host board is the documented manual recovery.

Pinned sources: [ESP-IDF v5.5.6 USB Host API](https://github.com/espressif/esp-idf/blob/880a203ae603d08a94d06aa01e0d6761958e5e9e/components/usb/include/usb/usb_host.h#L542-L560), [DWC HCD halt command](https://github.com/espressif/esp-idf/blob/880a203ae603d08a94d06aa01e0d6761958e5e9e/components/usb/hcd_dwc.c#L1771-L1787), [blocking HCD pipe-event wait](https://github.com/espressif/esp-idf/blob/880a203ae603d08a94d06aa01e0d6761958e5e9e/components/usb/hcd_dwc.c#L710-L724). A software reset/re-enumeration trial has not been executed.

## CLU05-PHYSICAL-001 — Direct peer qualification

**NOT-RUN.** Board-specific native connector routing, VBUS source/current capability, backfeed behavior and physical roles have not been admitted. No cable was connected between boards. Host/worker enumeration, RPC result exchange, disconnect/reconnect, transfer fault injection, sustained operation and on-device performance/resource measurement remain outstanding. Do not infer computational offload or useful throughput from source, native execution or firmware compilation.

This is a vendor-specific USB bulk compute experiment, not USB Audio Class, USB audio continuity qualification or a real-time audio deadline guarantee. Keep the candidate Draft/HOLD until owner-approved electrical admission and physical evidence exist.
