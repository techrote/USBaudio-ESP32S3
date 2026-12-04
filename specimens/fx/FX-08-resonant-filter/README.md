# FX-08 — Velvet wah / stereo resonant filter

An independent dynamic stereo filter specimen for issue #24. **Draft/HOLD.** Native
DSP/oracle tests have executed. Firmware builds, descriptors and physical USB are
separate gates in the population index; physical streaming remains **NOT-RUN**.
Offline audition files are native renders, not recordings from a board.

**Question:** can a topology-preserving state-variable filter combine resonant
colour, continuous response morphing, stereo motion and signal-driven wah at a
small fixed memory cost, with most coefficient calculation moved to control rate?
Both one-frame and sixteen-frame coefficient schedules are executable within this
specimen. They share no DSP runtime with other specimens.

## Presets and operation

| ID | Name | Intended sound | Key behavior |
|---|---|---|---|
| 0, default | Velvet wah | Animated low/band blend; opens with input level | 1.4 kHz base, Q 2.2, 0.28 Hz stereo sweep, positive envelope motion |
| 1 | Vowel orbit | Narrow, moving vowel-like bands in opposite stereo phases | 900 Hz base, Q 5.5, 0.16 Hz, ±2.3 octave sweep, normalized bandpass |
| 2 | Resonant scissors | Brighter, cutting response which closes on strong input | 2.4 kHz base, Q 4, 1.2 Hz, band/high blend, negative envelope motion |

Preset 0 is useful immediately after startup. Route a host application to send
ordinary 48 kHz stereo audio to the FX-08 playback endpoint and record its capture
endpoint. No custom DAW plugin, custom driver, analog converter, radio, additional
wiring or compulsory control application is needed. Host routing remains explicit;
enumeration alone does not connect an audio application to the effect. Optional
preset/control support is described with the included firmware.

## Controls and lifecycle

`fx08::Engine` (`EngineT<16>`) in `dsp.hpp` accepts interleaved PCM16 stereo buffers
through `process(input, output, frame_count)` at **48,000 Hz**. Exact in-place
operation and arbitrary segmentation work; partially overlapping buffers do not.
Call `set_preset`, `set_params`, `set_bypass` and `reset` from the processing owner
between blocks. These methods are not an unsynchronized cross-thread control API.

| Field | Range | Meaning |
|---|---|---|
| `cutoff_hz` | 80–12,000 Hz | Base frequency, before motion |
| `q` | 0.5–8 | Resonance; lowpass amplitude at cutoff equals Q in the linear regime |
| `morph` | 0–2 | 0=lowpass, 1=bandpass, 2=highpass, continuous intermediate blends |
| `lfo_hz` | 0–8 Hz | Sweep frequency; 0 holds phase |
| `lfo_octaves` | 0–4 | Bipolar exponential cutoff sweep depth |
| `stereo_phase` | 0–0.5 cycles | Right-channel LFO phase offset |
| `envelope_octaves` | −3–+3 | Input-amplitude contribution to cutoff |
| `drive` | 0.25–4 | Input gain before the resonant filter |
| `mix` | 0–1 | Wet/dry fraction |
| `output` | 0–1 | Final gain before a bounded soft ceiling |

The effective modulated cutoff clamps to 40–18,000 Hz. Finite values outside the
ranges clamp; nonfinite controls fall back to defaults. Values with magnitude
below 1e−20 canonicalize to zero before clamping. Invalid preset indices
select preset 0. Targets smooth with a 12 ms exponential time constant, evaluated
every sixteen frames (3 kHz). This does not mean every transition finishes after
12 ms. `set_params(p,true)` snaps for offline configuration; `reset()` afterward
creates a fresh test/stream state. The stereo envelope follows the larger absolute
input channel with approximately 5 ms attack and 100 ms release.

`reset()` clears resonators/envelope, resets the unsigned 32-bit phase accumulator,
resets the control tick and snaps to the last targets. Hard bypass copies PCM bits
exactly. Bypass transitions also clear state to prevent stale resonator tails on
unbypass. Bypass switching is immediate; click-free switching at an arbitrary input
sample is not claimed. Reset/control and processing must not race.

## Filter and output engineering

The two-channel scalar float32 core solves a trapezoidally integrated linear
state-variable filter. With `g=tan(pi*fc/fs)`, `k=1/Q`, `a1=1/(1+g*(g+k))`,
`a2=g*a1`, `a3=g*a2`, it calculates simultaneous low, band and high responses.
Bandpass output is multiplied by `k`, giving unity amplitude at the centre in the
linear regime; low/high outputs retain their resonant shape. Morphing blends
neighboring responses. This is an actual moving resonant filter, not a fixed EQ.

Each channel has independent filter state. The shared envelope controls frequency
but does not mix audio, so a silent channel remains silent. Sine and exponential
modulation and tangent/coefficient calculation occur at control rate. The float
state uses two bounded integrators per channel. Integrator, envelope and smoothed
control values below 1e−20 are zeroed to avoid prolonged tiny-value work; a twelve-
second silent-tail regression checks the complete numerical state. Each
clipping/recovery event is counted; valid
extreme drive/resonance/modulation can deliberately reach the ±16 integrator
ceiling. This limit is inactive throughout the independent linear-response tests.

The final soft ceiling is linear up to magnitude 0.75 and asymptotically approaches
0.95 using a rational knee. Thus full-scale extreme sweeps remain bounded, but
limiting can audibly distort. No claim of linear response is extended into the
limiter or state protection region. Quantization rounds to nearest, halfway away
from zero, then saturates to PCM16 endpoints; nonfinite output converts to zero.
There is no dynamic allocation, I/O, waiting or queue in the audio loop.

## Native qualification and computational comparison

From this directory:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off tests.cpp -o /tmp/fx08-tests
/tmp/fx08-tests
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -ffp-contract=off tests.cpp -o /tmp/fx08-sanitizers
ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 /tmp/fx08-sanitizers
g++ -std=c++17 -O2 -ffp-contract=off study.cpp -o /tmp/fx08-study
/tmp/fx08-study > /tmp/fx08-study.json
```

The initial local execution is retained in
[the source-hashed native receipt](evidence/local-native-qualification.json),
[test output](evidence/optimized.txt), [ASan/UBSan output](evidence/address_undefined.txt)
and [study JSON](evidence/study.json). LeakSanitizer aborts under this container's
ptrace runner; the negative attempt is recorded and local address/UB execution
used `ASAN_OPTIONS=detect_leaks=0`. Hosted leak detection remains a separate gate.

The **26 checks** include long-double direct-form LP/BP/HP comparisons across 20
cutoff/Q pairs, 72 independently calculated bilinear magnitude points, Q gain and
band normalization, exact bypass, segmentation, in-place processing, deterministic
reset, stereo isolation, all preset silence, measured one-octave LFO sweep and
quarter-cycle stereo offset, envelope response, nonfinite controls and 768,000
full-scale frames with extreme parameter changes. The direct-form error limit is
2e−6 at the explicitly small test level; the magnitude relative-error limit is
2e−4. These gates do not use the implementation recurrence as its own oracle.

The executed local oracle's maximum absolute error was about **1.87e−7** and its
maximum magnitude relative error about **7.38e−5**. The severe full-scale sweep
caused **310,996 counted integrator ceiling events** on the initial qualification
run; this is retained as evidence of deliberate nonlinear protection, not silently
reported as an unclipped stability pass. Default/preset behavior and extreme
protection have separate tests.

`study.cpp` emits seven raw host timing trials for each control schedule, both
static and slowly modulated. The static outputs are bit-identical. At 0.35 Hz and
one octave depth on its stated stereo multisine, the sixteen-frame version differs
by about **2.34e−5 RMS full scale** and **0.0001221 peak full scale** (four PCM16
codes). Acceptance is below one code RMS and eight codes peak for this workload.
This comparison intentionally retains the sixteen-frame modulation approximation;
it does not prove equivalence for 8 Hz motion, large sweeps or envelope transients.
Host benchmark timing cannot predict S3 throughput or USB deadline headroom.

## Memory, implementation provenance and open gates

The native qualification ABI reports **192 bytes** for `Engine`; target object
size is independently reported by firmware evidence. State is inline and fixed,
with a handful of stack temporaries, no sample history and no PSRAM dependency.
The SVF recurrence takes seven multiplies plus seven adds/subtracts per channel
per frame, before drive/morph/mix, guards, envelope and conversion. Coefficient work
adds two sine, two exp2 and two tangent evaluations per sixteen frames, plus
bounded scalar control arithmetic. No float SIMD or physical cycle claim is made.

Source is an original, [MIT-licensed](LICENSE) implementation of the stated equations; no
third-party code is vendored. Primary mathematical references:
[Andrew Simper, *Linear Trapezoidal State Variable Filter*](https://cytomic.com/files/dsp/SvfLinearTrapezoidalSin.pdf)
and the repository's [processor-specific research](../../../docs/rag/S3-ACCELERATION-001.md).
The reference paper is background for the TPT family; this specimen uses the
explicit tangent/solved-state equations above and an independent direct-form oracle.

Physical target execution, CPU/block-time tails under duplex USB, enumeration,
clock drift, continuity, reconnect/suspend/restart, latency and owner audition
remain separate **NOT-RUN** gates until actually measured. See the population's
owner instructions before installing firmware; no physical board was touched by
this mission. Keep the candidate Draft/HOLD.
