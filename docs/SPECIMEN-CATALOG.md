# Specimen catalogue

Status at programme creation (2026-11-28): **0 implemented specimens, 0 built firmware, 0 physically qualified USB audio specimens.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSP-03 / RAG-S3-ACCEL-001 | Isolated kernels and S3 backends | [PR #20](https://github.com/techrote/USBaudio-ESP32S3/pull/20) | ESP32-S3 benchmark; no USB audio | Initial dot build PASS; expanded CI pending | 46/46 ×4 at d989aeb; analytic oracle executed | NOT-RUN | [Specimen](../specimens/dsp/DSP-03-rag-s3-accel-001/README.md), [RAG](rag/S3-ACCELERATION-001.md) |

| WLD-01 / WLD-HOST-001 | WILD-CARD / nonlinear feedback audio instrument | [Issue #12](https://github.com/techrote/USBaudio-ESP32S3/issues/12) | Host-only Python batch renderer; no USB profile | Python 3.13 host execution; no firmware build | Deterministic WAV, matched linear A/B, tail probe and unittest witness PASS | NOT-RUN | [Specimen](../specimens/wildcard/WLD-01-nonlinear-feedback/README.md), [RAG](rag/WLD-01-NONLINEAR-FEEDBACK.md); Draft/HOLD |

Implemented research specimens remain Draft/HOLD unless their specific physical and owner-acceptance gates have passed; none in this table should be treated as a qualified USB audio device by implication. Keep failed, superseded and inconclusive candidates discoverable. Do not count a plan, issue, simulation or untested source as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md) for status semantics.
