# Specimen catalogue

Status at programme creation (2026-11-28): **0 implemented specimens, 0 built firmware, 0 physically qualified USB audio specimens.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TRN-01 | TRN / native USB Audio Class digital duplex | [Source](../specimens/usb-transport/TRN-01-espressif-uac/README.md); USB-TRANSPORT-001 (#1); [Draft/HOLD PR #23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | ESP32-S3, UAC2 full-speed, 2-in/2-out, PCM16/48 kHz, explicit playback feedback | PASS, ESP-IDF 5.5.6; immutable source `8bf823d`; app SHA and descriptors recorded | Windows utility PASS; pre-install host inventory only; no target UAC | NOT-RUN; COM22/COM23 blank, bootloader/partition write gate pending | [Qualification](../specimens/usb-transport/TRN-01-espressif-uac/QUALIFICATION.md), [RAG](rag/USB-UAC-001-TRN-01.md) |

Keep failed, superseded and inconclusive candidates discoverable. Do not count a plan, issue, simulation or untested source as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md) for status semantics.
