# Specimen catalogue

Status at programme creation (2026-11-28): **0 implemented specimens, 0 built firmware, 0 physically qualified USB audio specimens.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSP-03 / RAG-S3-ACCEL-001 | Isolated kernels and S3 backends | [PR #20](https://github.com/techrote/USBaudio-ESP32S3/pull/20) | ESP32-S3 benchmark; no USB audio | Initial dot build PASS; expanded CI pending | 46/46 ×4 at d989aeb; analytic oracle executed | NOT-RUN | [Specimen](../specimens/dsp/DSP-03-rag-s3-accel-001/README.md), [RAG](rag/S3-ACCELERATION-001.md) |
| TRN-01 | TRN / native USB Audio Class digital duplex | [Source](../specimens/usb-transport/TRN-01-espressif-uac/README.md); USB-TRANSPORT-001 (#1); [Draft/HOLD PR #23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | ESP32-S3, UAC2 full-speed, 2-in/2-out, PCM16/48 kHz, explicit playback feedback | Source `a3b7186`; ESP-IDF 5.5.6; reproducible app/bootloader/partition hashes recorded | Windows utility locked build and offline negative self-check PASS; native C suite hosted CI pending; no target UAC | NOT-RUN; Board A has prior ESP-IDF 4.4.7 app and private verified backup; standard install authorized but not yet performed; Board B reserved | [Qualification](../specimens/usb-transport/TRN-01-espressif-uac/QUALIFICATION.md), [RAG](rag/USB-UAC-001-TRN-01.md) |

The catalogue currently contains independent implementation records in Draft/HOLD; none is an owner-qualified USB audio device. Keep failed, superseded and inconclusive candidates discoverable. Do not count a plan, issue, simulation or untested source as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md) for status semantics.
