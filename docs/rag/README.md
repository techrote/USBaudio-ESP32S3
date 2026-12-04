---
id: RAG-CORPUS-CONTRACT
version: 0.2.0
as_of: 2026-12-04
status: convergence-draft-hold
---

# RAG corpus maintenance and retrieval contract

## Corpus map

| Document | Retrieval topics | Evidence boundary |
|---|---|---|
| [ESP32 empirical baseline](ESP32-EMPIRICAL-BASELINE.md) | Scalar DSP, numeric precision, PSRAM, CYD rendering, audio scheduling, radio latency/goodput, PCM, SDR, temperature | Published physical/host/build evidence from Diviner; not independently replayed by this synthesis |
| [USB audio/DSP research](USB-AUDIO-DSP-RESEARCH.md) | Native USB-OTG, UAC2, Windows/DAW, descriptor topology, clocking, FX, synthesis, distributed bridges, computational and physical test matrices | Research and derived calculations are separate from physical evidence: [PR #23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) reports UAC2 enumeration and 180 s exclusive duplex identity; [PR #28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) reports a 30 min host capture while source-sample continuity remains unqualified |
| [USB audio transport convergence](USB-AUDIO-TRANSPORT-CONVERGENCE-001.md) | ESP32-S3 UAC2 stereo duplex, compiled descriptors, app reproducibility, buffer/lifecycle, Windows evaluator, runtime PHY, physical DSP, R1/R2/R3 renderers, Report 3/4 static footprint and capture continuity | Recorded Board A UAC2/HID enumeration and 180 s exclusive duplex at a requested 10 ms WASAPI buffer; DSP, synthesis and controls demonstrated; shared exactness fails; runtime callback cost, physical R1/R2/R3, reconnect/suspend, DAW and on-wire descriptor capture remain open |
| [USB-DSP-PHYSICAL-001](USB-DSP-PHYSICAL-001.md) | ESP32-S3 target DSP timing, capture-only R3 synthesis, instrument captures and integrated transport limits | Historical physical results are scoped to the exact standalone R3 image; the converged TRN-01 diagnostic oracle and integrated instrument profiles remain separately NOT-RUN |
| [USB effects population](FX-POPULATION-001.md) | Six independent DSP engines, matched comparisons, numerical and build evidence | Native/offline and compiled; physical USB NOT-RUN |
| [S3 acceleration](S3-ACCELERATION-001.md) | Explicit ESP-DSP paths and numerical kernels | Build and host evidence; physical NOT-RUN |
| [Embedded USB clustering](CONVERGENCE-USB-CLUSTER.md) | Autonomous host topology and channel screens | Documented/derived; physical NOT-RUN |
| [Convergence protocol](CONVERGENCE-QUALIFICATION.md) | Independent verification, archived evidence, physical matrix | Draft/HOLD; see exact CI receipts |
| [First synthesis population](SYNTH-POPULATION-001.md) | Six independent instruments, original presets, deterministic auditions, numerical alternatives, capture-only UAC2 and optional MIDI | Native execution and exact target builds; physical USB, target deadlines and subjective listening NOT-RUN |
| [WLD-01 nonlinear feedback instrument](WLD-01-NONLINEAR-FEEDBACK.md) | Host PCM renderer, integer feedback DSP, deterministic A/B and tail evidence | HOST-REPRODUCED; firmware and physical NOT-RUN |

## RAG-COMPUTE-001 amendment (Draft/HOLD)

## Current physical USB evidence boundary (2026-12-04)

The physical observations below are attached to the open candidate branches and do
not qualify the merged synth/FX population or any other firmware image.

- [TRN-01, PR #23](https://github.com/techrote/USBaudio-ESP32S3/pull/23): reported
  native Windows UAC2/HID enumeration and a 180 s exclusive duplex identity trial
  (8,616,000 compared frames, zero mismatches). Strict shared-mode identity fails;
  lower-buffer, playback-only, reconnect, suspend/resume, on-wire descriptor and
  DAW gates remain open.
- [USB-DSP-PHYSICAL-001, PR #28](https://github.com/techrote/USBaudio-ESP32S3/pull/28):
  a corrected exclusive recorder completed a 30 min capture with zero reported host
  position gaps and service deadline misses. The firmware image was not reread for
  that run and no source-index oracle was active, so continuous source-sample delivery
  remains unqualified.

These records are complementary, not independent proof of the same firmware or
transport profile. Keep each tested source, target image, host path, workload and
oracle tied to its own receipt.

The following additive, independent documents do not supersede historical observations or prescribe a firmware architecture.

| Note | Retrieval scope |
|---|---|
| [Empirical archive audit](COMPUTE-EMPIRICAL-AUDIT.md) | Original three archives, PCM/colour reconstruction and historical recovery limitations; CONV-005/006 for recovered raw evidence |
| [Processor and memory](COMPUTE-PROCESSOR-MEMORY.md) | SoC capability source, RTOS, PSRAM and actual ESP-DSP dispatch |
| [Native USB](COMPUTE-NATIVE-USB.md) | USB controller and pinned stack allocator, class/Windows constraints |
| [Transport](COMPUTE-TRANSPORT.md) | Wired and wireless link limits, offload vs expansion |
| [Predictive models](COMPUTE-PREDICTIVE-MODELS.md) | 843 parameter rows, explicitly hypothetical/anchored scenarios |
| [Physical experiment priorities](COMPUTE-PHYSICAL-PRIORITIES.md) | P0/P1/P2 gates, all NOT-RUN |
| [Claim index](../../research/rag-compute-001/claims.json) and [retrieval questions](../../research/rag-compute-001/retrieval-questions.json) | Stable IDs, evidence boundary, answer rubric |

Run the independent host tools from repository root; see [research reproduction guide](../../research/rag-compute-001/README.md). RCE-004 refines the original kernel savings range for **all** sizes to 3–912 us, not 17–912. This does not alter the raw observations or the offload conclusion.

The initial empirical document is also submitted to [CYD SYNTH VIBEWARE Draft PR #12](https://github.com/techrote/cyd-SYNTH-VIBEWARE/pull/12). Both initial copies are a snapshot of the same pinned Diviner publication; do not treat them as independent corroboration. Synchronize substantive amendments explicitly with source provenance rather than silently diverging.

The convergence tools generate a full corpus index, retrieval hit/miss receipt, raw-trace replay and independent arithmetic checks. See [reproduction](../../research/rag-convergence-001/README.md). The original compute claim index is retained rather than silently replaced.

## Claim contract

Each retrieval chunk should be independently interpretable. Preserve its stable heading/claim ID and status, board/chip and firmware identity, workload, units, scope/denominator, source link, limitations, and whether a conclusion is measurement or interpretation. Use versioned immutable source URLs wherever available. Do not invent confidence scores.

- PHYSICAL-REPORTED: prior published hardware result; cite exact cohort and raw/derived receipts.
- PHYSICAL-REPRODUCED: independently executed target measurement with receipts; report its own context and variance rather than overwriting old observations.
- HOST-REPORTED or HOST-REPRODUCED: native/host computation or simulation, never target performance.
- BUILD-REPORTED or BUILD-REPRODUCED: compilation, CI and package results, not executed target firmware.
- DOCUMENTED: upstream datasheet, SDK, standard or driver documentation; pin release/commit or state access date and unresolved version.
- DERIVED: equations and inputs, explicitly distinct from physical result.
- PROPOSED: candidate design, policy or experiment.
- NOT-RUN, FAILED, INCONCLUSIVE: explicit status with blocker, scope and relevant denominator; no replacement with zero or imagined results.

For ingestion, split at claim-level H2 headings, retain all table headers and their surrounding context, and include front matter and source commit with each chunk. For longer sections subdivide only with the original claim ID and necessary scope/caveats repeated. Prefer exact unit-bearing retrieval terms and IDs over generic prose. Distinguish direction from the host perspective (USB IN = device to host), PCM sample format/subslot and audio sample frames vs USB frames. Evidence classes are not interchangeable. Favor primary sources over summaries. If multiple observations conflict, preserve them and describe the controlled differences or mark unresolved.

## New research records

Use a new research note or versioned amendment for each distinct computational or physical campaign. Keep large raw captures and binaries in checked artifacts with a compact index, manifest and reproducible commands; do not bulk ingest uninterpreted logs into RAG. Include failed attempts alongside passes.

Minimum record fields (Markdown or machine-readable companion):
- claim ID, version, date, status and predecessor/supersedes links;
- source repository and exact commit, toolchain/dependency locks, build profile, firmware hash and artifact receipt;
- board revision/port/clock/flash/PSRAM, host OS/driver/API and relevant physical/radio/environment setup;
- exact method, algorithm/precision/input/seed and dimensions, warmup/duration/repetitions, instrumentation and A/B overhead;
- metric names, units, sample count/denominator, distribution/summary and raw/derived artifact links;
- output correctness or quality witness, invalid/missing/failure counts and scope, known confounders;
- interpretation, decision implications, limitations and next experiment; independent reviewer and promotion state if applicable.

Do not silently change historical claim values, suppress failures or collapse distinct cohorts. Corrections should state what was wrong and cite the replacement evidence. Repository source is read-only for ordinary downstream workers unless explicitly authorized. Physical work requires separately approved flash, device identity and recovery. No credentials, private backups or identifying device secrets in public corpus. No automatic merge of experimental implementations.

## Example retrieval checks

- Can S3 replace a CYD audio callback over ESP-NOW? Retrieve EMP-DSP-001, EMP-RADIO-001, EMP-OFFLOAD-001; current answer is no demonstrated deadline-critical offload win, not a proof of impossibility.
- Is 98.9 °C invalid because the driver requested 10–80 °C? EMP-THERMAL-001: no, initial range can auto-switch; accuracy and thermal causation unverified.
- Does UAC2 imply USB high speed or ASIO support? USB-HW-001, USB-HOST-001: no.
- Can a 4×4 48 kHz 32-bit-slot interface fit S3 full-speed USB? USB-BUDGET-001: nominal PCM alone exceeds 12 Mbit/s, reject that single-bus configuration.
- Has ESP32-S3 been demonstrated as a PC USB FX processor? USB-FX-001 and USB-PHYSICAL-001: not in this corpus yet. Distinguish prior serial PCM and raw RF evidence.
- Can the initial 4.416 Mbaud SDR result support four continuous audio channels? EMP-SDR-001: finite source-matched recovery with conditional BER; continuous playout not demonstrated.

Future prompts should target missing evidence with reproducible experiments and real implementations, then update this corpus with results rather than merely expand the prose.
