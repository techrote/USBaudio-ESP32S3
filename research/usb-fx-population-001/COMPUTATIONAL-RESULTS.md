# USB-FX-POPULATION-001 — computational results

**Evidence date: 2026-11-28. Draft/HOLD.** Six independent stereo PCM16 effects
engines at 48 kHz are implemented. This dossier records native numerical work,
content-hashed source, arithmetic/resource derivations and retained failures. It
is not physical USB qualification and does not select a repository-wide DSP
runtime, numerical representation or transport scheduler.

## Contents

- **Scope and identities** — Distinguish the exact DSP content from a dirty local checkout and pending target receipts.
- **Resource and qualification table** — Show separate engines, numerical checks and native object sizes.
- **Controlled comparisons** — Preserve the workload, fidelity budget and measured cost of each alternative.
- **Negative outcomes** — Retain quantization, cursor, subnormal and target-linkage failures.
- **Reproduction and physical priorities** — Give commands and the still-unmeasured target questions.

## Scope and identities

Native evidence uses x86_64 Linux and GCC 14.2.0 (`Debian 14.2.0-19`), C++17,
`-O2 -ffp-contract=off` unless the linked receipt identifies a sanitizer build.
The local final orchestration receipt was generated with a dirty working tree
based on `8781379d344a8a83aba5bb6d73c58aa3c59804de`; that base commit alone is **not**
the tested DSP identity. Use these SHA-256 identities, the per-specimen source
hashes/commands, and the eventual clean-source CI/package manifest. The final
orchestration run observed 163/163 algorithm checks, 18 cross-checks per specimen,
frame-queue and actual-adapter host harnesses, and an offline audition audit PASS.
These host harnesses do not execute USB hardware.

| ID | DSP source | SHA-256 |
|---|---|---|
| FX-05 | [FX-05-stereo-delay/dsp.hpp](../../specimens/fx/FX-05-stereo-delay/dsp.hpp) | `2d3b27d351af466832b6811d334a9ae364d2e570e0349205023e57ab6e9e1614` |
| FX-06 | [FX-06-orbit-modulation/dsp.hpp](../../specimens/fx/FX-06-orbit-modulation/dsp.hpp) | `f17ed2d083914e0bfb5680dd4aa18851d77e091cd899793faddec64704ae211f` |
| FX-07 | [FX-07-adaa-saturator/dsp.hpp](../../specimens/fx/FX-07-adaa-saturator/dsp.hpp) | `158ed6b7d2210e0ae307db449cf0244e0798c304ac39d88d2809a682f08612ff` |
| FX-08 | [FX-08-resonant-filter/dsp.hpp](../../specimens/fx/FX-08-resonant-filter/dsp.hpp) | `ca6847e9ab6b34a464753321e693da167e2eda1012aea31491a7a862af545f14` |
| FX-09 | [FX-09-fdn-reverb/dsp.hpp](../../specimens/fx/FX-09-fdn-reverb/dsp.hpp) | `12adb9e0f3ec756bf4a8d8a5474edde517c0c2120ba272af02ca273fd246481e` |
| FX-10 | [FX-10-granular-cloud/dsp.hpp](../../specimens/fx/FX-10-granular-cloud/dsp.hpp) | `7503071856627d3b01dcfb25ba7f4486b1efbff1ff6c86f4d7eccff361ed05a9` |

The FX-06 sine table is separately hashed in its local-execution receipt. Test and
study source hashes are in the FX-05/06 local-execution and FX-07/08 local-native-
qualification receipts. FX-09/10 test sources are carried in the final source
snapshot; their review identities and independently executable oracle are in
[the nonlinear specialist review](reviews/nonlinear-specialist-cross-review.md).
Numbers below link directly to the retained per-specimen receipts, rather than
silently mixing local timings with later hosted timings.

## Resource and qualification table

**HOST-REPRODUCED:** `sizeof(Engine)` on the native ABI, numerical checks and test
results. **DERIVED:** array storage arithmetic and loop structure. Native object
size excludes firmware queues, task stacks, libc/USB state, caller blocks and
transient compiler-selected stack temporaries. Two caller-owned 48-frame stereo
PCM16 blocks would add 384 bytes; the complete firmware uses its own accounting.

| ID | Implemented transformation | Native checks | Native DSP object bytes | Main persistent storage / work |
|---|---|---:|---:|---|
| FX-05 | Fractional stereo feedback delay with damping/cross-feedback | 26/26 | 131,176 | 131,072 B PCM16 history; four reads/two writes per linear stereo frame |
| FX-06 | Three-voice chorus, signed-feedback flanger, vibrato | 27/27 | 16,512 | 16,384 B float history; 1,028 B read-only sine table separately; 12 linear or 24 cubic history reads at three voices |
| FX-07 | Cubic saturation, asymmetry, pre-emphasis and first-order ADAA | 24/24 | 120 | Fixed scalar channel/control state; bounded piecewise integral, no history allocation |
| FX-08 | Stereo resonant TPT filtering, morphing, envelope and LFO motion | 26/26 | 192 | Two two-state filters; default coefficient work every 16 frames |
| FX-09 | Eight-line FDN reverb with early reflections and diffusion | 23/23 | 83,352 | 62,160 B FDN, 16,384 B early history, 4,608 B all-passes plus controls |
| FX-10 | Overlapping pitched/reverse grains and captured freeze | 37/37 | 70,124 | 65,536 B PCM16 history, 4,100 B Hann table, fixed 12-grain pool and controls |

All six have exact PCM16 bypass tests, executed reset/segmentation/in-place and
algorithm-specific tests. Local address/undefined-behavior sanitizer passes use
`detect_leaks=0` because LeakSanitizer aborts under ptrace in this executor; this
is not a local leak-check pass. Read hosted receipts for their own setting.
Target image/ELF resources, descriptor checks and callback call-site audits must
come from the final pinned target workflow. No target timing, physical CPU load,
PSRAM measurement, sustainable duplex capacity or actual USB stream is inferred.

## Controlled comparisons

### FX-05: storage precision, contraction and a retained limit cycle

[Storage study](../../specimens/fx/FX-05-stereo-delay/evidence/native-study.json)
compares the same delay algorithm, controls, deadband, PCM I/O and deterministic
stereo input (`0x93217dab`), preset 2, 288,000 frames at 48 kHz, five trials, 64-frame
calls. PCM16 history is 131,072 B; float history is 262,144 B. The compact form saves
131,072 B, with maximum output difference 1 PCM code, RMS 0.4363676 code and
69.8227 dB signal-to-difference for this workload. That ratio is not analog/device
SNR and does not prove equality for every signal or control setting.

Nearest-rounded feedback history previously sustained three PCM codes after 120
native seconds at feedback 0.86 and maximum delay. The engine now truncates
persistent PCM16 history toward zero after clamping, while retaining nearest
rounding at output. The exact-silence gate passes without a relaxed tolerance.
Convex interpolation/damping/cross-feedback and gain≤0.86 provide contraction
before explicit state limiting; quantization still needed this separate test.

Observed native median cost was 1583 ns/64 stereo frames for PCM16 history versus
1292 ns for float, 22,500 observations each. Smaller storage was **not** faster on
this host. Neither result chooses the best S3 placement or demonstrates PSRAM.
At 48 kHz, a half-frame linear interpolator's 12 kHz gain was 0.707107; nearest kept
amplitude but quantized delay time. The choice includes sonic consequences.

### FX-06: interpolation quality and measured modulation

[Interpolation study](../../specimens/fx/FX-06-orbit-modulation/evidence/native-study.json)
uses a 480.5-frame static delay and continuous sine oracle, PCM amplitude 12000,
excluding the first 1000 frames. Linear versus cubic RMS error in PCM codes was
18.0793 versus 0.336425 at 1 kHz; 645.572 versus 71.7257 at 6 kHz; 2485.281 versus 985.281
at 12 kHz. Respective 12 kHz gains were 0.707107 and 0.883883. Cubic improves these
three cases but still attenuates high frequencies; it is not ideal resampling.

A separate matched-workload default three-voice test, 48,000 frames/five trials,
64-frame calls, seed `0x5fabac41`, observed median 3085 ns for linear and 4096 ns for
cubic, 3750 observations per mode. This is a cost/quality tradeoff, not a
matched-quality speedup. The numerical suite also measures actual 2 Hz sidebands:
±2 Hz amplitudes exceed 4908 PCM while the unrelated +7 Hz bin is 0.00331 PCM.
The ideal moving-sine error is bounded by interpolation curvature, not hidden
behind a claim of bit equality. No high-rate/bandlimited guarantee is made.

### FX-07: alias reduction includes attenuation and phase coloration

[ADAA study](../../specimens/fx/FX-07-adaa-saturator/evidence/study.json)
uses 48,000 coherent samples, cubic input peak 0.9 and identical static transfer,
without the full engine's tone/DC/mix stages. At 10 kHz the folded third appears
at 18 kHz. ADAA reduces that third relative to the fundamental by 12.2686 dB,
while attenuating the fundamental by 1.48218 dB. At 17 kHz the reduction is only
5.41988 dB and fundamental attenuation reaches 5.97706 dB. These are retained
limitations, not an alias-free or equal-response claim. The linearized path also
has a half-sample average/phase response; the parallel dry path matches that
average, while hard bypass remains exact and undelayed by the DSP.

The arithmetic optimization compares factored float integration with a direct
double antiderivative reference, rounded to float, at the same 4096-sample 10 kHz
input; 262,080 mono evaluations per trial, seven trials. Maximum difference is
5.96046e−8 against 5e−7. Native median cost is 1.6766 ns/mono evaluation versus
3.0409 ns for the direct reference. This excludes full-effect/USB costs and
uses the interior polynomial workload; it does not certify every saturation
crossing or an S3 speedup. Independent 100,000-pair quadrature tests cover crossings
and coincident inputs separately, with maximum error 1.13347e−7.

### FX-08: a bounded control-rate approximation

[Control-stride study](../../specimens/fx/FX-08-resonant-filter/evidence/study.json)
compares the same TPT filter and deterministic stereo multisine, updating controls
every 1 or 16 frames with the same physical-time smoothing constants. Static
outputs are bit-identical. A 0.35 Hz, one-octave, no-envelope sweep differs by
2.343106e−5 RMS full scale (0.768 PCM code), maximum 0.0001220703 (four codes).
The workload's limits are one code RMS/eight codes peak. This does not establish
equivalence for 8 Hz movement, large sweeps or envelope transients.

Seven 384,000-frame trials observed static native medians 98.864 versus
28.197 ns/stereo frame; slow-modulation medians 99.055 versus
26.634. Raw trials expose host scheduling outliers. Independent linear
validation covers 20 cutoff/Q combinations against long-double direct form and 72
analytic magnitude points: max absolute error 1.8731e−7, max relative magnitude
error 7.37697e−5. Large-signal corner stress deliberately hits the counted ±16
integrator guard (311,164 events in the current local receipt); linear gates hit
none. The soft output ceiling and guard are explicit nonlinear behavior.

### FX-09: orthonormal feedback and measured numerical decay

[Native receipt](../../specimens/fx/FX-09-fdn-reverb/evidence/native-gcc-o2.txt)
checks the full impulse against an independent dense-double recurrence: max float
error 5.06639e−9 and 0 PCM-code difference. Zero diffusion still retains 516 frames
of left all-pass delay, giving the first fully wet return at 2009 frames. An
initial oracle incorrectly removed those delays; that failed record is retained.

A −5 to −25 dB reverse-integrated energy fit extrapolated to −60 dB measured 1.79729 s
for the undamped 1.8 s design. Damped room/hall presets measured 0.599688 and
1.55144 s. The late left/right correlation was −0.119458; over 40,000 of 43,200 late
samples were nonzero. This occupancy witness is not a standardized perceptual
echo-density score. Damping and window choices remain part of the method.

The normalized eight-line Hadamard mix is compared at the same 256 vectors against
a dense float matrix (maximum error 0 in this cohort; gate 2e−6). The butterfly
requires 24 adds/subtracts rather than 64 signed accumulations. Observed host times
were 10.3919 versus 71.7413 ns/transform over 200,000 transforms each. This kernel
comparison does not predict whole-reverb target cost. A separately executed
complex-matrix frequency oracle in the independent review adds 72 phase/magnitude
points, maximum complex error 4.43296e−7; it does not exercise physical hardware.

### FX-10: precise trajectories and explicit resampling limits

[Native receipt](../../specimens/fx/FX-10-granular-cloud/evidence/native-gcc-o2.txt)
and [retained negative](../../specimens/fx/FX-10-granular-cloud/evidence/negative-absolute-float-position.txt)
show a real repair: absolute float cursors accumulated error, reaching 4096 PCM
codes peak and 940.943 codes RMS at 1.97123x. Integer ring index plus Q25 fraction
and step now exactly represent each admitted float rate. Eight independent
non-dyadic forward/reverse cases, 200,000 frames each, 80 ms grains, 5 births/s,
150 ms lookback and zero spreads have at most 1 PCM code error (RMS 0.0155–0.0211).
No tolerance was loosened; all expected reads stayed within recorded history.

At 1.5x playback of a 997 Hz sine with a parabolic envelope, linear interpolation
error against the originating continuous signal was 14.7657 PCM RMS versus 452.010
for nearest. The comparison holds schedule/position/source constant, but output
quality differs. Linear interpolation is not bandlimited pitch shifting; higher
rates and discontinuous/reversed material can alias. The fixed 12-grain bound,
complete-trajectory head/tail admission and fade-cleared freeze transitions are
reviewed separately. Stereo history is 65,536 B; an equal-length float history
would need 131,072 B (storage derivation, not a PSRAM speed experiment).

## Negative outcomes and evidence boundaries

Keep the delay limit-cycle, granular cursor defect, earlier incorrect reverb
oracle and local LeakSanitizer abort records. Silent-tail review also found
subnormal audio/control states; explicit 1e−20 clearing and literal-subnormal
input checks now prevent persistence. Values changed far below PCM16 resolution,
with full numerical regressions rerun.

A first target ELF passed compilation/descriptors but did not actually call the
intended lifecycle wrappers. Its [linked-call-site receipt](evidence/first-target-linkage-REJECTED.json)
is **FAIL/REJECTED**, source `8781379d344a8a83aba5bb6d73c58aa3c59804de`, run
`46105802011`. Explicit callback renaming and a real call-site audit supersede
that approach. Do not promote the rejected artifact or a link-success message
into lifecycle correctness. Final target gates are owned by the exact CI receipt,
not this native comparison. Physical streaming remains NOT-RUN for all six.

## Reproduction and next physical questions

From repository root, using a new output directory:

```sh
python3 tools/fx_population/run_native.py --compiler g++ --flags=-O2 --audio --out /tmp/fx-population-reproduce
```

Individual `tests.cpp` and, where present, `study.cpp` compile with C++17 plus the
standard library. FX-05/06 study accepts an optional raw-timing CSV destination;
FX-07/08 study emits seven-trial JSON on stdout. FX-09/10 studies are in their
numerical executables. Per-specimen READMEs provide exact commands and original
receipts; the independent review embeds the separate cursor and frequency-domain
oracle. Hosted sanitizer configuration must be read, not inferred from local runs.

After exclusive board access and separate physical authorization, priority is
48 kHz UAC2 duplex continuity, descriptor/clock admission, actual callback tails
under each default/maximum-cost preset, heap/largest-block headroom, loopback and
end-to-end latency, restart/underflow/overflow/suspend/reconnect, and long silence
then signal return. Measure one-board behavior first. No target clock-count,
CPU percentage, audio capacity, PSRAM or wireless claim is supplied here.
