# Independent review — FX-07, FX-08 and native evidence tooling

Reviewer: delay/modulation implementation specialist, who did not author FX-07 or FX-08.
Date: 28 November 2026. Scope: source inspection, independent native execution and evidence-method review. **Physical USB, S3 execution time and device audition: NOT-RUN.**

**Disposition:** no remaining blocking DSP finding in the reviewed source snapshots. The saturation and resonant-filter specimens are substantive, distinct implementations with meaningful independent oracles. Keep the population Draft/HOLD and require the orchestrator's exact-source target/descriptor/CI receipts and later owner physical qualification. This review is not a merge approval or a physical-device acceptance.

## Exact reviewed DSP snapshots and executed tests

| Specimen | DSP SHA-256 | Tests SHA-256 | Independently executed numerical checks |
|---|---|---|---|
| FX-07 | `158ed6b7d2210e0ae307db449cf0244e0798c304ac39d88d2809a682f08612ff` | `8b5600201ed294b8de55def05770e7f18665ef4194cf011c5fc3408d66cd0fcd` | 24/24 PASS |
| FX-08 | `ca6847e9ab6b34a464753321e693da167e2eda1012aea31491a7a862af545f14` | `16cd83a801f93f6815838471f32e7db257a2a01634fc4b406043fed5842af967` | 26/26 PASS |

The reviewer hashed each `dsp.hpp`, `tests.cpp` and `study.cpp` before and after compilation/execution and required equality. Study hashes were `a15b210e895abf564167daf585fcec5835bd07112fba4629e068ce8adb4f6a8f` (FX-07) and `10eaf79544a6f1299984251dc0a7bff211a7c0b1ae205fca0d546a153ce17ea5` (FX-08). Compiler: GCC 14.2.0, x86-64 Linux, flags `-std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off`. Both test processes returned zero.

The ordinary suites are directly reproducible from repository root:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  specimens/fx/FX-07-adaa-saturator/tests.cpp -o /tmp/fx07-cross-review
/tmp/fx07-cross-review
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  specimens/fx/FX-08-resonant-filter/tests.cpp -o /tmp/fx08-cross-review
/tmp/fx08-cross-review
```

An additional reviewer-authored native harness executed **7/7 checks**:

- FX-07 bypass preserved every PCM16 value, from -32768 through 32767, in each channel; the second channel traversed the codes in reverse order.
- FX-08 passed the same all-code bypass check.
- Each of the three FX-08 presets processed five seconds of stereo tones, left 997 Hz at amplitude 12000 PCM and right 1451 Hz at amplitude 10000 PCM, in 48-frame calls. All states remained finite and each preset reported **zero** integrator guard events. These are three separate checks.
- FX-07 accepted simultaneous NaN values in all floating control fields, reset, and processed one second of silence with finite state.
- FX-08 accepted simultaneous NaN values in all floating control fields, reset, and processed one second of silence with finite state.

These complement the author's stress tests; they do not replace the source suites or imply real-time target admission. The owner's native ASan/UBSan receipts were inspected, but this reviewer does not relabel those runs as independently executed sanitizers. Local LeakSanitizer is blocked by ptrace; hosted leak checking remains separate.

## FX-07 algorithm and audio review

The cubic shape is bounded and C1-continuous at ±1. Its stated antiderivative is continuous, and the factored interior divided difference equals the analytic integral average. The crossing implementation splits at both knots, avoiding cancellation near a nearly coincident knot pair. Constant positive/negative saturated pairs have explicit limits. The independent Simpson-quadrature oracle does not reuse this implementation's antiderivative expression and exercises 100000 pairs over the actual driven-input range.

The anti-alias claim is scoped correctly. For a peak-0.9, coherent 10 kHz sinusoid, the memoryless cubic's third harmonic folds to 18 kHz. The comparison normalizes that third-bin amplitude by each path's own fundamental, then reports approximately 12.27 dB reduction **alongside** approximately 1.48 dB fundamental attenuation. The seven-frequency study retains worse high-frequency results. This does not establish general alias freedom or matched frequency response. Tone/DC stages are excluded from this isolated nonlinear comparison, and that boundary is stated.

Bias subtraction, the DC blocker and the per-channel state arrangement were checked. Reset initializes the prior nonlinear input to the bias, preserving exact startup silence for asymmetric presets. Hard bypass is exact. The wet/dry path explicitly aligns the dry signal with the ADAA linearized half-sample average, so zero mix is intentionally not the same as bypass. Controls are bounded and smoothed; the algorithm mode crossfade is bounded. The DC state ceiling is documented and PCM saturation is explicit. No callback allocation, blocking I/O or unbounded scheduling was found.

**Resolved finding: persistent subnormal recursive state.** Before the repair, one impulse followed by three seconds of silence left six real channel-state values subnormal: low-input states around ±2.8026e-45 and DC/tone states around ±2.67648e-43. A separate host probe measured about 1511 ns per 48-frame call for freshly reset silence versus about 3423 ns after the impulse tail, approximately 2.26 times as long on that execution. This was a native host observation, not an S3 performance claim. The raw object-representation inspection also saw two Boolean words with subnormal-looking bit patterns; those were explicitly excluded from the DSP-state diagnosis.

The author added explicit zeroing below 1e-20 for recursive/control state and canonicalized tiny control inputs. The final suite includes a stopped-stream diagnostic and regressions for a three-second tail, controls approaching zero and literal `denorm_min()` input controls. Repeating the independent host probe after the repair found no subnormal channel state; fresh/tail timings were approximately 1655/1679 ns per 48-frame call in that execution. No CPU optimization guarantee is inferred from these unscheduled observations; the substantive result is that the unwanted persistent subnormal state is gone. Initial evidence is preserved under the specimen's `evidence/initial-before-target-and-tail-fixes/` directory.

## FX-08 algorithm and audio review

The solved trapezoidal SVF equations, `g=tan(pi*fc/fs)`, normalization and simultaneous low/band/high outputs were inspected. The independent direct-form long-double reference uses a different recurrence, and the analytic magnitude checks are derived from the bilinear response. The stated band normalization by `1/Q` is correct at centre frequency; low/high response retains resonance. Small-signal qualification deliberately avoids the nonlinear state ceiling and reports zero guard events.

The dynamic design performs actual cutoff motion: an unsigned phase accumulator drives stereo LFO phases and a shared attack/release envelope drives octave displacement. Audio states remain separate; the envelope is control coupling, not audio leakage. The cutoff/Q bounds keep coefficient construction finite. Control updates are tied to sample count, so callback segmentation does not change results. The independent normal-preset tone checks above found zero guard events. The extreme stress test's many counted ±16 state guard events are retained rather than mislabeled as unclipped linear stability.

The stride comparison is also scoped correctly. One-frame and sixteen-frame coefficient schedules are bit-identical at static controls. The stated slow-modulation experiment compares actual PCM outputs and tolerances rather than merely checking that both finish. It does not promise equality at arbitrary modulation rates, envelope transients or large cutoff excursions. Its native timing excludes USB transport and cannot establish S3 headroom.

**Resolved finding: envelope/control tails could become subnormal.** The SVF states already had a tiny-value floor, but the envelope and smoothed controls initially lacked it. The author applied the same explicit below-1e-20 floor, canonicalized literal tiny input controls, and added a twelve-second silent-tail/control regression. The final 26-check suite passes. This repair changes values far below PCM16 resolution and retains the previous independent response/spectral gates.

No new blocking numerical issue was found in the final bounded engine interface. Directly constructing arbitrary invalid public `Coefficients` is outside the qualified path; the engine constructs them through the bounded `make()` function. Control setters and reset still require serialized ownership, as documented. The high-Q guard and output soft ceiling remain audible nonlinearities under extreme drive, not a transparent guarantee for all input levels.

## Native evidence and audition tooling review

Reviewed `tools/fx_population/render.cpp`, `run_native.py`, `audit_audio.py` and the deterministic stimulus generator. At inspection, their principal source hashes were:

| File | SHA-256 |
|---|---|
| `render.cpp` | `57205b56c22a359b355e98447484248bcd7f41d8cf4d37db18f9d543955b906c` |
| `run_native.py` | `3385f83755d5e127169e878cfc8dd465e231b6a845a48af64733000f573cb047` |
| `audit_audio.py` | `b862624426da61ede43844003a74e234fd8aa48280eaeb56d332662ae5ba483c` |

The renderer loads stereo 48 kHz PCM16, invokes the selected real engine and writes stereo PCM16 WAV. Preset bounds are checked. The generated material is original mathematical synthesis; the 16-second demonstration has eight active seconds followed by eight seconds of exact silence. The auditor verifies matching shape, nonidentity, nontrivial output, distinct presets, exact bypass and reset silence. Its active/tail split matches that source convention. Peak/RMS/clipping-count results are objective sample properties, not independent subjective listening. Algorithm-specific correctness comes from the separate numerical suites.

Benchmark timers surround `process()`, with the first complete repetition excluded from saved timings. File writes and input generation are outside those timed intervals, but still affect host scheduling/cache state; the results correctly retain a host-only scope and include timer overhead. No target timing or USB capture is claimed. The benchmark uses 48-frame calls for the current generated stimuli, whose frame counts are divisible by 48. Using arbitrary new inputs with a shorter last block would require separating that row before describing every sample as a 48-frame block.

**Resolved evidence-integrity finding: stale or premature PASS receipts.** Initially, an early failure in a reused output directory could leave an older PASS receipt, and the native receipt marked PASS before the audio audit finished. The orchestrator changed the collector to require an empty output directory, write a current-source IN-PROGRESS receipt at startup, persist partial state, write FAIL on exceptions, and record audition audit status separately before final PASS.

The reviewer executed the failure paths after that repair: an intentionally invalid compiler flag produced a nonzero process exit and a current-source **FAIL** receipt containing the unfinished specimen with audition **NOT-RUN**. A second invocation with the same nonempty output directory was rejected and preserved the failed receipt. Both integrity checks passed. Successful final collection and artifact hashes remain the orchestrator's independent closure responsibility.

## Qualification boundary

The reviewed population code is appropriate for further exact-source build and physical evaluation. Firmware device admission, stack/heap headroom, duplex clocks, stream lifecycle on actual Windows endpoints, sustained S3 execution, audible USB captures and latency remain unmeasured by this reviewer. The tests and computational examples support the claimed DSP transformations; they do not turn a provisional transport into a physically accepted peripheral.
