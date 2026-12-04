# SYN-03A — Modal Glass

An independent instrument built from **four struck resonant objects, each with
up to sixteen damped complex modes**. Different material distributions produce
glass, bowl, wood, wire and imaginary plate timbres. This is the modal branch of
SYN-03, not the separate SYN-03B waveguide/physical instrument. It belongs to
USB-SYNTH-POPULATION-001 / issue #25.

**Disposition: Draft/HOLD.** Native synthesis/oracle tests were executed. Exact
target build, descriptor and artifact results belong to the mission's target
receipts. Physical USB, Windows capture, S3 timing, composite MIDI admission and
subjective listening are **NOT-RUN**. No board was inspected, reset or flashed.

## Materials and performance

| Index | Material | Modal behavior |
| --- | --- | --- |
| 0 | Glass Drops | Bar-like squared spacing, bright sparse high modes, falling decay times |
| 1 | Copper Bowl | Stiffened near-harmonic spacing, long lower-mode decay, strong strike-position response |
| 2 | Wood Blocks | Sparse xylophone-like ratios, short damped body, few audible high modes |
| 3 | Plucked Wire | Nearly harmonic stiff-string distribution with faster high-frequency damping |
| 4 | Impossible Plates | Deliberately inharmonic distribution, broad stereo mode placement and long tails |
| 5 | Single Mode Reference | One damped sinusoid, used to isolate pitch and T60 correctness |

The deterministic demo follows a 19.2-second 64-event phrase. Notes use a
minor/modal pitch collection, variable strike location, varied velocity and
occasional hand damping. Seeded stereo mode positions make runs reproducible
without making all objects spatially identical. Sample-accurate scheduling gives
identical output when the same run is partitioned into different block sizes.

Note-on creates a struck object. Repeated pitches can occupy multiple objects;
note-off damps every active object with that note number. When all four slots
are occupied, the lowest-energy object is replaced. A short held-output fade
softens the displaced object's discontinuity. Velocity affects excitation energy.
Sustain preserves natural ringing after key release; pedal-up applies additional
hand damping. The resonance itself decays even while a key is held.

| Control | Behavior |
| --- | --- |
| CC 7 | Smoothed master gain |
| CC 64 | Sustain; released notes ring naturally until pedal-up |
| CC 70 | 4–16 modes for subsequent excitations |
| CC 72 | 0.25–2.0 decay multiplier for subsequent excitations |
| CC 74 | Strike position, 0.08–0.92 of the normalized object |
| CC 120 | Immediate panic; all modes zero and demo disarmed until demo reset |
| CC 123 | Release/damp all objects and cancel sustain |
| Other CC | Safely ignored |

Mode count, decay and strike changes affect new objects. They do not retune or
rescale already-ringing modes. This avoids a coefficient jump in the audio loop.
Preset changes drop old modes and fade the previous output over 64 samples.

The default UAC-only firmware runs a demo without external control. The optional
standard USB MIDI profile can call the same engine controls, but has separate
build, descriptor and physical qualification. No custom host synthesis program,
DAW plugin or sample stream is needed for instrument audio.

## Recurrence, stability and memory

For each mode, let `r = exp(-ln(1000)/(T60 × sample_rate))` and
`w = 2π × frequency / sample_rate`. Coefficients are `a = r cos(w)` and
`b = r sin(w)`. The state rotates and shrinks using:

```text
next_x = a*x - b*y
next_y = b*x + a*y
output = x
```

With initial `x=0`, `y=-amplitude`, the independent mathematical reference is
`amplitude × r^n × sin(nw)`. Every admitted pole is inside the unit circle;
coefficients do not implement a potentially unstable nonlinear feedback loop.
The test uses that analytic reference, rather than a second copy of the same
recurrence, to measure accumulated float error and decay accuracy.

Material frequency ratios, spectral tilt, high-mode damping and strike position
set the mode population. Modes at or above 18 kHz are omitted. Frequencies are
never clamped to the same high-frequency pitch. Excitation amplitudes are L1
normalized, bounding each object's initial sum of complex amplitudes to 0.18.
Four objects therefore remain conservative before the additional 0.8 default
master gain. A final ±0.8 clamp bounds unusual dense stealing/transition events.

Mode state uses six float arrays per object: real/imaginary state, two rotation
coefficients and two stereo gains. The whole mutable engine is **1,720 bytes**.
There are no waveform tables, samples, delay lines, dynamic allocations or PSRAM
dependencies. A 16-float temporary excitation array is used during note-on.
Coefficients are calculated at note-on; the sample loop uses only bounded
float arithmetic, summing and infrequent energy retirement. It performs no
transcendentals, locks, logging or allocation.

Energy is checked every 256 samples. Individual modes below 1e-18 energy are zeroed at that interval, and objects
below 1e-14 total complex energy are zeroed. Independent per-mode cleanup is
necessary: fast high modes can otherwise become subnormal while the fundamental
continues ringing. Note-off
adds a 0.99935 per-sample amplitude multiplier; its decay is distinct from the
material's natural T60.

## Independent numerical qualification

From this directory:

```sh
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  synth.c tests/test_synth.c -lm -o /tmp/modal-glass-test
/tmp/modal-glass-test
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  tests/test_state.c -lm -o /tmp/modal-glass-state-test
/tmp/modal-glass-state-test
python3 tests/compare.py --output /tmp/modal-layout-comparison.json
```

The first suite passed **64/64 checks**, including:

- Actual recurrence versus independent analytic damped sinusoids at 27.5,
  440, 7931 and 17999 Hz for 96,000 samples each.
- Every tested pole inside the unit circle and independent T60 measurement.
- Whole-engine A4 tuning, malformed event and coefficient inputs, natural
  sustain, hand damping, velocity-zero note-off, energy-based stealing,
  all-notes-off and immediate panic.
- All six material demos, exact block-partition replay, distinct output
  energies, seed-dependent stereo placement and safe preset replacement.
- 192 seconds of aggregate extreme-note, mode-count and decay-control stress,
  followed by complete release-to-silence checks for every material.

The worst absolute damped-mode error was **1.300e-4**, and the largest measured
T60 amplitude error at two seconds was **0.00675 dB**. These are floating-point
native results with `-ffp-contract=off`, not on-target captures. They do not prove
equivalent behavior under other compiler transformations or hardware.

ASan+UBSan ran the suite successfully with `ASAN_OPTIONS=detect_leaks=0`. The
local LeakSanitizer cannot run under the environment's ptrace instrumentation;
its gate remains **NOT-RUN** locally. Hosted CI may exercise it separately.

## Matched layout investigation

`tests/benchmark_layout.c` evaluates 64 equal modes as both an array of structs
(AoS) and separate arrays (SoA), using exactly the same recurrence and sum order.
The first native execution produced **zero output difference** over 48,000
frames. Nine alternating-order trials, each 48,000 frames, retain their raw
timing values in the comparison JSON. Each layout occupies 1,280 bytes for the
five-array matched test; that benchmark is a controlled kernel, not the complete
stereo instrument.

The first GCC 14.2.0 / Linux x86-64 run had median times of about 2.90 ms for
AoS and 1.75 ms for SoA. This is a host result only. It suggests that grouping
mode state is worth measuring on S3, but demonstrates neither S3 SIMD use nor
a sustainable mode capacity. The production instrument uses SoA without any
architecture-specific instructions. There is no fabricated translation from
host throughput into embedded polyphony.

## Firmware and owner evaluation

The independent `firmware/` project links this engine and the optional transport
adapter. It pins ESP-IDF 5.5.6 and Espressif TinyUSB 0.19.0~3, targets ESP32-S3 at
240 MHz with 4 MiB flash, and does not assume PSRAM.

```sh
cd firmware
bash build.sh uac
# Optional experimental standard-MIDI composite:
bash build.sh midi
```

Windows PowerShell equivalents are `./build.ps1 -Profile uac` and
`./build.ps1 -Profile midi` within an initialized ESP-IDF environment. These are
build scripts, not flashing scripts. The primary profile is capture-only UAC2,
48 kHz stereo PCM16. Native reference WAVs in the mission audition collection
are offline renders and are labeled accordingly.

After separate owner authorization and exclusive hardware access, first capture
every material through the ordinary Windows recording endpoint. Check startup,
stop/restart, reconnect, long tails and exact panic. Record complete block costs
including note-on coefficient generation, queue/service deadlines, heap and stack
under four-object/sixteen-mode workloads. High MIDI note numbers admit fewer
modes by design, so worst-case CPU testing should include low notes. Only then
evaluate the independent composite MIDI variant and event-to-sample latency.

## Known limitations

- Four objects and sixteen modes are implementation limits, not S3 performance
  measurements. Modal coefficients use control-rate transcendental calculations;
  a burst of note-ons must be included in target deadline qualification.
- These are simplified resonant objects, not calibrated acoustic models of
  specific physical materials. Preset names describe useful musical intent.
- The engine is linear after excitation except for the emergency output clamp.
  Coupled modes, bowed excitation and audio-input excitation are not implemented.
- Float coefficient rounding slightly changes decay and tuning. The measured
  error thresholds are retained; no exact mathematical-pole claim is made for
  rounded coefficients.
- The comparison kernel excludes stereo weighting, note creation, voice
  stealing and USB work. Its times do not describe complete firmware cost.
- Emergency panic can click because its priority is immediate silence. Normal
  releases and preset transitions are separate operations.
- On-wire descriptors, Windows admission, USB continuity, actual audio quality
  and physical board behavior require the later owner evaluation. No radio,
  peer, wiring, DAC, ADC, custom audio driver or proprietary plugin is required.

All source and material parameters are original; no external preset or sample
collection is embedded.

A cross-review found that additive displaced-output tails could retain or accumulate
under dense retriggers. The current code uses convex old/new blends for both
voice stealing and preset handover. Regressions execute 100,000 rapid retriggers
and 10,000 per-sample preset changes with bounds below the final limiter.

The added hidden-state suite passes **3/3**. Before the per-mode cleanup fix, it
observed 4,522 subnormal real/imaginary states across 1,000 512-frame blocks of a
held low glass note. After repair, the same run observed zero. It also checks
the actual modal amplitudes and stored tails during 100,000 retriggers. This
negative result is retained as the reason whole-object retirement was insufficient.

Original implementation for this repository; no repository-wide license is
asserted. No third-party ROM data or audio samples imported.

Capture start, reopen and resume restart the selected deterministic demo and
the transport's default preset cycling. The first standard-MIDI note requests
a bounded four-millisecond handover to live playing. Panic remains silent until
CC119 requests a demo or capture undergoes a lifecycle restart. These are source
and native fixture behaviors; physical USB operation remains NOT-RUN.
