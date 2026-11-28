# Retained failures and limitations

Later passing results do not erase rejected configurations.

| Finding | Rejected behavior / scope | Repair and gate |
|---|---|---|
| FX-05 compact feedback rounding | Nearest rounding left a persistent three-PCM-count state after 120 seconds at high feedback | Compact history writes truncate toward zero; output still uses nearest/ties-away rounding. Exact-silence regression and independent low-level recurrence probe pass; changed quantization included in float-history comparison. |
| FX-10 absolute float grain cursor | Non-dyadic increments near large ring coordinates accumulated trajectory error; independent cases reached 4,096 PCM codes | Separate integer address and Q25 fractional phase/rate. Eight forward/reverse source-time cases now remain within one PCM code. Negative/fixed evidence retained. |
| Subnormal silent/control tails | Recursive/control state persisted below normal float range after output was inaudible; an FX-07 host probe found extra native work, not target time | Explicit tiny-state flushing and zero-target floors at `1e-20` with direct stopped-stream/control regressions across the population. |
| Initial target lifecycle linkage | At `8781379d344a8a83aba5bb6d73c58aa3c59804de` some images built and descriptors passed, but wrap flags did not reach the executable and close-hook capitalization was wrong. Actual USB calls bypassed application state; firmware would return silence | Public hooks/private component renaming plus actual call-site gates. [Rejected compiled receipt](evidence/first-target-linkage-REJECTED.json). No initial image is accepted as effects firmware. |
| Initial owner-archive layout | Pre-delivery review of `b329af327e3d505864586b0a8a99b5d8a015707a` found relocated source/research paths and Git-only identity would break batch reproduction and relative links after extraction | Preserve the repository layout, verify a complete source manifest without Git, test ancestor-repository isolation, and bind packaged ELF/configuration/disassembly/source hashes to their receipts. |
| FX-07/08 Xtensa type deduction | Pinned Xtensa `int32_t` is `long`; mixed `std::min(int,int32_t)` failed compilation | Explicit typed min/max, identical rounding/saturation, native and target reruns. |
| Initial FX-06 source snapshot | Header referenced its sine table before the table was in the published tree | Full independent directory is packaged/built; no untracked generated asset required. |
| FX-09 initial oracle | Reference omitted pure delays of zero-coefficient all-pass stages | Correct 516/636-frame diffusion delays; 2,009-frame first onset and dense-double impulse comparison verified. Original failed receipt retained. |
| Local LeakSanitizer | Executor ptrace prevented LSan teardown; executed test bodies were not an LSan pass | Local ASan/UBSan disables only leaks; hosted Clang must finish with leak detection enabled. |

## Remaining quality trade-offs

Linear fractional delay droops at high frequencies; cubic interpolation reduces droop at more work and is still not ideal bandlimited delay. First-order ADAA reduces a measured alias component while changing high-frequency gain and introducing half-sample averaging. Granular pitch-up is not bandlimited resampling; capture-freeze cannot invent sound from a silent initial window. Filter guard interventions at pathological valid settings are counted and are not an unchanged linear transfer function.

PSRAM access, S3 processing time, native USB continuity and Windows latency remain unmeasured. Component scheduling/lifecycle under actual USB load remains a physical integration gate even after all local queue and native engine tests pass.
