# Specimen catalogue

Status at programme creation (2026-11-28): **0 implemented specimens, 0 built firmware, 0 physically qualified USB audio specimens.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSP-03 / RAG-S3-ACCEL-001 | Isolated kernels and S3 backends | [PR #20](https://github.com/techrote/USBaudio-ESP32S3/pull/20) | ESP32-S3 benchmark; no USB audio | Initial dot build PASS; expanded CI pending | 46/46 ×4 at d989aeb; analytic oracle executed | NOT-RUN | [Specimen](../specimens/dsp/DSP-03-rag-s3-accel-001/README.md), [RAG](rag/S3-ACCELERATION-001.md) |
| TOP-01 / USB-TOPOLOGY-001 | Packed and padded 24-bit stereo UAC2 | [Draft PR #44](https://github.com/techrote/USBaudio-ESP32S3/pull/44), refs [Issue #2](https://github.com/techrote/USBaudio-ESP32S3/issues/2); source head [`9aca05d`](https://github.com/techrote/USBaudio-ESP32S3/commit/9aca05d9dc75ce05253ebaaf23e43f0d9a6c2264) | ESP32-S3 full-speed; UAC2 48 kHz, stereo PCM24 | 4/4 local pinned profiles PASS | 21 host-oracle + 16 descriptor/budget tests PASS; [TOP-01 hosted workflow PASS](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47025776848) | NOT-RUN | [Specimen](../specimens/usb-topology/TOP-01-packed24/README.md); [build receipts](../specimens/usb-topology/TOP-01-packed24/evidence/build/); WASAPI and physical enumeration NOT-RUN |

The listed implementations remain evidence-scoped research candidates; TOP-01 is a build- and offline-host-qualified candidate, not a physically qualified USB audio device. Keep failed, superseded and inconclusive candidates discoverable. Do not count a plan, issue, simulation or untested source as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md) for status semantics.
