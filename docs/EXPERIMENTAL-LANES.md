# Experimental development lanes — population first

**Mandate:** Build a population of working implementations, not a platform that dictates their shape.

**Status:** owner-directed research programme, 28 November 2026. All candidate IDs below are proposals, not built firmware or qualification. The prior [research dossier](rag/USB-AUDIO-DSP-RESEARCH.md), [Diviner evidence](rag/ESP32-EMPIRICAL-BASELINE.md) and [RAG contract](rag/README.md) remain authoritative for evidence scope. This charter expands the development agenda, not the evidence.

## Philosophy and boundaries

Prefer many useful, somewhat interchangeable and deliberately semi-incompatible specimens on similar hardware. Explore tradeoffs through real implementations, matched comparisons and physical experiments. There is no required common runtime, universal USB profile, shared DSP library, device protocol, patch schema, board support package or canonical scheduling policy. Where external standards such as UAC, MIDI or VST3 apply, implement the relevant standard accurately; internal designs remain independent. Optional adapters and portable code are welcome where useful, never admission requirements.

Keep USB-only / PC-DAW-targeted devices completely independent of the wider ESP32 ecosystem where that suits their purpose. They need not initialize radio stacks or provide companion/cluster compatibility. Other candidates may use local controls, codecs, peer devices, multiple USB peripherals, or hybrid host/embedded architectures. Do not privilege one design simply because it is easier to integrate with another repository. Standardize evidence and comparison procedure ahead of code.

No universal dependency ordering: a minimal UAC example is a useful control, not a prerequisite for all other lanes. Each implementation chooses its own locally justified dependencies and profile. Prefer a complete narrow specimen over a broad unfinished one; extend through meaningful forks where a real alternative is being investigated. Keep both a conservative reference and ambitious independent variants where practical.

## Lane map and initial population

Each row is an independent long-lived research lane. IDs are candidate identifiers, not issue numbers, product commitments or mandatory order. Start with the first one or two practical candidates in each lane, subject to independent feasibility and tooling. Remaining candidates are options; invent further variants with a clear hypothesis, not merely cosmetic clones. There are **48 candidate briefs across 12 lanes**.

| Lane | Independent candidate briefs | Key comparative question |
| --- | --- | --- |
| USB-TRANSPORT | TRN-01 pinned Espressif UAC stereo duplex PCM16; TRN-02 custom TinyUSB UAC2 stereo duplex; TRN-03 UAC1-compatible stereo profile; TRN-04 minimal capture-only or playback-only device | Stack/control compatibility, host admission, latency, resilience and footprint |
| USB-TOPOLOGY | TOP-01 packed-24 stereo duplex; TOP-02 24-in-32 stereo duplex; TOP-03 multichannel dry/wet and channel-map router; TOP-04 mono or reduced-rate diagnostic profile | Packet/endpoint/FIFO limits, actual host channels, fidelity, bandwidth and stability |
| DAW-FX | FX-01 stereo EQ/dynamics; FX-02 delay/chorus/reverb; FX-03 granular/pitch effect; FX-04 spectral or convolution processor | Real useful effects, latency, numerical quality and compute ceilings without radio overhead |
| DAW-SYNTH | SYN-01 subtractive/wavetable; SYN-02 FM/phase modulation; SYN-03 modal/physical modelling; SYN-04 stochastic or generative instrument | Polyphony, sonic character, control latency and sample-clock behavior |
| DAW-COMPUTE | CMP-01 USB vendor bulk block processor; CMP-02 batch FFT/FIR accelerator; CMP-03 remote persistent-state DSP; CMP-04 queued offline/asynchronous renderer | Whether offload earns its transfer/queue overhead, including host CPU and real-time limits |
| DAW-PLUGIN | PLG-01 VST3 hardware FX bridge; PLG-02 VST3 hardware synth bridge; PLG-03 custom bulk/VST3 DSP offload; PLG-04 independent desktop emulator/fallback comparison | Real DAW insert/instrument workflows, delay compensation, automation and recovery; UAC is not ASIO |
| USB-UTILITIES | UTL-01 deterministic signal generator/capture; UTL-02 live spectrum/level analyzer; UTL-03 sample-rate converter/clock probe; UTL-04 digital routing/monitor/measurement appliance | Practical test tools, bit integrity, clock-domain adaptation and usable host UX |
| DSP-ALTERNATIVES | DSP-01 scalar floating reference; DSP-02 fixed-point variant; DSP-03 S3 vector/ESP-DSP or custom instruction path; DSP-04 dual-core/cache-aware full-load variant | Matched algorithm/precision/quality, realistic deadlines, memory and thermal costs |
| USB-CLUSTERS | CLU-01 two independent UAC devices with host mixing; CLU-02 multiple bulk compute nodes; CLU-03 distributed synthesis with host event scheduling; CLU-04 independent-clock aggregate capture/resampling | Actual USB topology/TT scheduling, clock drift, useful throughput, failure isolation and scaling |
| EMBEDDED-BRIDGE | BRG-01 timestamped CYD/FM-1 control gateway; BRG-02 wired PCM bridge (SPI/I2S/UART as proven); BRG-03 Wi-Fi/ESP-NOW stateful asynchronous peer; BRG-04 remote instrument PCM experiment | Local vs remote net benefit, jitter and failure fallback; no synchronous radio wait |
| LOCAL-ANALOG | ANA-01 external I2S DAC USB playback; ANA-02 codec duplex; ANA-03 standalone DSP with optional USB; ANA-04 multi-rate/independent-clock analog bridge | Real analog fidelity/latency/noise, electrical constraints, clocks and recovery |
| WILD-CARD | WLD-01 nonlinear feedback network; WLD-02 cellular/stochastic sound; WLD-03 audio-rate cross-modulation/experimental resonator; WLD-04 deliberately unusual transport/scheduling or sound-generation design | Novel audible utility or research result, with controlled comparison and explicit limitations |

### Lane-specific guardrails

- USB-TRANSPORT and USB-TOPOLOGY: derive packet sizes using subslot width, worst-case sample frames, endpoint and FIFO allocation; full-speed is not high-speed. Explicitly distinguish USB IN/OUT from host playback/capture. Check actual control requests, descriptors, feedback, zero-bandwidth alternates, host topology and lifecycle. USB1/2 class and MIDI variants need their own qualification. Do not infer cross-platform operation from the official stack.
- DAW-FX and DAW-SYNTH: at least one initial candidate in each is a pure USB peripheral, no radio or companion dependency. Ship playable presets, controllable parameters, deliberate signal routing, test captures, silence/clip safeguards, bypass/all-notes-off as relevant. Audio generation may use class-compliant UAC capture without USB OUT. Compare sonic and real-time properties; do not rank unlike algorithms by throughput alone.
- DAW-COMPUTE and DAW-PLUGIN: investigate UAC-based, vendor bulk and other legitimate host approaches independently. Bulk transfer is not isochronous audio and cannot guarantee a deadline. Host-side reference and measured transfer + scheduling + execution + return latency are mandatory for offload claims. No blocking USB/network calls in DAW real-time callback. Prove actual host routing; ASIO, multi-device support, latency compensation, plugin formats, drivers and permissions are separate questions. No assumption that custom USB is inherently faster than PC execution. Use actual usable host application/plug-in, explicit device selection, disconnect/mute and bounded queues.
- USB-UTILITIES and DSP-ALTERNATIVES: prefer runnable standalone tools and firmware specimens with measured outputs, not only a shared kernel library. For matched tests hold sample vectors, algorithm, precision/error tolerance, workload and timing method constant or disclose differences. Observe full streaming/USB load as well as isolated kernels. Probe clock drift, host periods, instrumentation overhead, cache and PSRAM contention.
- USB-CLUSTERS: start two devices before scaling; use native USB ports, verified hub/controller/transaction-translator topology, actual endpoint admission, power budget and separate sample clocks. Measure aggregate useful throughput and alignment; no sample synchrony from plugging into the same hub. Compare one device, two and later N at matched useful workload, record failures. Class audio and custom bulk may be entirely separate families.
- EMBEDDED-BRIDGE: optional only. Prior Diviner radio results do not support guaranteed real-time remote PCM. Prefer locally clocked audio, advance-scheduled compact events, resident peer state and asynchronous jobs; verify transport and clock budgets, peer loss/rejoin, pairing, fallback. Classic ESP32/CYD and C3 are different targets; native UAC only where target has capable USB OTG. Reference repos remain read-only.
- LOCAL-ANALOG: S3 has no classic internal DAC; require known external codec/DAC, verified voltage, pins, clock and recovery. No automatic hardware wiring or flashing. Digital and analog fidelity are separate qualification domains.
- WILD-CARD: scope at least one executable and genuinely audible/observable behavior; protect hearing and gear with bounded amplitude, feedback limits, explicit stop/mute; preserve interesting failures and unusual design decisions.

## Work organization

Independent issue-scoped branches and specimen directories are the default. A lane may have several active implementations when paths/ownership do not collide; a worker declares ID, intended comparison, board and toolchain in its issue/PR before overlapping work. A later variant may fork a prior one but preserve its identity and baseline. No global platform migration. Use common test vectors or evidence formats when useful without requiring common implementation libraries.

Suggested initial wave: TRN-01 and TRN-02 as independent controls; FX-01, SYN-01, CMP-01, UTL-01 and DSP-01/02 as usable host/firmware specimens. TOP-01, PLG-01 and CLU-01 may start in parallel on their own appropriate transport baselines. BRG-01, ANA-01 and WLD-01 are independent optional tracks, with physical prerequisites explicitly gated. This is a suggested portfolio, not a global sequence or commitment to workers.

A qualification/curation lane spans the portfolio: reproduce builds, preserve artifacts, execute host oracles, independently compare useful candidates, and prepare owner-run physical evaluator packages. It may repair bounded defects or add adapters through specimen-specific PRs; it must not force all alternatives into a common runtime. Retain negative results, meaningful differences and old firmware versions. Aggregate evidence only when comparable; no winner by generic score.

After sufficient physical evidence, propose optional reuse or convergence only as a separate owner-reviewed experiment, including cost of adopting versus retaining independent variants and a migration/rollback plan. No automatic merges of experimental implementations.

## Delivery

Read [specimen contract](SPECIMEN-CONTRACT.md). Track candidate records in [specimen catalogue](SPECIMEN-CATALOG.md). Research claims belong in the RAG corpus under its existing maintenance rules. Lane issues coordinate implementation, not speculative reports. New research work should produce working code, reproducible binaries/test results and explicit negative results.
