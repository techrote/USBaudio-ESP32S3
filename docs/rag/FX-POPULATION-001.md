---
id: FX-POPULATION-001
version: 0.1.0
as_of: 2026-11-28
status: implemented-native-qualified-DRAFT-HOLD
scope: six independent USB effects DSP engines; physical USB NOT-RUN
tags: [esp32-s3, usb-audio, delay, modulation, adaa, svf, reverb, granular, numerical-evidence]
---

# First-generation effects population — scoped research claims

Six independently buildable effects engines implement stereo PCM16 transformations
at 48 kHz. No common graph/runtime or numerical representation is prescribed.
This note is additive to the research corpus and does not supersede the transport
mission. **All new physical USB, target CPU time and sustained capacity gates are
NOT-RUN.** Native/offline WAVs are not physical captures. The [comparison dossier](../../research/usb-fx-population-001/COMPUTATIONAL-RESULTS.md)
contains full source identities, workloads, commands, raw-receipt links and
negative results. Target build/descriptor/linkage status belongs to final exact CI.

## Contents

- **FXPOP-001** — State exactly what the six-engine native population has passed.
- **FXPOP-002** — Quantify delay history precision, storage and limit-cycle repair.
- **FXPOP-003** — Compare chorus interpolation accuracy, droop and work.
- **FXPOP-004** — Separate ADAA alias reduction from attenuation and delay.
- **FXPOP-005** — Bound the resonant filter's control-rate approximation.
- **FXPOP-006** — Identify reverb decay, mixing, phase and density evidence.
- **FXPOP-007** — Preserve the granular cursor defect and precise repair.
- **FXPOP-008** — Separate compilation, linkage, memory and physical priorities.

## FXPOP-001 — population and evidence scope

**HOST-REPRODUCED, 2026-11-28.** FX-05/06/07/08/09/10 implement feedback delay,
chorus/flanger/vibrato, nonlinear saturation, resonant filtering, algorithmic
reverb and granular audio respectively. Native numerical counts are
26/27/24/26/23/37, totaling **163 checks, zero failures** on GCC 14.2.0/x86_64 Linux
with C++17, `-O2 -ffp-contract=off`. These are different algorithms, not 163
independent physical experiments. Additional orchestrator cross-checks, host
frame-queue/actual-adapter harnesses and offline-audition checks have their own
receipts. Exact DSP SHA-256 identities are in the dossier; the local orchestration
run had a dirty working tree and must not be attributed solely to its base commit.

All six include actual input/output code, three useful presets, exact bypass,
bounded state/work, reset/segmentation/in-place tests and deterministic source
material. Local ASan/UBSan passed with leak detection disabled because ptrace
prevented LeakSanitizer from completing; local leak checking is not PASS.
Tiny states/controls below 1e−20 now clear explicitly after independent review
found persistent subnormal tails. No target speed follows from these host tests.

## FXPOP-002 — PCM16 delay history saves memory with a scoped precision cost

**HOST-REPRODUCED / DERIVED.** FX-05 header SHA-256
`2d3b27d351af466832b6811d334a9ae364d2e570e0349205023e57ab6e9e1614`;
[study](../../specimens/fx/FX-05-stereo-delay/evidence/native-study.json).
At 48 kHz, 288,000 deterministic stereo frames, preset 2, seed `0x93217dab`, the
same delay algorithm with PCM16 versus float history differed by at most one PCM
code, RMS 0.4363676 code, signal-to-difference 69.8227 dB. This is not device SNR.
Array arithmetic gives 131,072 versus 262,144 B history. Native median costs were
1583 versus 1292 ns/64 stereo frames; compact storage was not a host CPU win.
No PSRAM or target placement experiment was executed.

Convex interpolation/damping/stereo feedback with gain≤0.86 does not remove every
quantization issue: nearest-rounded history retained three PCM codes after 120
native seconds. The [negative regression](../../specimens/fx/FX-05-stereo-delay/evidence/negative-nearest-feedback-limit-cycle.json)
is retained. Truncating persistent history toward zero repaired the exact-silence
gate; output still rounds nearest. A half-frame linear delay attenuates 12 kHz to
0.707107 gain at 48 kHz, while nearest quantizes time. Neither is bandlimited.

## FXPOP-003 — cubic chorus interpolation trades more work for less droop

**HOST-REPRODUCED / DERIVED.** FX-06 header SHA-256
`f17ed2d083914e0bfb5680dd4aa18851d77e091cd899793faddec64704ae211f`;
[study](../../specimens/fx/FX-06-orbit-modulation/evidence/native-study.json).
For a 480.5-frame static delay, amplitude-12000 PCM sine and independent continuous
reference, linear/cubic RMS errors are 18.0793/0.336425 PCM codes at 1 kHz,
645.572/71.7257 at 6 kHz and 2485.281/985.281 at 12 kHz. At 12 kHz their gains are
0.707107/0.883883. Cubic improves these cases but remains nonideal and can overshoot;
explicit bounded feedback state is retained.

The separate three-voice benchmark used five 48,000-frame trials and 64-frame
calls: native medians 3085/4096 ns for linear/cubic. At three voices, two channels
read 12 versus 24 history samples per frame. This is a quality/work tradeoff, not
a matched-quality speedup or S3 timing. Actual 2 Hz modulation sidebands are
measured by the numerical suite, so exposed modulation controls correspond to
executed moving delay. Fast pitch motion may still alias.

## FXPOP-004 — first-order ADAA reduces folding harmonics but colours the signal

**HOST-REPRODUCED.** FX-07 header SHA-256
`158ed6b7d2210e0ae307db449cf0244e0798c304ac39d88d2809a682f08612ff`;
[study](../../specimens/fx/FX-07-adaa-saturator/evidence/study.json).
A peak-0.9 cubic waveshaper input at 10 kHz/48 kHz, 48,000 coherent samples, has its
third folded to 18 kHz. First-order antiderivative averaging reduces the third
relative to the fundamental by **12.2686 dB**, while the fundamental itself loses
**1.48218 dB**. At 17 kHz, reduction is 5.41988 dB and fundamental loss 5.97706 dB.
These numbers describe the raw nonlinear paths; tone/DC/mix are excluded. They
do not imply alias-free processing, identical response or arbitrary-drive quality.

The linearized ADAA path includes a half-sample average, magnitude droop and phase
shift. The dry mix matches that average; hard bypass remains exact. Factored
float integration matched a direct double divided-difference reference within
5.96046e−8 on the timing workload (gate 5e−7); 100,000 independent quadrature pairs
cover knots/coincident values, max error 1.13347e−7. The polynomial optimization
uses scalar arithmetic, not generic S3 float SIMD.

## FXPOP-005 — control-rate SVF approximation has a measured workload limit

**HOST-REPRODUCED.** FX-08 header SHA-256
`ca6847e9ab6b34a464753321e693da167e2eda1012aea31491a7a862af545f14`;
[study](../../specimens/fx/FX-08-resonant-filter/evidence/study.json).
Updating coefficients every 1 versus 16 frames gives identical static PCM outputs.
For the stated one-second stereo multisine, 0.35 Hz/one-octave sweep and no envelope
motion, the difference is 2.343106e−5 RMS full scale (0.768 PCM code), four codes
peak, inside one-code RMS/eight-code peak limits. Higher rates, larger excursions
and envelope transients are not covered by that equivalence claim.

Independent long-double direct-form comparison covers 20 cutoff/Q combinations,
max absolute error 1.8731e−7; 72 analytic magnitude points have maximum relative
error 7.37697e−5. These small-signal gates do not invoke protection. Extreme
full-scale stress deliberately invokes a counted ±16 integrator ceiling and the
soft output limiter. Control work at 3 kHz includes scalar sine/exp2/tangent calls;
actual S3 cost and USB deadline tails are NOT-RUN.

## FXPOP-006 — FDN decay and stereo spread are numerical impulse evidence

**HOST-REPRODUCED / DERIVED.** FX-09 header SHA-256
`12adb9e0f3ec756bf4a8d8a5474edde517c0c2120ba272af02ca273fd246481e`;
[receipt](../../specimens/fx/FX-09-fdn-reverb/evidence/native-gcc-o2.txt).
An eight-line normalized Hadamard feedback matrix, per-line decay gains and convex
lowpass damping form the fixed-coefficient network; protective ±8 limits remain
separate nonlinear behavior. An undamped 1.8-second design yields **1.79729 s**
using a −5 to −25 dB reverse-energy fit extrapolated to −60 dB. Damped short-room
and hall presets yield 0.599688/1.55144 s. These are not acoustic room measurements.
Late stereo correlation is −0.119458; more than 40,000 of 43,200 late samples are
nonzero. That occupancy check is not a perceptual echo-density metric.

The dense-double impulse oracle has max float error 5.06639e−9 and zero PCM-code
difference in the recorded run. Zero all-pass coefficient retains 516 frames of
left input delay; the first full-wet return is at 2009 frames. An initial reference
omitted this and is retained as a failed oracle. A separate 8×8 complex transfer
solve adds 72 phase/magnitude points, max complex error 4.43296e−7, documented in
the [independent review](../../research/usb-fx-population-001/reviews/nonlinear-specialist-cross-review.md).
The matched butterfly replaces 64 dense signed accumulations with 24 additions/
subtractions; its native kernel timing does not certify whole-firmware performance.

## FXPOP-007 — granular history requires precise source-time arithmetic

**HOST-REPRODUCED / DERIVED.** FX-10 header SHA-256
`7503071856627d3b01dcfb25ba7f4486b1efbff1ff6c86f4d7eccff361ed05a9`;
[receipt](../../specimens/fx/FX-10-granular-cloud/evidence/native-gcc-o2.txt).
The original absolute float ring cursor accumulated source-time error, up to
4096 PCM codes peak at 1.97123x over 80 ms grains. Its 1.5x test masked the problem
because the step was exactly representable. The [negative result](../../specimens/fx/FX-10-granular-cloud/evidence/negative-absolute-float-position.txt)
remains. Split integer ring index/Q25 fractional phase now exactly represent
admitted float rates from 0.25 to 2; no audio-rate double or 64-bit arithmetic is
required. Eight non-dyadic forward/reverse tests, 200,000 frames each, are within
one PCM code against independent double source-time arithmetic, with valid past
reads throughout. This is a source-time fix, not an aliasing solution.

At 1.5x for the specified 997 Hz source/envelope, linear versus nearest RMS error
is 14.7657 versus 452.010 PCM codes. Linear interpolation is not bandlimited
resampling; pitch-up and discontinuous/reversed material may alias. Full-grain
history admission, twelve slots, nonnegative normalized weights and faded,
grain-clearing freeze/release transitions bound behavior. Captured freeze can
freeze leading silence, as documented. PCM16 history uses 65,536 B; float storage
would require 131,072 B, a derivation rather than a measured PSRAM comparison.

## FXPOP-008 — compiled resources and physical gates remain distinct

**DERIVED / target BUILD awaiting final receipt / physical NOT-RUN.** Native object sizes are
131,176/16,512/120/192/83,352/70,124 B for FX-05 through FX-10 respectively. These
are native ABI measurements, not S3 static/heap headroom. Default code requires
no PSRAM. Target projects pin ESP-IDF 5.5.6 (`880a203ae603d08a94d06aa01e0d6761958e5e9e`),
UAC component 1.3.2, TinyUSB 0.19.0~3 and the stated provisional TRN-01 lineage.
Use final image/config/ELF, descriptor and linked-call-site receipts to establish
build status; no final CI PASS is asserted by this note.

A first target build's lifecycle wrappers were absent from actual call sites
although compilation/descriptors passed. Its [receipt](../../research/usb-fx-population-001/evidence/first-target-linkage-REJECTED.json)
is explicitly FAIL/REJECTED. The replacement must pass real call-site checks;
build success alone is not lifecycle proof. Physical Windows UAC enumeration,
continuous duplex, clocks/drift, underflow/overflow/restart, suspend/reconnect,
latency, CPU tails and sustainable preset capacity remain NOT-RUN. Prioritize
those one-board gates after exclusive access and owner authorization. No ASIO,
wireless, cluster or target float-SIMD capability is implied.
