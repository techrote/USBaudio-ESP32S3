# Specimen catalogue

Status at programme creation (2026-11-28): **0 implemented specimens, 0 built firmware, 0 physically qualified USB audio specimens.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSP-03 / RAG-S3-ACCEL-001 | Isolated kernels and S3 backends | [PR #20](https://github.com/techrote/USBaudio-ESP32S3/pull/20) | ESP32-S3 benchmark; no USB audio | Initial dot build PASS; expanded CI pending | 46/46 ×4 at d989aeb; analytic oracle executed | NOT-RUN | [Specimen](../specimens/dsp/DSP-03-rag-s3-accel-001/README.md), [RAG](rag/S3-ACCELERATION-001.md) |
| SYN-01A / Copperline | SYN-01 polyphonic subtractive | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; 48 kHz stereo PCM16 UAC2; separate MIDI profile | Initial UAC + MIDI PASS; final revision receipts in qualification | Executed independent Fourier/filter/envelope references and lifecycle/retrigger suites | NOT-RUN | [Specimen](../specimens/synth/SYN-01A-subtractive/), [qualification](synth/QUALIFICATION.md) |
| SYN-01B / Prismatic | SYN-01 wavetable alternative | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | Initial UAC + MIDI PASS; final revision receipts in qualification | Executed analytic table/interpolation/pitch/morph and lifecycle/retrigger suites | NOT-RUN | [Specimen](../specimens/synth/SYN-01B-wavetable/), [qualification](synth/QUALIFICATION.md) |
| SYN-02A / Phase Garden | SYN-02 four-operator phase modulation | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | Initial UAC + MIDI PASS; final revision receipts in qualification | 55 grouped checks; actual sine alternatives and Bessel-sideband oracle | NOT-RUN | [Specimen](../specimens/synth/SYN-02A-phase-garden/), [qualification](synth/QUALIFICATION.md) |
| SYN-03A / Modal Glass | SYN-03 damped modal objects | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | Initial UAC + MIDI PASS; final revision receipts in qualification | 64 grouped + 3 internal-state checks; matched AoS/SoA comparison | NOT-RUN | [Specimen](../specimens/synth/SYN-03A-modal-glass/), [qualification](synth/QUALIFICATION.md) |
| SYN-03B / String Field | SYN-03 passive physical strings | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | Initial UAC + MIDI PASS; final revision receipts in qualification | 57 grouped checks; fractional/integer tuning control, decay and retrigger bounds | NOT-RUN | [Specimen](../specimens/synth/SYN-03B-string-field/), [qualification](synth/QUALIFICATION.md) |
| SYN-04A / Seed Choir | SYN-04 stochastic/generative population | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | Initial UAC + MIDI PASS; final revision receipts in qualification | 62 grouped checks; seed/event-cap oracle, long-run/retrigger bounds | NOT-RUN | [Specimen](../specimens/synth/SYN-04A-seed-choir/), [qualification](synth/QUALIFICATION.md) |

The original programme-creation count above is historical. This campaign adds
six independently implemented instrument candidates, each with separate UAC-only
and MIDI builds. These are six instruments, not twelve distinct synthesis
specimens. Exact final source/CI/artifact identities are maintained in the
[synthesis qualification](synth/QUALIFICATION.md). **Zero synthesis specimens are
physically USB-qualified.** The pre-existing DSP research row is retained without
rewriting its historical evidence. Keep failed, superseded and inconclusive
candidates discoverable. Do not count a plan, issue, simulation or untested
source as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md)
for status semantics.
