# Specimen delivery and comparative qualification contract

This is an evidence and delivery contract, not an implementation ABI or required framework.

## Independence and identity

Recommended layout: `specimens/<lane>/<id>/` containing the specimen's own source, build instructions, configuration, dependency pins, tests and record. Separate host projects may live beside firmware in that specimen. Alternative layout is fine if it builds independently and is documented. Do not make an unrelated specimen depend on your code. Optional shared test tooling may live in a separate path; it must not impose internal runtime choices.

Record ID, title, purpose, research hypothesis, alternatives (including existing prior art), scope/exclusions, hardware/board revision and USB connector, firmware source SHA and dependency/toolchain pins, expected descriptors/endpoints and audio profile when applicable, known constraints, external code provenance, licenses, build and run steps, host API, limitations and safe recovery. List which peers or radios are absent or optional; DAW-only devices explicitly state none where appropriate. Choose own sample/patch/control/internal representations. Declare external interoperability, adapter, or no compatibility claim.

## Minimum implementation witness

- Real firmware or host program as appropriate, independently buildable with pinned environment; actual input-to-output behavior, not placeholder callbacks or simulation substituted for target runtime.
- For USB audio, validate descriptor structure, alternate settings/endpoint max packets (including cadence/tolerance), allocation and clock controls. Distinguish nominal payload math from bus/CPU qualification. Record known platform limitations rather than promise universal support.
- Portable/offline reference or other meaningful functional oracle with deterministic input/output and representative stress/fault tests, including expected failure cases. Run available tests and compile target builds; retain exact receipts. Package binaries with SHA-256 and exact source/toolchain identity; distinguish host-only code from firmware.
- For DSP/synthesis, usable example presets/signals, control behavior, fidelity/accuracy witness and deadline/latency plan. For bridge/compute, local fallback, timeout and independent measurement of submission-to-result/continuity/throughput. For host plug-in, actual buildable host artifact and real routing/latency test plan, not just a mock UI. For physical analog, approved equipment/wiring plan and safe level.
- Include manual Windows 11 owner evaluator steps where applicable: device/port selection, install-free class enumeration when possible, test signals, capture/report export, reconnect and restore/recovery. No auto-flash, driver changes, eFuse changes or unknown wiring. An owner may run physical tests only with explicit approval and identified hardware.

## Qualification states

Record separate states and denominators, not a single optimistic PASS:
- PROPOSED: brief only, no executable.
- IMPLEMENTED: actual source with documented behavior; may have unrun tests.
- BUILD-QUALIFIED: exact target/host artifacts built and identified.
- HOST-QUALIFIED: actual host/oracle tests run with output evidence; not target proof.
- PHYSICAL-REPORTED / PHYSICAL-REPRODUCED: only the precise board, binary, host, workload and observations tested, as defined by the [RAG contract](rag/README.md).
- FAILED / INCONCLUSIVE / NOT-RUN: for each unclosed gate, with reason and scope; retained even if another gate passed.

A candidate can hold several statuses at once (e.g. build PASS, host PASS, physical NOT-RUN). Draft/HOLD until owner review and applicable physical qualification. Do not delete or overwrite prior measurements, fabricate target results or silently substitute a baseline. A physical qualification is not a blanket release authorization.

## Comparative evidence

Select relevant measurements for each specimen; report units, test vectors/seed, matched vs unmatched conditions, repetitions, count and exclusions, exact identities and environment. Measure host API/driver buffer, sample format and rate, nominal and maximum packet size, endpoint allocation, CPU and heap/largest block/stack, DSP precision/error, latency distribution (p50/p95/p99/max), throughput, discontinuities, drift, startup/stop/reconnect and long-run behavior as applicable. Preserve raw captures/receipts and concise machine-readable derived summaries. For audio quality measure method-specific SNR/THD+N/frequency response/aliasing or bit equality as applicable, not generic sonic quality scores. For interactive instruments include timing, polyphony, note stealing and playable examples.

For a claimed advantage, compare against an identified control or other candidate at equivalent useful workload, quality, sample format and measurement boundary; expose any differences. Test USB-only vs radio-active only where relevant; do not add radio to a pure peripheral merely to benchmark it. Measure observer overhead. For multi-device or peer systems measure end-to-end costs, clock drift, queues, power and aggregate useful throughput. Host simulation does not prove target timing. Avoid unsupported rankings and extrapolation. Record failure, overload behavior, limitations and recommendation without forcing a winner.

## PR and curation

Each implementation PR should declare candidate ID and issue, hypothesis, chosen architecture and why, independently buildable paths, dependencies, delivered behavior, exact tests/results, links to artifacts, unresolved blockers, owner physical steps and known incompatibilities. Add/update catalogue entry and relevant RAG claims with immutable links and class; avoid cross-specimen edits unless separately justified. Catalogue tracks what exists; research notes track claims. No automatic merges, no mandatory common runtime. Curate useful alternatives and enable optional adapters/reuse only by explicit decision and evidence.
