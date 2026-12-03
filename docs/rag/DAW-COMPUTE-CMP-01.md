---
id: CMP01-USB-BULK-001
version: 0.1.0
as_of: 2026-12-03
status: draft-hold
source_commit: 3b590a5f95cf449bb751a8bfa535c5ad0277f3c3
---

# CMP01-USB-BULK-001 — CDC bulk Q15 compute specimen

## CMP01-USB-BULK-001 — bounded stateless Q15 FIR over CDC-ACM

**IMPLEMENTED / BUILD-REPRODUCED / HOST-REPRODUCED locally; PHYSICAL NOT-RUN.** CMP-01 is an independent ESP32-S3 application using ESP-IDF 5.5.6 at commit `880a203ae603d08a94d06aa01e0d6761958e5e9e` and the exactly pinned `espressif/esp_tinyusb` 2.0.0 package with generated transitive source hashes in its Component Manager lock. The USB transport is CDC-ACM, whose data interface uses bulk OUT and IN. Its `CMP1` request and response records are private application payloads; they do not define a new USB class, UAC audio profile, or vendor-specific interface. The pinned target is ESP32-S3 full-speed native USB-OTG. No board or connector has been physically identified.

The only compute job is a stateless 8-tap Q15 FIR over a 1..128-sample signed-int16 vector with zero prior history. It uses coefficients `[16384, 8192, 4096, -2048, 1024, -512, 256, -128]`, rounding half away from zero and int16 saturation. The request echoes a 32-bit transaction ID in the response. A fixed 24-byte header carries separate IEEE CRC-32 values for header bytes 0..19 and payload. The request maximum is 258 bytes; the response maximum is 262 bytes. Four 512-byte CDC chunks, one waiting compute job and two outgoing responses bound application queues. A 250 ms input-idle expiry handles partial frames; the host applies a one-second complete-response deadline by default and has explicit timeout recovery through input-buffer clear/reopen. Bulk transfer remains best effort and makes no audio scheduling guarantee.

**HOST-REPRODUCED**: local protocol/reference/client suite passed 17/17; exact statuses and compiler/target receipts are in the [specimen evidence tree](../../specimens/daw-compute/CMP-01-cdc-fir/evidence/). The portable C conformance executable is part of hosted CI; it is **NOT-RUN locally** when no native compiler is available. **BUILD-REPRODUCED**: exact pinned ESP32-S3 build outputs and SHA-256 receipt are listed after the local build. **NOT-RUN**: physical enumeration, actual USB transfer, host-driver compatibility, device compute time, end-to-end performance, DAW routing and reconnect behavior.

The matched hypothesis is explicit and reversible: for tiny FIR blocks, USB overhead may exceed local Python work; retain that negative result if observed. The host CLI records full transaction wall time, host process CPU, device compute-and-pack time, and bit-exact local output for identical generated vectors. These measurements are not DAW-real-time validation and do not generalize beyond this kernel/vector/host/device combination.

**DOCUMENTED upstream basis:** [Espressif `esp_tinyusb` 2.0.0](https://components.espressif.com/components/espressif/esp_tinyusb/versions/2.0.0) and the [ESP-IDF v5.5.6 serial-device example](https://github.com/espressif/esp-idf/tree/880a203ae603d08a94d06aa01e0d6761958e5e9e/examples/peripherals/usb/device/tusb_serial_device). These sources document the API/class path only; they are not evidence of this firmware's physical enumeration.
