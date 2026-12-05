# USBaudio-ESP32S3

Research and experimental engineering for ESP32-S3 as a native USB audio device, DSP/effects processor, synthesizer, and bridge to other ESP32 devices.

**Current status (2026-12-05; Campaign 022 baseline):** at 03:55 UTC, before this Campaign 022 PR was opened, main was [`97c9d036`](https://github.com/techrote/USBaudio-ESP32S3/commit/97c9d036da506c86df4f71d4beca2a2802865cba), the docs-only merge commit for [PR #77](https://github.com/techrote/USBaudio-ESP32S3/pull/77). That snapshot had 26 open issues and 18 open PRs; all 18 were Draft and none had a formal review. No implementation PR met its declared merge gates.

[UTL-01 in PR #75](https://github.com/techrote/USBaudio-ESP32S3/pull/75) remains Draft/HOLD. The preserved V5 physical candidate was built at firmware source revision `d5c2c763` with hosted artifact [15918546827](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47485480421/artifacts/15918546827); its six UTL checks and two RAG checks passed. The 226,976-byte application SHA-256 is `15fa9b8d09dbb18837af58873e3f9880553cca364a8eb59960114940810368af`. Commits after `d5c2c763` only add documentation and evidence; the firmware and build inputs are unchanged. The application hash currently installed on Sharpie has not been read.

[PR #56](https://github.com/techrote/USBaudio-ESP32S3/pull/56) is at `0488446f`; exact-head checks pass 18/18, including the hosted ThreadSanitizer publisher/consumer fixture. Its source-level panic-generation correction is software-tested; target USB/MIDI stop/reopen, lifecycle recovery and timing remain NOT-RUN. The current mainline issue and all live heads, dependencies, blockers and merge order are tracked in the [PR completion epic](docs/PR-COMPLETION-MERGEDOWN-002.md), [execution log](docs/PR-COMPLETION-EXECUTION-LOG.md), and [mergedown roadmap](docs/PR-MERGEDOWN-ROADMAP.md).

### UTL-01 V5 current qualification update

The preserved V5 image is the exact hosted target output from source revision `d5c2c7639aab42f5cd8e17209bbe412d7cf712cd`. That source revision's six UTL jobs and linked two-job RAG workflow passed. The hosted target image is preserved in [`evidence/UTL-01/target-v5-hosted`](evidence/UTL-01/target-v5-hosted/README.md) and in [Actions artifact 15918546827](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47485480421/artifacts/15918546827). Its 226,976-byte application SHA-256 is `15fa9b8d09dbb18837af58873e3f9880553cca364a8eb59960114940810368af`. PR #75 commits after that build only changed docs and evidence; they did not change firmware sources or build inputs.

The local V5 build has the same image length and matching normalized sdkconfig, dependencies lock and compiled descriptors, but differs from the hosted image at 74 bytes. Inspection traced those bytes to ESP-IDF application descriptor revision/time/ELF-hash fields and the resulting image integrity trailer; the remaining image bytes match. The source delta contains only evidence/documentation, not firmware or build configuration. This is metadata-stamped output rather than an application-code change, but the images are not byte-identical; the exact hosted image remains the qualification candidate. After the owner reset Sharpie, Windows again showed the UTL `303A:80FD` composite device with playback, capture and HID interfaces. PortAudio enumerated stereo playback/capture through Windows WASAPI at 48 kHz, and its no-stream format check accepted stereo PCM16/48 kHz for both endpoints in shared and exclusive mode. These are admission checks, not streaming results. The sanitized [initial PnP observation](evidence/UTL-01/physical/sharpie-pnp-reset-observation-20261205.json), [post-reset PnP recheck](evidence/UTL-01/physical/sharpie-pnp-postreset-recheck-20261205.json), [WASAPI endpoint enumeration](evidence/UTL-01/physical/sharpie-portaudio-wasapi-enumeration-20261205.json) and [format support probe](evidence/UTL-01/physical/sharpie-portaudio-format-support-20261205.json) receipts record those observations. The currently installed app hash was not read, so V5 installation and physical V5 qualification are NOT-CONFIRMED / NOT-RUN. PR #75 remains Draft/HOLD.

On the same owner-marked endpoint, exploratory capture-only tests of the unidentified running image produced mixed host-path results. Native event-driven WASAPI plus UTL's offline 28-bit sequence oracle passed one 10-second and one five-minute capture for sample continuity, with no internal sequence errors and no native position/packet/buffer/timeout/service-deadline errors. Packet-QPC interarrival nevertheless exceeded 10 ms in 397/1,000 and 11,983/30,002 observations; p95/p99 were unavailable sentinel values, so timing is not qualified. Three PortAudio blocking-capture trials failed the sequence oracle with thousands of missing/reordered frames, despite zero PortAudio input-overflow reports. The capture-path cause is not localized, and these trials do not qualify V5 because the installed app hash remains unknown. The [full host-path comparison bundle](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-821270ba1d4935ba91ae/utl01-current-image-host-path-20261205-v2.zip) is retained as a draft release asset. See the [host-path comparison receipt](evidence/UTL-01/physical/sharpie-host-path-comparison-20261205.json) and [detailed physical record](evidence/UTL-01/README.md#current-image-host-path-comparison--2026-12-05).

[PR #38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) remains merged at `4a255b390e7eda34517271bbedbd873eb94d2800`. Main contains six independent synthesizers and six effects through that cumulative source integration; their native and ESP32-S3 build evidence is retained while physical USB qualification remains NOT-RUN. Separate transport candidates [TRN-01 in PR #23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) and [physical DSP in PR #28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) remain Draft/HOLD. PR #23 has a reported 180-second exclusive duplex identity trial with 8,616,000 compared frames and zero mismatches; shared-mode exact identity still fails and lifecycle, reconnect, suspend, on-wire descriptor and DAW gates remain open. PR #28's corrected recorder completed a 30-minute host capture with no reported host position gaps, but source-sample continuity remains unqualified.

The [first mergedown ledger](docs/PR-COMPLETION-MERGEDOWN-001.md) and [Campaign 021](docs/PR-COMPLETION-MERGEDOWN-002.md#campaign-021--pnp-identity-implementation-and-portfolio-merge-down-refresh) are dated snapshots, not current status.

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

Prefer isolated, versioned experiments, pinned toolchains and upstream references, exact source/firmware identities and independent qualification. Do not automatically flash devices or adopt dependencies. Merge completed candidates only after exact-head checks, applicable qualification, clean integration and independent review; do not automatically merge experimental implementations. Keep reference code read-only unless explicitly authorized. No repository-wide license is asserted by this bootstrap; record provenance and rights before importing code.
