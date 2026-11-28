# Specimen catalogue

Status as of 2026-11-28: **TRN-01 has pinned builds and physically enumerates/streams as UAC on Windows; sustained exact audio integrity is not qualified. A USB-IN-paced firmware correction is built locally and awaits physical testing.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSP-03 / RAG-S3-ACCEL-001 | Isolated kernels and S3 backends | [PR #20](https://github.com/techrote/USBaudio-ESP32S3/pull/20) | ESP32-S3 benchmark; no USB audio | Initial dot build PASS; expanded CI pending | 46/46 ×4 at d989aeb; analytic oracle executed | NOT-RUN | [Specimen](../specimens/dsp/DSP-03-rag-s3-accel-001/README.md), [RAG](rag/S3-ACCELERATION-001.md) |
| TRN-01 | TRN / native USB Audio Class digital duplex | [Source](../specimens/usb-transport/TRN-01-espressif-uac/README.md); USB-TRANSPORT-001 (#1); [Draft/HOLD PR #23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | ESP32-S3, UAC2 full-speed, 2-in/2-out, PCM16/48 kHz, explicit playback feedback | ESP-IDF 5.5.6 pinned USB-paced baseline and 1 ms comparison builds; artifact hashes recorded | Windows utility strict Release build and negative self-check PASS locally; prior native CTest hosted PASS, current revision rerun pending | UAC render/capture physically enumerate; prior baseline and 1 ms trials show identity loss; USB-paced image is not installed; Board B reserved | [Qualification](../specimens/usb-transport/TRN-01-espressif-uac/QUALIFICATION.md), [RAG](rag/USB-UAC-001-TRN-01.md) |

The catalogue contains independent implementation records in Draft/HOLD; TRN-01 remains unqualified for sustained audio integrity. Keep failed, superseded and inconclusive candidates discoverable. Do not count a plan, issue, simulation or short enumeration as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md) for status semantics.
