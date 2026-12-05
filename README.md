# USBaudio-ESP32S3

Research and experimental engineering for ESP32-S3 as a native USB audio device, DSP/effects processor, synthesizer, and bridge to other ESP32 devices.

**Current status (2026-12-05):** main is `c1460f645814a6bdd661bf61ae7bbdcd62abe27a`; [PR #72](https://github.com/techrote/USBaudio-ESP32S3/pull/72) (offline HAC checkpoint) and [PR #76](https://github.com/techrote/USBaudio-ESP32S3/pull/76) (docs refresh) are merged. UTL-01 in [PR #75](https://github.com/techrote/USBaudio-ESP32S3/pull/75) binds the selected WASAPI capture/playback endpoints and exact HID interface through Windows PnP ContainerIds (implementation commit [`76c8bbc9`](https://github.com/techrote/USBaudio-ESP32S3/commit/76c8bbc9d5210032a807a1a58c2953fc5dcfe5d3)). Its local offline suite passes 68/68; exact-head hosted checks passed 9/9. Target artifact [15911655164](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407476/artifacts/15911655164) is 1,991,252 bytes with GitHub SHA-256 `e0d69698a9b53e5505c72b9d55622bce257b673402193967f9f25aeb67ec7576`; all six manifest entries were independently rehashed. The 226,560-byte application SHA-256 is `d9bbb76ff66515662938c929ff707c659fb343dbe4ccbc15adf908249d0d04b9`. Physical Windows PnP binding, UAC streaming and recovery remain NOT-RUN, so #75 stays Draft/HOLD. See the [PR completion epic](docs/PR-COMPLETION-MERGEDOWN-002.md), [execution log](docs/PR-COMPLETION-EXECUTION-LOG.md) and [UTL-01 evidence index in PR #75](https://github.com/techrote/USBaudio-ESP32S3/blob/76c8bbc9d5210032a807a1a58c2953fc5dcfe5d3/evidence/UTL-01/README.md) for provenance and merge gates.

[PR #38](https://github.com/techrote/USBaudio-ESP32S3/pull/38)
is merged at `4a255b390e7eda34517271bbedbd873eb94d2800`. Main contains six
independent synthesizers and six effects through the cumulative source integration;
their native and ESP32-S3 build evidence is retained, while physical USB
qualification remains NOT-RUN. The separate transport candidates [TRN-01 in PR
#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) and [physical DSP in PR
#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) remain Draft/HOLD. PR #23
has a reported 180-second exclusive duplex identity trial with 8,616,000 compared
frames and zero mismatches; strict shared-mode identity still fails and lifecycle,
reconnect, suspend, on-wire descriptor and DAW gates remain open. PR #28's corrected
recorder completed a 30-minute host capture with no reported host position gaps,
but source-sample continuity remains unqualified. See the [PR completion epic](docs/PR-COMPLETION-MERGEDOWN-002.md),
[execution log](docs/PR-COMPLETION-EXECUTION-LOG.md) and
[specimen catalogue](docs/SPECIMEN-CATALOG.md) for candidate-specific gates.
The post-merge synth adapter review also reproduced a stale CC120/CC123 panic
barrier crossing stop/reopen. Corrective [PR #56](https://github.com/techrote/USBaudio-ESP32S3/pull/56)
contains a generation-scoped fix and native regression cases; its target builds and
physical MIDI lifecycle qualification remain open.
The [first mergedown ledger](docs/PR-COMPLETION-MERGEDOWN-001.md) remains a dated historical snapshot.

## First instrument collection

[USB-SYNTH-POPULATION-001](docs/synth/README.md) provides Copperline subtractive,
Prismatic wavetable, Phase Garden PM, Modal Glass resonators, String Field
physical strings and Seed Choir generative synthesis. Each specimen has its own
engine, presets, deterministic performance, tests and ESP32-S3 firmware project.
The collection includes 31 native/offline WAV auditions, pinned UAC2-only and
experimental standard-MIDI build profiles, and independent numerical review.

- [Audition, build and performance guide](docs/synth/README.md)
- [Qualification and limitations](docs/synth/QUALIFICATION.md)
- [Merged population source integration PR #38](https://github.com/techrote/USBaudio-ESP32S3/pull/38), which absorbs the synth and FX donor histories from [#26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) and [#27](https://github.com/techrote/USBaudio-ESP32S3/pull/27); physical USB qualification remains open.
- [Six independent effects](docs/rag/FX-POPULATION-001.md)

No connected board was accessed for the synthesis campaign. Build results and
offline audio do not establish Windows admission or sustainable target polyphony.

## Development mandate

**Build a population of working implementations, not a platform that dictates their shape.**

This is a population-first experimental portfolio, not a shared embedded audio framework. Develop independent, useful, partly interoperable or deliberately incompatible USB audio, DAW DSP, synthesis, host-compute, hybrid and analog specimens. Duplicate competing approaches where informative; standardize evidence before architecture. PC/DAW-only specimens have no obligation to support other ESP32 devices or networking.

- [Experimental development lanes](docs/EXPERIMENTAL-LANES.md): 12 independent lanes, 48 candidate briefs; implementation agenda, not completed work.
- [Specimen delivery and comparison contract](docs/SPECIMEN-CONTRACT.md): independent builds, useful behavior, qualification and evidence.
- [Specimen catalogue](docs/SPECIMEN-CATALOG.md): actual implementation and qualification tracking.
- [PR completion epic](docs/PR-COMPLETION-MERGEDOWN-002.md): current issue-to-PR coverage, dependencies, completion order and merge runbook.
- [PR completion execution log](docs/PR-COMPLETION-EXECUTION-LOG.md): append-only campaign records and post-merge verification.
- [First PR mergedown ledger](docs/PR-COMPLETION-MERGEDOWN-001.md): historical 2026-12-04 baseline, preserved unchanged.
- [Agent instructions](AGENTS.md): parallel work, non-prescriptive architecture and Draft/HOLD delivery.

## Scope

- Class-compliant USB Audio Class (UAC) playback and capture: digital host-to-device and device-to-host streams, including virtual audio channels without an analog codec.
- Standalone DSP/FX, USB audio loopback, wet/dry routing, sample clocks, buffering, latency, numerical accuracy and usable host/DAW integration.
- USB-connected synthesizers/instruments, optional MIDI/control, and independently qualified local I2S audio.
- Heterogeneous ESP32/CYD bridges and asynchronous compute expansion; wireless audio is experimental, not a required transport.
- Reproducible host computation, portable DSP kernels, ESP32-S3-specific optimisation and owner-authorized physical hardware investigation.

## Retrieval corpus

- [Empirical ESP32/CYD/S3 baseline](docs/rag/ESP32-EMPIRICAL-BASELINE.md): scoped measurements from Diviner, with source pins and explicit limitations.
- [USB audio and DSP research seed](docs/rag/USB-AUDIO-DSP-RESEARCH.md): primary documentation, candidate architectures, calculated budgets, open questions and validation matrix.
- [RAG maintenance contract](docs/rag/README.md): evidence classes, claim IDs, contribution rules and retrieval guidance.
- [First synthesis population](docs/rag/SYNTH-POPULATION-001.md): independent instruments, numerical comparisons, qualified source/build boundaries and remaining physical gates.

The empirical baseline is a versioned synthesis of the owner-led Diviner characterisation, not a new hardware result or a dependency on Diviner code.

## Related projects

- [cyd-diviner PR #7](https://github.com/techrote/cyd-diviner/pull/7): physical evidence and measurement tools.
- [CYD SYNTH VIBEWARE #8](https://github.com/techrote/cyd-SYNTH-VIBEWARE/issues/8): empirical performance handover.
- [CYD SYNTH VIBEWARE #9](https://github.com/techrote/cyd-SYNTH-VIBEWARE/issues/9): heterogeneous compute and distributed instruments.
- [WiDAC-ESP32S3-SDR](https://github.com/techrote/WiDAC-ESP32S3-SDR): separate experimental RF research.
- [FM-1-VIBEWARE](https://github.com/techrote/FM-1-VIBEWARE): instrument applications.

Prefer isolated, versioned experiments, pinned toolchains and upstream references, exact source/firmware identities and independent qualification. No automatic flash, dependency adoption, or merge of experimental implementations. Keep reference code read-only unless explicitly authorized. No repository-wide license is asserted by this bootstrap; record provenance and rights before importing code.
