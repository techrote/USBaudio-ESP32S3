# SYN-01A — Copperline subtractive instrument

**Draft/HOLD.** An original eight-voice subtractive instrument for one ESP32-S3
SuperMini, generating 48 kHz stereo PCM locally. The synthesis source has executed
native qualification. Firmware build receipts and USB descriptor checks belong
to the population qualification record. Physical USB capture, on-board deadlines
and subjective listening evaluation are **NOT-RUN**.

This is variant **SYN-01A** of the existing SYN-01 family, developed for
[USB-SYNTH-POPULATION-001](https://github.com/techrote/USBaudio-ESP32S3/issues/25)
and [DAW-SYNTH-001](https://github.com/techrote/USBaudio-ESP32S3/issues/4).
The comparison question is whether compact polyBLEP oscillators, independently
controlled amplitude/filter envelopes and a control-rate resonant filter provide
useful polyphony without large tables or a universal synthesizer framework.

## Sound and presets

| Preset | Character and construction | Demonstration |
| --- | --- | --- |
| 0 — Copper Bass | Saw/pulse blend, fast filter sweep, mild detune, resonant low register | Accented minor arpeggio |
| 1 — Glasswire Lead | Asymmetric pulse and detuned saw, sustained envelope, vibrato/PWM expression | Higher-register lead phrase |
| 2 — Slow Orbit Pad | Detuned saw pair, slow attack/release, slow brightness modulation, wide panning | Minor-triad progression |
| 3 — Plectrum Keys | Saw/triangle blend, short amplitude/filter decay, bounded noise excitation | Velocity-varied plucks |
| 4 — Hollow Lantern | Sine/pulse mixture, no detune, rounded sustained envelope | Hollow melodic sequence |

The demo runs at 120 BPM in a deterministic 32-eighth-note, eight-second phrase.
It exercises note-off, velocity and slow modulation/color changes. Set a preset
with `synth_set_preset`, call `synth_demo_reset(seed)`, then render with
`synth_demo_render`. Reset preserves the selected preset and resets controllers
to their documented defaults. A seed affects the pluck-noise source; the other
presets do not require random behavior. A reference render is native/offline
audio, not a physical USB capture.

## Independent architecture

Each voice owns two floating-phase oscillators, amplitude and brightness linear
ADSR envelopes, a two-integrator topology-preserving state-variable lowpass,
velocity, pan, noise state and a short voice-replacement fade. Saw and pulse use
polynomial bandlimited-step correction. Sine uses `sinf`; triangle is continuous
but its corners are not explicitly bandlimited. No blanket alias-free claim is
made. Pulse width is constrained at high pitches to separate its corrections.

The filter coefficients update every 16 samples (3 kHz control rate); oscillator
and filter state update each sample. Cutoff is bounded to 35–14,000 Hz and Q to
0.5–3.0. Pitch, filter envelope, key tracking and LFO determine brightness. The
filter topology is tested against the independently evaluated bilinear-transform
frequency response of a second-order analog lowpass. Controls are smoothed at
audio rate. Vibrato uses a bounded small-cents linear approximation; this does
not claim exact exponential pitch modulation.

The allocator reuses a held instance of a repeated pitch, otherwise chooses an
idle voice, then a released/quiet voice. Age breaks ties. A 96-sample convex crossfade from the previous output value protects
replacement continuity while the new envelope starts. The old and new weights
sum to one, preventing recursive tail growth under per-sample retriggers. This is a bounded two-millisecond transition, not an overlapping ninth
voice. Note-off releases matching held voices; sustain defers those releases.
An inactive voice has its resonator state cleared to prevent indefinite tails.

There is no dynamic allocation, I/O, logging, radio or blocking operation in the
render loop. All functions operate on one independent specimen instance and must
be called serially by its audio/event owner. The USB adapter does not require
other specimens or a common patch/voice engine.

## Controls and safety behavior

| Input | Behavior |
| --- | --- |
| Note-on, velocity 1–127 | MIDI pitch 0–127, velocity-sensitive new/retriggered voice |
| Note-on, velocity 0 | Note-off |
| Invalid pitch above 127 | Ignored |
| Velocity/control value above 127 | Clamped to 127 |
| CC1 | Vibrato, pulse-width and brightness modulation depth |
| CC7 | Smoothed volume; default 0.8 |
| CC64 | Sustain pedal, threshold 64 |
| CC71 | Resonance multiplier, bounded by final Q limit |
| CC74 | Four-octave brightness multiplier range |
| CC120 / `synth_panic()` | Immediate exact silence; all voice and pedal state cleared |
| CC121 | Reset expression/color/resonance and release sustain |
| CC123 | Release all notes, including sustained notes |
| `synth_set_preset(n)` | Clear notes and select preset; invalid index selects preset 0 |

Program changes, panic and transport reset are intentionally immediate. Notes
and continuous performance controls use envelopes/smoothing. Panic guarantees silence and stops the deterministic demo scheduler. CC123
releases voices and also stops scheduling. Only `synth_demo_reset` enables the
demo again. Ordinary render and demo render therefore remain silent after panic,
even across later musical event boundaries. Output has a unity region below 0.65 FS and a continuous soft knee
bounded below 0.79 FS. Default levels are conservative; the safety knee is not a
substitute for physical transport/host-gain qualification.

## Build and native qualification

From this directory, using a C11 GCC or Clang toolchain:

```sh
mkdir -p build-native
cc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -DSYNTH_TEST \
  synth.c tests/test_synth.c -lm -o build-native/test-synth
./build-native/test-synth
```

The executable runs ten substantive test groups: API/silence, oscillator
Fourier oracle, filter analytic oracle, envelope timing oracle, complete note and
pedal lifecycle, A4 tuning, block-partition-invariant demos for all five presets,
adversarial note/control stability, panic/demo stop across multiple event
boundaries, and one million consecutive one-frame retriggers with inspection of
internal pre-limiter voice output and subsequent recovery. Scalar assertion counts include each
sample and are not counts of independent experiments. The adversarial phase is
10.104 seconds per preset (50.521 seconds total); lifecycle and reference tests
add further rendered duration. It exercises the full MIDI pitch range, repeated
stealing, full-volume extremes, sustain and exact panic silence.

Local GCC O0/O2/O3 runs passed. Local ASan/UBSan runs passed with leak detection
disabled because LeakSanitizer cannot operate under this executor's `ptrace`;
the failed default LeakSanitizer attempt is retained in the receipt. Hosted
sanitizer qualification should retain normal leak checks. The engine allocates
no heap memory. See [source-hashed local receipt](evidence/native-local.json).

Observed native measurements from this source:

| Quantity | Result and scope |
| --- | --- |
| Measured A4 | 439.999728 Hz, settled Hollow Lantern, interpolated positive crossings |
| Naive saw RMS error | 0.211777632 versus a four-harmonic Fourier reference at 5050.78125 Hz |
| PolyBLEP saw RMS error | 0.0847134514 against the identical reference, approximately 60% lower |
| Maximum tested output magnitude | 0.383131891 FS in this deterministic test corpus |
| Persistent engine state | 1,224 bytes on the native compiler; eight 144-byte voices plus global state |

The saw metric includes both residual aliasing and changed in-band harmonics;
it is **not** a universal alias-power reduction claim. None of these native
results establish ESP32-S3 throughput or sustainable USB polyphony.

## Target firmware and subsequent physical evaluation

The independently buildable target project is [firmware](firmware/), using the
population's pinned provisional USB transport. With its pinned ESP-IDF environment
exported, `bash firmware/build.sh uac` builds the UAC-only profile; the separately
qualified `midi` build is an experimental standard-MIDI composite profile.
No PSRAM is required. Check the population build/descriptor receipts for exact
source, dependency, artifact hashes and per-profile statuses. Compilation alone
does not qualify enumeration, FIFO admission or continuous capture.

After the transport owner releases the identified board and explicitly
authorizes physical evaluation: preserve its current image and recovery path,
install only the intended specimen artifact, capture its recording endpoint in
an ordinary Windows audio application at stereo PCM16/48 kHz, compare demo
timing/levels and sustained-pitch spectra with the offline references, then test
start/stop, reconnect, panic and worst-case eight-voice controls. Record callback
deadline tails, underruns, CPU/heap/stack and captured discontinuities before
claiming usable target polyphony. No board access, flashing, boot configuration,
driver changes or wiring occurred during native qualification.

## Limitations and provenance

Original implementation for this repository; no repository-wide license is
asserted. No third-party ROM data or audio samples imported. PolyBLEP, ADSR and state-variable filtering are standard
DSP constructions implemented here independently. Eight voices are the configured
capacity, not a measured on-board guarantee. Linear ADSR corners, control-rate
filter updates, the uncorrected triangle and high-note nonlinear modulation can
introduce spectral artifacts. Optional full-duplex/audio-excitation synthesis is
not implemented. No S3 SIMD, multicore or fixed-point speed advantage is asserted.

## Independent review corrections

Independent review found that the original demo scheduler could restart notes
after panic and that additive held-output replacement tails could accumulate
under a one-frame retrigger storm. Both behaviors were repaired before final
qualification. Explicit demo-running state and a convex replacement crossfade
now have executed regression tests. Demo scheduling uses bounded sample/step
counters instead of a per-sample 64-bit divide. These corrections do not assert
physical timing or erase the original negative findings.
