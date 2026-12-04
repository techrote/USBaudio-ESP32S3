# FX-07 — Warm oxide / ADAA saturation

An independent stereo nonlinear USB effects specimen for issue #24. **Draft/HOLD.**
The DSP is implemented and has executed native numerical tests. Target build,
descriptors and USB transport have separate receipts in this population's index;
physical USB streaming is **NOT-RUN**. Offline WAVs are native renders, not captures.

**Question:** can a piecewise polynomial saturator produce useful drive, asymmetric
colour and controllable brightness while reducing folding harmonics without an
oversampling buffer? A matched memoryless path and a double-precision divided-
difference reference remain executable for comparison. This specimen depends on
neither another effect nor a common graph or DSP engine.

## Sound and presets

| ID | Name | Intended sound | Drive / bias | Mix / output |
|---|---|---|---|---|
| 0, default | Warm oxide | Rounded peaks and warm upper harmonics; useful on bass or percussion | 2 / 0 | 0.70 / 0.65 |
| 1 | Split reed | Asymmetric, reedy edge with more high-frequency drive | 4.5 / +0.25 | 0.90 / 0.52 |
| 2 | Broken diode | Strongly clipped, deliberately aggressive texture | 10 / −0.28 | 1 / 0.40 |

The firmware starts with preset 0. Ordinary host playback to the FX-07 USB audio
output and capture from its recording input is the intended routing; a host audio
application must explicitly connect those endpoints. The effect requires no custom
driver, plugin, ADC/DAC, radio, additional wiring or control utility. Volume starts
conservatively; exact USB gain/mute and optional preset-control behavior belongs to
the included firmware documentation. See the population owner-evaluation guide
before installing anything; this mission did not access or flash a board.

## Parameters and lifecycle

`fx07::Engine` in `dsp.hpp` processes interleaved stereo PCM16 at **48,000 Hz**.
`process(input, output, frames)` accepts arbitrary block sizes and supports exact
in-place operation. Buffers may not partially overlap. Call `set_preset(0..2)`,
`set_params(Params)` and `set_bypass(bool)` on the same processing owner, between
blocks. Concurrent control/reset calls require serialization in the transport.

| Parameter | Accepted range | Purpose |
|---|---|---|
| `drive` | 0.25–12 linear | Gain before the nonlinear curve |
| `bias` | −0.45–+0.45 | Asymmetry; even harmonics and altered clipping symmetry |
| `emphasis` | 0–2 | Adds the high-frequency residue of a 2 kHz one-pole before drive |
| `tone_hz` | 500–18,000 Hz | One-pole wet-path brightness; nominal RC frequency, not a prewarped −3 dB specification |
| `mix` | 0–1 | Wet/dry blend |
| `output` | 0–1 | Final gain |
| `adaa` | `true` / `false` | Integrated or memoryless evaluation of the same curve |

Continuous controls and algorithm crossfade use a 10 ms one-pole smoothing time
constant. This is a gradual transition, not a fixed 10 ms completion guarantee.
The output-tone coefficient is calculated only when controls change. Finite out-of-
range controls clamp; NaN/infinity use the documented field's default. Values with
magnitude below 1e−20 canonicalize to zero before range clamping. Invalid
preset IDs select preset 0. `set_params(p, true)` bypasses smoothing for offline
setup; follow it with `reset()` when starting a fresh stream.

`reset()` clears both channels' histories and snaps controls to their last target.
Hard bypass copies every PCM16 bit exactly, including −32768, and performs no DSP.
Changing bypass clears histories so unbypass cannot reveal a stale tail. Bypass is
deliberately an immediate switch; it is not promised click-free on arbitrary audio.
With ADAA enabled, the dry path uses the same half-sample average as the linearized
ADAA path. `mix=0` therefore differs from hard bypass in phase and, at high
frequencies, magnitude. The bypass test verifies exact identity explicitly.

## Algorithm and numerical contract

Samples convert by `float(pcm)/32768`. Each channel has its own pre-emphasis,
nonlinear history, DC blocker and output-tone state. The transfer is

\[
f(x)=\begin{cases}1.5x-0.5x^3,&|x|\le1\\\mathrm{sgn}(x),&|x|>1.\end{cases}
\]

Its continuous antiderivative is `F(x)=0.75x²−0.125x⁴` inside the cubic region and
`|x|−0.375` outside. First-order antiderivative antialiasing evaluates the average
of `f` over the straight segment joining the previous and current driven samples.
For two interior points, the exact factored expression is
`(x+p)*(0.75−0.125*(x*x+p*p))`; coincident values need no division. Crossing intervals
split at −1 and +1, use exact cubic interval averages and constant saturated areas,
and perform one final division. This avoids cancellation around the knots without
an epsilon-dependent switch to a different curve. The nonlinearity is bounded by
±1; bias subtraction may enlarge the wet transient before gain/mixing.

A ~20 Hz one-pole DC blocker removes persistent asymmetry offset, and the wet tone
filter limits brightness. The DC state has a deliberate ±4 ceiling as a final
fault/transient bound. Recursive audio state and smoothed controls below 1e−20 are
explicitly cleared; a three-second tail/control-decay regression rejects lingering
subnormal values. PCM output rounds to nearest with ties away from zero and
saturates to [−32768,32767]; nonfinite conversion becomes zero. This endpoint rule
is tested. No allocation, I/O, locks, queues or transcendental calls occur inside
the sample loop. The processing owner must reset after an actual stream restart.

ADAA is **not alias-free**. It changes phase and high-frequency magnitude, and a
first-order reconstruction does not supply a bandlimited continuous input. The
study records those costs alongside the folding-harmonic reduction. Strong drive
past the cubic region produces further harmonics, so the exact three-harmonic
test cannot be extrapolated to every preset or signal.

## Executed native qualification and reproduction

From this directory, with C++17 and the standard library:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off tests.cpp -o /tmp/fx07-tests
/tmp/fx07-tests
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -ffp-contract=off tests.cpp -o /tmp/fx07-sanitizers
ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 /tmp/fx07-sanitizers
g++ -std=c++17 -O2 -ffp-contract=off study.cpp -o /tmp/fx07-study
/tmp/fx07-study > /tmp/fx07-study.json
```

The initial local run is retained in
[the source-hashed native receipt](evidence/local-native-qualification.json),
[test output](evidence/optimized.txt), [ASan/UBSan output](evidence/address_undefined.txt)
and [study JSON](evidence/study.json). LeakSanitizer cannot operate under this
container's ptrace runner; its failed attempt is recorded. The local address/UB
rerun used `ASAN_OPTIONS=detect_leaks=0`. Hosted leak detection is a separate gate.

The **24 checks** include 100,000 independent knot-split Simpson-quadrature pairs,
boundary/coincident samples, exact analytic cubic fundamental/third amplitudes,
stereo isolation, silence, deterministic reset, arbitrary segmentation, in-place
processing, exact bypass, parameter sanitization and 768,000 full-scale stress
frames with drive/bias/tone/algorithm changes. Numerical tolerance is 5e−7 for the
integral comparison and 3e−7 at the boundaries, below one normalized PCM16 code.
These are algorithm gates, not target execution or USB continuity evidence.

`study.cpp` writes JSON with seven coherent spectral rows and seven raw timing
trials per arithmetic alternative. The 10 kHz, peak-0.9 cubic test produced about
**12.27 dB less aliased third relative to the fundamental**, alongside **1.48 dB
fundamental attenuation** relative to memoryless shaping. At 17 kHz the third
reduction is only about 5.42 dB and fundamental attenuation is about 5.98 dB. These
negative tradeoffs are retained; the modes do not have identical frequency response.
The matched arithmetic comparison gates float integrated output against a direct
double antiderivative reference, with a 5e−7 maximum-error limit. Timing is native
host ns/mono sample, excludes the rest of the effect and must not be read as S3
speed. Exact local/compiler/source receipts accompany the generated evidence.

## Resources, provenance and remaining gates

Native `sizeof(Engine)` is **120 bytes** on the qualification ABI; target ABI size
is reported separately. All state is inline and fixed. Working temporaries are a
small constant number of floats; there is no delay history or PSRAM requirement.
The inner stereo frame contains roughly 100 elementary scalar arithmetic
operations for the interior ADAA path, plus comparisons/PCM conversion; crossings
add bounded piece integration and division. This is an operation sketch, not an
instruction count or cycle estimate. No S3 float SIMD claim is made.

Code is an original implementation of the stated polynomial and its integral,
licensed under [MIT](LICENSE); no third-party source was copied. The general method is
documented by Parker, Zavalishin and Le Bivic,
[DAFx 2016, *Reducing the Aliasing of Nonlinear Waveshaping Using Continuous-Time Convolution*](https://dafx.de/paper-archive/2016/dafxpapers/20-DAFx-16_paper_41-PN.pdf).
The repository's [S3 acceleration note](../../../docs/rag/S3-ACCELERATION-001.md)
supplies the processor/evidence cautions. C++ has no external native dependency.

Remaining physical gates: device/descriptor admission, host routing, continuous
duplex timing and CPU usage, endpoint clocks/drift, USB restart/suspend/reconnect,
end-to-end latency and captured audio quality on the identified SuperMini. Neither
native timing nor firmware compilation closes those gates. Retain Draft/HOLD.
