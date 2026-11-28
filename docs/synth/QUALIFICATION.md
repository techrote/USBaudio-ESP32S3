# USB-SYNTH-POPULATION-001 qualification

**Disposition: Draft/HOLD for subsequent owner physical evaluation.** This
record distinguishes portable synthesis execution, compiled ESP32-S3 firmware,
and physical USB behavior. The two reserved SuperMinis were not inspected,
reset, flashed or otherwise accessed. No subjective listening evaluation is
claimed. The [collection guide](README.md) describes the instruments and controls;
the [physical procedure](PHYSICAL-EVALUATION.md) defines the remaining gates.

## Source and evidence boundaries

The implementation PR is [#26](https://github.com/techrote/USBaudio-ESP32S3/pull/26),
associated with [issue #25](https://github.com/techrote/USBaudio-ESP32S3/issues/25).
The original implementation commit was
`5b8b597a80c16201a75323435fab31574140ca9d`. Its initial
[hosted run](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46105796823)
successfully built all six independently linked targets in both UAC-only and
UAC/MIDI configurations. That run predates the independent review repairs and
must not be substituted for qualification of later source.

Final source identity, hosted job conclusions and artifact digests are recorded
in the [campaign evidence directory](../../research/usb-synth-population-001/).
Each target artifact also contains its own exact source commit, dependency lock,
compiler identity, build log, actual ELF descriptor evidence, negative descriptor
tests, image hashes, map, disassembly and size report. Every gate is scoped to
those source bytes. Documentation-only archival commits do not retroactively
change the application revision recorded in a build.

Dependencies are locked to ESP-IDF **5.5.6** at
`880a203ae603d08a94d06aa01e0d6761958e5e9e` and registry TinyUSB **0.19.0~3**, component
hash `a40b7f67df6ac254a4afd96c6401cc56f2059ae747d6d7e66b568bca53ad0edc`.
All six committed `dependencies.lock` files were recovered from the first
successful target build and independently checked against these pins. The
hosted workflow verifies the actual SDK commit; it does not trust a container
tag alone. GCC/Clang version strings and compile flags are stored with each
native result. The Python PCM audit pins NumPy 2.2.6 and SciPy 1.15.3.

## Executed synthesis qualification

Every engine has its own test executable and independent mathematical or
output-signal references. Each is separately linked from its own `synth.c`.
Tests include invalid inputs, velocity-zero note-off, sustain where applicable,
release, voice stealing, controller bounds, exact panic/reset silence,
deterministic demo replay and prolonged bounded output. Sample-by-sample
assertion totals are not presented as millions of independent experiments.

| Instrument | Distinct independent witnesses | Stress and limitation |
| --- | --- | --- |
| SYN-01A Copperline | Finite Fourier-series saw reference, bilinear lowpass response, analytic ADSR segment timing, output A4 crossing measurement | Ten grouped suites include one million one-frame retriggers and internal pre-limiter state checks. PolyBLEP improves this measured signal error; it is not universally alias-free. |
| SYN-01B Prismatic | Analytic sine interpolation error, independent DFT of every generated table, Q32 phase increment pitch error, morph continuity and envelope lifecycle/release bounds | Nine grouped suites include one million one-frame retriggers. Harmonic banks constrain stored spectra; interpolation images and modulation sidebands remain. |
| SYN-02A Phase Garden | Double-precision sine oracle, analytical Bessel coefficients for PM sidebands, Q32 pitch and operator release behavior | 55 grouped checks include 100,000 retriggers and 10,000 repeated preset changes. High-pitch index attenuation is a guard, not a complete anti-aliasing solution. |
| SYN-03A Modal Glass | Double-precision analytic damped complex sinusoid, pole radius, modal frequency and T60 decay references | 64 grouped checks plus three hidden-state checks. Individual fast modes retire before subnormal tails while slower modes ring. Configured four objects ×16 modes is not measured S3 capacity. |
| SYN-03B String Field | Output spectral fundamental versus equal-tempered pitch; retained integer-delay control; passive energy and release behavior | 57 grouped checks, five 30-second demos and one million single-frame retriggers. A simplified passive string/body model, not a full bowed-string solver. |
| SYN-04A Seed Choir | Fundamental/partial spectral oracle, deterministic seed replay, independent cellular evolution and density/event-cap checks | 62 grouped checks, four 60-second evolving populations, 120-second held-oscillator test and one million retriggers. Finite seeded tests cannot prove every future stochastic trajectory. |

Representative native results, with detailed methods and source hashes in each
specimen's README/tests/evidence:

| Quantity | Observed result | Interpretation boundary |
| --- | --- | --- |
| Copperline A4 | 439.999728 Hz | One settled patch and crossing estimator, not a complete pitch-range claim |
| Saw versus four-harmonic reference at 5050.78125 Hz | Naive RMS error 0.211777632; polyBLEP 0.0847134514 | About 60% lower combined spectral/waveform error in this experiment; not a pure alias-power measurement |
| Prismatic sine lookup | Linear RMS error 0.000039562; lower-sample/floor control 0.0100183 | Roughly 253× lower error for the tested table/reference; full-engine timing is recorded separately |
| Prismatic Q32 pitch | Maximum tested increment error about 0.0008521 cents, MIDI 0–127 | Phase increment arithmetic; modulation and analog/USB clock errors are separate |
| Phase Garden default 1024-entry sine | Maximum error about 0.00000475 | Within the declared 0.000005 lookup tolerance; four-operator musical spectra are more complex |
| Modal reference | Maximum recurrence error 0.000129964; T60 amplitude error 0.0067477 dB | The isolated double-reference experiment, not all modulated material combinations |
| String Field fractional delay, five selected notes | −0.000234 to −0.010959 cents | Same spectral method and note set; integer-delay control ranges −11.840516 to +5.181754 cents |
| Seed Choir A4 | 440.000 Hz on a 0.01 Hz search grid | Grid-limited estimate, not exact infinite-precision oscillator tuning |

Local GCC O0/O2/O3 and ASan/UBSan results are retained where executed by each
specialist. The local executor's default LeakSanitizer attempt failed because it
runs under ptrace; local address/undefined-behavior checks consequently used
`ASAN_OPTIONS=detect_leaks=0`. This negative environment result is preserved.
The hosted matrix independently runs GCC O2, GCC O3, Clang O3 and GCC ASan/UBSan
with ordinary hosted leak checking. Its actual final receipts determine PASS;
local checks are not substituted for a failed or missing hosted job.

## Adapter, descriptors and audio artifacts

The transport suite exercises 100,000 concurrently produced/consumed complete
stereo packets, sequence wrap, stale epochs, exact empty-queue zero fill,
malformed MIDI and bounded UAC clock/mute/volume requests. The PCM transition
suite has seven analytic ramp and repeated-retarget checks. A deterministic
native fixture executes the **actual production** DSP and MIDI task loops,
parser and epoch queue with stubbed external IDF/TinyUSB APIs and a controlled
test synthesizer. Its 39 checks cover ordered program/note handling, demo/live
handover, panic, a 70-message queue overflow, restart/resume, a fresh-event epoch
race, full-queue pacing and distinct timing scopes. It is not a USB controller,
FreeRTOS or physical timing emulator.

Descriptors are extracted from the real linked target ELF. Target classification
requires a little-endian linked ELF32 executable with Xtensa machine ID 94;
native objects cannot acquire a target evidence label. The exact known-profile
validator checks **76 UAC-only** or **128 UAC/MIDI** conditions, including binding
classes/protocols, descriptor order, clock/terminal/feature graph, channel maps,
PCM subslots, endpoint attributes, alternate settings, function associations
and MIDI jack links. Negative tests reject 96 descriptor mutations and eight
malformed/mislabeled ELF cases across both native profile objects; the target
jobs also execute the applicable negative cases on each real target ELF.
Validation stays active under Python optimization. These are consistency and
known-profile checks, not USB-IF certification or observed Windows admission.

Each of the 31 supplied WAVs contains 24 seconds of stereo PCM16 at 48 kHz, seed
20261128. That is **744 seconds / 12 minutes 24 seconds** of reference material:
29 musical patches and two isolated reference configurations. The runner records
original floating peak/RMS/DC, sample steps, invalid samples and clipping; an
independent Python decoder checks the PCM container, format, frames, hashes,
level, DC and full-scale clipping. It computes Welch spectral descriptors and
channel correlation without relabeling these as aliasing or THD measurements.
All six preset-zero performances also reproduce identical PCM with 47-frame
versus 128-frame render partitions. There is no cross-compiler bit-identity claim.

The browser-openable audition collection preserves original levels and has one
player per instrument, patch selectors, individual WAV downloads and a stop-all
button. Audio never autoplays. It includes source/hash receipts and the PCM
audit. Native synthesis audio is clearly labeled separately from physical USB
capture. Hash manifests exclude themselves and remain reproducible when the
packaging command is rerun. Qualification tools replace stale PASS receipts with
RUNNING/FAIL when a new attempt fails.

## Computation, memory and alternatives

Native capacity CSVs vary requested notes **1, 2, 4, 8, 16**, block frames
**48, 96, 128, 256**, every preset, and three trials of 256 measured blocks.
They record actual active voices at both ends, musical duration, mean time,
p50/p95/p99/max block time and maximum sample magnitude. Requested notes beyond
the configured allocator capacity cause stealing; naturally decaying voices can
retire during a row. Different block sizes cover different durations. Therefore
these rows are workload observations rather than a matched-quality ranking of
unrelated instruments or proof of fully occupied worst-case cost.

Adjacent `clock_gettime` calibration reports three 10,000-pair trials after 256
warmups, clock resolution and tail distributions. Observer cost is retained in
raw timings and never automatically subtracted. SIMD, cache, libm and scheduling
behavior of a hosted x86 machine cannot be converted into S3 polyphony.

| Engine | Main per-sample workload at configured full allocation | Memory and expensive boundaries |
| --- | --- | --- |
| Copperline, 8 voices | 16 waveform evaluations, eight two-integrator filters, 16 envelopes | Per-voice filter coefficients every 16 samples; tanf coefficient updates and sine-wave oscillator evaluation remain target timing concerns |
| Prismatic, 8 voices | Two morphing oscillators and one interpolated table LFO per voice; up to five table interpolations per voice | 28 ×257 signed 16-bit entries =14,392 bytes writable internal table state plus its flash initializer; Q32 phase arithmetic |
| Phase Garden, 6 voices | 24 PM operators with envelopes and selectable dependency routings | 1025-float default sine table; per-note coefficient/ratio setup and preset initialization must be measured separately |
| Modal Glass, 4 objects | Up to 64 damped complex rotations and stereo sums | SoA modal state; coefficients and panning calculated at note-on; per-mode retirement every 256 samples |
| String Field, 6 strings | Six two-tap fractional reads, passive loss filters, body filters and feedback writes | Six ×2048 float samples =49,152 bytes of delay memory; excitation setup touches whole delay lines |
| Seed Choir, 8 grains | Up to 24 complex oscillator rotations, noise, envelopes and stereo sums | Recursive state without large tables; radial normalization every 256 samples; bounded cell/event work at grid boundaries |

Writable engine state is reported from `synth_state_bytes()` and exact target
symbol/map sizes. Native ABI sizes do not include firmware stacks, USB class
state, RTOS heap or flash constants. Firmware uses internal RAM and disables
PSRAM. The target artifact's map and `idf.py size` report are authoritative for
the linked image; total boot-time heap headroom remains a physical measurement.

The retained Phase Garden comparison compiles actual engine variants with
256/1024/4096-entry float tables and `sinf`. The 256-entry variant fails the
selected 0.000005 maximum-error quality budget (about 0.0000753 error), while the
default 1024-entry variant passes. Smaller is therefore not automatically a
qualified optimization. The `sinf` and larger-table controls remain useful.
The modal comparison executes equivalent 64-mode AoS/SoA recurrences with a
matched double-precision output witness. Nine timing repetitions and raw source
identities are retained. A native SoA advantage is a candidate S3 experiment,
not an S3 vectorization result.

No explicit S3 SIMD or ESP-DSP kernel is inserted merely to satisfy an
optimization label. The accepted acceleration research showed why dispatch,
alignment and actual instruction paths must be inspected. These engines use
small independent recurrences or custom lookups whose on-target bottlenecks
must first be measured. Firmware pins its compiler and retains disassembly for
that evaluation. No DSP multicore speedup, PSRAM hot-path advantage or external
compute dependency is claimed.

## Review findings, limitations and remaining gates

The three specialists implemented non-overlapping pairs and reviewed another
pair or the transport. The orchestrator reviewed production state/control
boundaries, independently reran descriptor and adapter cases, compiled/rendered
the population, and owns CI/artifact verification. Review records preserve
negative results and repair identities:

- [Conventional specialist review](../../research/usb-synth-population-001/review-conventional.md): weak descriptor validation, modal subnormal retirement, epoch-event race and competing FIFO writers.
- [Algorithmic specialist review](../../research/usb-synth-population-001/review-algorithmic.md): adapter event order, handover, reset/recovery and timing-scope fixture.
- [Physical/generative specialist review](../../research/usb-synth-population-001/review-physical-generative.md): demo panic rearm, hidden recursive voice-tail growth, stereo replacement, benchmark observer cost and packaging integrity.

The final adapter has one TinyUSB transmit-FIFO writer. TinyUSB's initial
zero-length IN transfers remain an explicit startup admission test. Transport
epochs discard old generated packets; the first live note and subsequent
ordered events wait through a bounded four-millisecond demo fade. Buffered
packets mean panic/control response is not zero-latency at the host. Output
ceiling, smoothed master gain and pre-limiter state tests are useful safeguards;
they do not establish uninterrupted USB streaming.

All six **physical USB, Windows capture, composite MIDI admission, target
deadline, sustained polyphony, runtime heap/stack, reconnect/suspend and
subjective listening gates remain NOT-RUN**. Audio-only is the first physical
candidate. Full duplex and audio-excited instruments were unnecessary for these
six synthesis architectures and are not implemented here. The target UART log
is not assumed accessible through native USB, and no wiring is required or
authorized by this campaign. Device counters are in memory for a future
owner-approved observation method.

Original synthesis, presets and generated harmonic tables contain no proprietary
factory ROM or sampled audio. The repository has no top-level source license;
this mission does not invent a repository-wide grant. TinyUSB and ESP-IDF source
license notices are preserved in the firmware packages. Development VID/PIDs
identify experimental profiles; they are not a commercial USB identity allocation.

Keep the PR Draft/HOLD until the owner chooses the physical evaluation scope.
No merge, board installation or driver change is part of this delivery.
