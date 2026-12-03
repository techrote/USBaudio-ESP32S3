# Specimen catalogue

Status at programme creation (2026-11-28): **0 implemented specimens, 0 built firmware, 0 physically qualified USB audio specimens.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSP-03 / RAG-S3-ACCEL-001 | Isolated kernels and S3 backends | [PR #20](https://github.com/techrote/USBaudio-ESP32S3/pull/20) | ESP32-S3 benchmark; no USB audio | Initial dot build PASS; expanded CI pending | 46/46 ×4 at d989aeb; analytic oracle executed | NOT-RUN | [Specimen](../specimens/dsp/DSP-03-rag-s3-accel-001/README.md), [RAG](rag/S3-ACCELERATION-001.md) |
| CLU-05 / direct USB RPC | USB-cluster compute; vendor-bulk Q15 FIR RPC | [Specimen](../specimens/usb-cluster/CLU-05-direct-usb-rpc/README.md), [PR #49](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | ESP32-S3 host + worker; vendor-specific full-speed bulk, no USB Audio Class | Hosted ESP-IDF 5.5.6 host + worker builds PASS at `4fce27d`; build receipts and firmware bundles in [CI run 47218224247](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47218224247) | Native CTest + ASan/UBSan PASS in same run | NOT-RUN | Artifacts: [host](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47218224247/artifacts/15781015477), [worker](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47218224247/artifacts/15780357052), [native tests](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47218224247/artifacts/15781305157); no physical RPC or audio-continuity claim |

Two implemented research specimens are proposed in Draft/HOLD; neither is a qualified USB audio device. Keep failed, superseded and inconclusive candidates discoverable. Do not count a plan, issue, simulation or untested source as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md) for status semantics.
