# Specimen catalogue

Status at programme creation (2026-11-28): **0 implemented specimens, 0 built firmware, 0 physically qualified USB audio specimens.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSP-03 / RAG-S3-ACCEL-001 | Isolated kernels and S3 backends | [PR #20](https://github.com/techrote/USBaudio-ESP32S3/pull/20) | ESP32-S3 benchmark; no USB audio | Initial dot build PASS; expanded CI pending | 46/46 ×4 at d989aeb; analytic oracle executed | NOT-RUN | [Specimen](../specimens/dsp/DSP-03-rag-s3-accel-001/README.md), [RAG](rag/S3-ACCELERATION-001.md) |
| SYN-01A / Copperline | SYN-01 polyphonic subtractive | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; 48 kHz stereo PCM16 UAC2; separate MIDI profile | UAC + MIDI PASS at `7da4c083`; exact receipts linked | Executed independent Fourier/filter/envelope references and lifecycle/retrigger suites | NOT-RUN | [Specimen](../specimens/synth/SYN-01A-subtractive/), [qualification](synth/QUALIFICATION.md) |
| SYN-01B / Prismatic | SYN-01 wavetable alternative | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | UAC + MIDI PASS at `7da4c083`; exact receipts linked | Executed analytic table/interpolation/pitch/morph and lifecycle/retrigger suites | NOT-RUN | [Specimen](../specimens/synth/SYN-01B-wavetable/), [qualification](synth/QUALIFICATION.md) |
| SYN-02A / Phase Garden | SYN-02 four-operator phase modulation | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | UAC + MIDI PASS at `7da4c083`; exact receipts linked | 55 grouped checks; actual sine alternatives and Bessel-sideband oracle | NOT-RUN | [Specimen](../specimens/synth/SYN-02A-phase-garden/), [qualification](synth/QUALIFICATION.md) |
| SYN-03A / Modal Glass | SYN-03 damped modal objects | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | UAC + MIDI PASS at `7da4c083`; exact receipts linked | 64 grouped + 3 internal-state checks; matched AoS/SoA comparison | NOT-RUN | [Specimen](../specimens/synth/SYN-03A-modal-glass/), [qualification](synth/QUALIFICATION.md) |
| SYN-03B / String Field | SYN-03 passive physical strings | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | UAC + MIDI PASS at `7da4c083`; exact receipts linked | 57 grouped checks; fractional/integer tuning control, decay and retrigger bounds | NOT-RUN | [Specimen](../specimens/synth/SYN-03B-string-field/), [qualification](synth/QUALIFICATION.md) |
| SYN-04A / Seed Choir | SYN-04 stochastic/generative population | [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | S3; same independently built profiles | UAC + MIDI PASS at `7da4c083`; exact receipts linked | 62 grouped checks; seed/event-cap oracle, long-run/retrigger bounds | NOT-RUN | [Specimen](../specimens/synth/SYN-04A-seed-choir/), [qualification](synth/QUALIFICATION.md) |
| TTS-01 / MICROVOX | Procedural embedded speech | [PR #30](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | ESP32-S3; UAC2 capture 48 kHz stereo PCM16 + CDC; no PSRAM | PASS at candidate head `fa5b480`; 13/13 exact-head hosted jobs including pinned target build | GCC/Clang/ASan+UBSan/TSan, deterministic corpus and descriptor negative tests PASS; compiled receipt confirms `303A:80C1` | NOT-RUN | [Specimen](../specimens/tts/TTS-01-microvox/README.md); repository-local provisional identity; exact-head receipts in [target/native run 47288120103](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288120103) |
| TTS-02 / LPC-SPEAK | Predictive embedded speech | [PR #30](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | ESP32-S3; UAC2 capture 48 kHz stereo PCM16 + CDC; no PSRAM | PASS at candidate head `fa5b480`; 13/13 exact-head hosted jobs including pinned target build | GCC/Clang/ASan+UBSan/TSan, deterministic corpus and descriptor negative tests PASS; compiled receipt confirms `303A:80C2` | NOT-RUN | [Specimen](../specimens/tts/TTS-02-lpc-speak/README.md); repository-local provisional identity; exact-head receipts in [target/native run 47288120103](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288120103) |
| TTS-03 / NEUROVOX | Learned acoustic-parameter predictor | [PR #35](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | ESP32-S3; UAC2 capture 48 kHz stereo PCM16 + CDC; no PSRAM | PASS at exact source head `d9d7e93`; 6/6 TTS jobs, including pinned target build | GCC/Clang/ASan+UBSan/Windows native checks and receipt positive/negative tests PASS; compiled target receipt verifies `303A:80C3` | NOT-RUN | [Specimen](../specimens/tts/TTS-03-neurovox/README.md); candidate VID/PID `303A:80C3` is repository-local provisional; [run 47287340533](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47287340533); [physical handover](tts/TTS-03-NEUROVOX-PHYSICAL-HANDOVER.md) |
| TTS-04 / POLYGLOT | Programmable phonology and vocal instrument | [PR #36](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | ESP32-S3; UAC2 capture 48 kHz stereo PCM16 + CDC; no PSRAM | Exact-head pinned target build and compiled descriptor receipt run in the PR36 workflow | Native GCC/Clang/sanitizer, uploader and adapter qualification; shared target-receipt negative tests run in the PR36 workflow | NOT-RUN | [Specimen](../specimens/tts/TTS-04-polyglot/README.md); default `303A:80C4` is repository-local provisional; use the exact-head compiled-image receipt |
| WLD-01 / WLD-HOST-001 | WILD-CARD / nonlinear feedback audio instrument | [Issue #12](https://github.com/techrote/USBaudio-ESP32S3/issues/12) | Host-only Python batch renderer; no USB profile | Python 3.13 host execution; no firmware build | Deterministic WAV, matched linear A/B, tail probe and unittest witness PASS | NOT-RUN | [Specimen](../specimens/wildcard/WLD-01-nonlinear-feedback/README.md), [RAG](rag/WLD-01-NONLINEAR-FEEDBACK.md); Draft/HOLD |
| UTL-01 / USB-UTILITIES-001 | [Issue #7](https://github.com/techrote/USBaudio-ESP32S3/issues/7), indexed USB audio signal and continuity utility | ESP32-S3 UAC2 48 kHz stereo PCM16 with optional HID callback diagnostics; lab VID/PID `303A:80FD` | Current PR head [`6e4e6d71`](https://github.com/techrote/USBaudio-ESP32S3/commit/6e4e6d718666c7a2430633c2c1823550bb9e521b); target [artifact 15913446787](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47474805425/artifacts/15913446787), 226,560-byte app SHA-256 `efcd2297b6f5c366ab0e11607cb6a40fb2913f33c1d0133bb98c52d32fbe7338`; bundle 1,991,250 bytes, archive SHA-256 `8a6c02ff6c7949d99407d4d25af9eeed6c5f922c506c10713c6d6ac56f1954d7`, six inner manifest entries independently rehashed | Windows local offline suite 68/68 and ABI/export smoke PASS; exact-head hosted checks PASS 9/9 across UTL/WLD/RAG | NOT-RUN | [Specimen source](https://github.com/techrote/USBaudio-ESP32S3/tree/6e4e6d718666c7a2430633c2c1823550bb9e521b/specimens/utilities/UTL-01-sequence-signal), [RAG record](https://github.com/techrote/USBaudio-ESP32S3/blob/6e4e6d718666c7a2430633c2c1823550bb9e521b/docs/rag/UTL-01-SEQUENCE-SIGNAL.md), [evidence](https://github.com/techrote/USBaudio-ESP32S3/blob/6e4e6d718666c7a2430633c2c1823550bb9e521b/evidence/UTL-01/README.md); Draft/HOLD; PnP ContainerId joining is host-tested but has not been observed on live endpoints; callback receipt is not on-wire proof |

The original programme-creation count above is historical. This campaign adds
six independently implemented instrument candidates, each with separate UAC-only
and MIDI builds. These are six instruments, not twelve distinct synthesis
specimens. Exact final source/CI/artifact identities are maintained in the
[synthesis qualification](synth/QUALIFICATION.md). **Zero synthesis specimens are
physically USB-qualified.** The pre-existing DSP research row is retained without
rewriting its historical evidence. WLD-01 is a host-only renderer, not an additional
USB instrument. Implemented research specimens remain Draft/HOLD unless their
specific physical and owner-acceptance gates have passed. Keep failed, superseded and inconclusive
candidates discoverable. Do not count a plan, issue, simulation or untested
source as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md)
for status semantics.

The synth rows identify PR #26 as their original donor history. The cumulative
source integration in [PR #38](https://github.com/techrote/USBaudio-ESP32S3/pull/38)
is merged to main; the historical source PR remains linked for provenance. The
current mainline integration does not change the physical status: none of the six
synths has passed target USB qualification.

Post-merge adapter verification found that an out-of-band CC120/CC123 panic could
cross a stream stop/reopen and disarm the next deterministic demo. The production
adapter reproducer is documented in [PR #38's follow-up comment](https://github.com/techrote/USBaudio-ESP32S3/pull/38#issuecomment-7403771448);
[PR #56](https://github.com/techrote/USBaudio-ESP32S3/pull/56) adds a generation-scoped
correction. Its current exact-head checks pass 18/18, including a hosted
ThreadSanitizer publisher/consumer fixture. That fixture covers the panic
publication/barrier interleaving; it does not exercise the full target task graph
or USB/MIDI lifecycle. Until #56 is merged after its target stop/reopen, recovery,
timing and review gates, current main retains the reported synth lifecycle edge case.

TTS-01/02 remain Draft/HOLD: no physical UAC/CDC enumeration, capture continuity,
target timing, reconnect or speech audition is claimed. Their corrected candidate
IDs `303A:80C1`/`303A:80C2` are repository-local provisional values, not external
allocations. The prior `a993906` images used colliding `80B1`/`80B2` IDs and must
not be substituted for corrected builds. Exact-head software and compiled-image
receipts pass at `fa5b480` (13/13 hosted jobs); physical qualification remains
outstanding.
## USB-FX-POPULATION-001 — implemented population, Draft/HOLD

The six independent FX firmware/source directories were originally delivered by
[PR #27](https://github.com/techrote/USBaudio-ESP32S3/pull/27) and are included in
the merged cumulative source integration [PR #38](https://github.com/techrote/USBaudio-ESP32S3/pull/38).
The [campaign index](../research/usb-fx-population-001/README.md) describes
reproduction and the gated owner-delivery artifact. Exact native/build SHA
identities, source hashes, workflow run and application SHA-256 values are in the
generated `delivery.json`, target/native receipts and PR closure record. Build
success is distinct from physical streaming.

| ID | Purpose / source | Native algorithm suite | Target / descriptor / linkage gates | Physical USB | Useful presets |
|---|---|---|---|---|---|
| FX-05 | [Stereo feedback delay](../specimens/fx/FX-05-stereo-delay/README.md) | 26/26 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Stereo echo, slapback, evolving cross echo |
| FX-06 | [Orbit modulation](../specimens/fx/FX-06-orbit-modulation/README.md) | 27/27 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Chorus, flanger, vibrato |
| FX-07 | [ADAA saturation](../specimens/fx/FX-07-adaa-saturator/README.md) | 24/24 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Warm oxide, split reed, broken diode |
| FX-08 | [Resonant filtering](../specimens/fx/FX-08-resonant-filter/README.md) | 26/26 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Velvet wah, vowel orbit, resonant scissors |
| FX-09 | [FDN reverb](../specimens/fx/FX-09-fdn-reverb/README.md) | 23/23 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Short room, wide hall, glass orbit |
| FX-10 | [Granular cloud](../specimens/fx/FX-10-granular-cloud/README.md) | 37/37 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Pitch cloud, reverse mist, captured freeze |

All target profiles are ESP32-S3, UAC2 48 kHz stereo PCM16 duplex, internal RAM, no radio/external hardware. Product/PID/serial distinguish each specimen from TRN-01. Provisional transport lineage is pinned to `4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073`; local integration differences and the rejected initial linkage build are documented. This does not promote the transport or certify Windows/USB behavior. Existing FX-01 through FX-04 briefs are unchanged. Refer to the [scoped RAG note](rag/FX-POPULATION-001.md) and [negative results](../research/usb-fx-population-001/NEGATIVE-RESULTS.md) when comparing candidates.

## Native USB transport and DSP candidates — Draft/HOLD

The transport and physical DSP results remain in separate candidate histories and
must not be attributed to the merged instrument population.

| Candidate | Evidence | Remaining physical boundary |
|---|---|---|
| [TRN-01, PR #23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | Windows UAC2/HID enumeration; reported 180 s exclusive-mode full-duplex digital identity with 8,616,000 compared frames and zero mismatches; onboard effects, generated audio and controls demonstrated | Shared-mode exact identity fails; on-wire descriptor capture, playback-only lifecycle, suspend/reconnect recovery, DAW routing and lower stable periods remain open |
| [USB-DSP-PHYSICAL-001, PR #28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | Corrected recorder's reported 30 min exclusive capture: 86.41M stereo frames, zero host position gaps, zero service deadline misses; exact branch/current checks are listed in the PR | Source-sample continuity is unqualified without the sequence oracle; integrated R1/R2/R3 profiles have not been physically qualified |

Keep both PRs Draft/HOLD until their stated physical and review gates are completed.

TTS-03 is also Draft/HOLD with physical qualification **NOT-RUN**; its candidate `303A:80C3` is repository-local provisional. Exact-head hosted checks and the compiled-image receipt pass at `d9d7e93` ([run 47287340533](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47287340533)); this establishes software and descriptor bytes only. No external allocation, physical enumeration or speech acceptance is claimed.
