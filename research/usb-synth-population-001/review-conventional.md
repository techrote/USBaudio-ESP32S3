# Conventional specialist — independent review

**Disposition: corrected native implementation accepted for Draft/HOLD integration.**
This review covers Phase Garden (SYN-02A), Modal Glass (SYN-03A), the small USB
control decoder and compiled-descriptor validation. It is independent of the
algorithmic implementation author. It does not qualify physical USB operation,
Windows admission, on-board deadlines, subjective listening or merge readiness.

## Source and method

The original published engine baseline was
[`5b8b597a80c16201a75323435fab31574140ca9d`](https://github.com/techrote/USBaudio-ESP32S3/commit/5b8b597a80c16201a75323435fab31574140ca9d).
The reviewer inspected the complete engines, public adapters, tests and README
claims, rebuilt both native suites, relayed lifecycle/transition concerns to the
author, then read and independently rebuilt the corrected sources. Final exact
content identities appear below because the integration commit is created later.

Each main suite was compiled with GCC 14.2.0, C11, `-O2 -Wall -Wextra -Wpedantic
-Werror -ffp-contract=off`, linking the specimen's `synth.c` and
`tests/test_synth.c` with `-lm`. The modal hidden-state test was compiled **alone**
from `tests/test_state.c`, which intentionally includes the actual engine source.
No connected board was inspected, reset or flashed.

## Executed results and engineering assessment

| Gate | Original observed result | Corrected independently executed result |
| --- | --- | --- |
| SYN-02A complete native suite | 51/51 PASS | 55/55 PASS |
| SYN-03A complete native suite | 60/60 PASS | 64/64 PASS |
| SYN-03A hidden mode/tail state | Not present in initial suite | 3/3 PASS; zero subnormal observations |

Phase Garden is a substantive six-voice/four-operator PM implementation with four
routing algorithms, original useful patch intentions, separate operator
envelopes, feedback, fixed-frequency operation and a deterministic performance.
The sine oracle is independently evaluated double-precision sine, and the
controlled sideband oracle uses a Bessel-series reference rather than a second
copy of the production PM recurrence. The full-engine tuning/lifecycle tests
cover behavior beyond the isolated oscillator. Corrected results retained
maximum sine error **4.7418756e-6**, carrier amplitude **0.511828661** and first
upper sideband amplitude **0.557933930** in the documented controlled PM case.
Its 5,020-byte native mutable state includes the lookup table.

Modal Glass is structurally distinct: four independently excited objects, each
with up to sixteen complex damped modes, material-specific mode distributions,
velocity/strike weighting, L1 amplitude normalization and mode-wise stereo
placement. Its recurrence is tested against analytic exponentially damped
sinusoids. Corrected results retained maximum absolute recurrence error
**0.000129963970**, worst two-second T60 error **0.00674772662 dB**, and 1,720-byte
native mutable state. The separate hidden-state test checks natural retirement
and pre-limiter amplitude/tail bounds under 100,000 retriggers.

Both documents accurately distinguish PM from instantaneous-frequency
integration, configured capacity from measured sustainable polyphony, and
native timing from S3 performance. No architecture-wide refactoring is needed.
One physical follow-up remains significant: modal note-on calculates up to
sixteen sets of transcendental coefficients. The complete producer deadline,
including event bursts, must be measured; kernel-only throughput cannot qualify
that cost. No audible quality judgment was claimed by this review.

## Findings, repairs and remaining limits

**Demo panic could reschedule notes.** The initial engines cleared voice state
without disabling the deterministic scheduler. Explicit demo-running state now
starts only through `synth_demo_reset`; panic disables it. The revised suites
render across four later scheduling intervals after panic, check exact silence,
and check explicit rearming. CC123 remains an ordinary musical release inside
the PM phrase; the firmware's received CC123 follows its separately documented
panic path. This distinction is deliberate and should remain documented.

**Additive replacement tails could accumulate.** The physical/generative
reviewer reproduced internal growth in SYN-01A/B under one-frame retriggers.
This review found the same additive held-output pattern in Phase Garden and
Modal Glass, including preset-transition tails, and handed the concern to their
author. Both now use complementary old/new weights. Read-through confirms a
convex blend instead of recursive addition. Added dense retrigger/preset tests
check pre-limiter bounds. The original test passes did not catch this defect and
are not retroactively treated as evidence that it was absent.

**Individual modal tails could become subnormal.** The algorithmic author
reported 4,522 subnormal component observations before repair: a fast-decaying
high mode survived because a lower mode kept the entire object active. The
corrected implementation clears tiny individual modes at the existing
256-sample retirement interval. This reviewer independently ran the new
hidden-state test: **3/3 PASS, zero subnormal observations**. The analytic
recurrence oracle and full-engine suite still pass. The reported pre-fix count
is author evidence; the zero count is this review's executed result.

Residual limits are explicit: no complete-instrument alias-free claim, no
on-target CPU/stack/USB continuity evidence, and no physical or subjective
listening. Configured capacities and native memory sizes are useful workload
inputs for subsequent physical qualification, not its result.

## USB control and descriptor audit

The control decoder was inspected for malformed cable/channel/status combinations,
unsupported packet types, out-of-range MIDI data, UAC entity/channel/request
matching, response truncation, little-endian conversion, fixed-clock writes and
master volume/mute bounds. No new control-decoder defect was found. Its fixed
four-byte input and fourteen-byte output contracts must remain respected by the
caller; this review does not replace TinyUSB callback/transfer validation.

The initial descriptor validator produced **17 false accepts** in deliberate
mutations of its real compiled descriptor bytes. These included changing the
UAC control interface to vendor class, incompatible AS format type, clearing PCM
support, corrupting the USB-streaming terminal type, clearing mandatory
configuration attributes, removing the class-specific isochronous endpoint,
zero device configurations, and invalid MIDI jack/header fields. These were
validator weaknesses, not observations of bad bytes in the actual firmware.

The orchestrator transferred checker ownership to this reviewer. The corrected
checker qualifies the two exact known profiles, including descriptor ordering,
interface class/subclass/protocol, entity/format and channel links, class-specific
endpoint presence/adjacency, MIDI Audio/Streaming lengths, jack types/IDs/pins and
endpoint associations. It checks ELF section/symbol bounds and ambiguous symbols.
Target evidence requires **e_machine 94**, ELF32 and a linked executable; host
objects retain a separate evidence label. Validation uses explicit exceptions,
so `python -O` cannot disable the qualification gates.

Executed post-repair checks:

- Valid compiled UAC/MIDI descriptors: **76/128 checks PASS** respectively.
- Both native compiled objects: **96 descriptor mutations rejected**, plus
  **8 malformed/mislabeled ELF cases rejected**.
- The same negative suite under `python -O`: **96 + 8 PASS**.
- Actual initial linked S3 target ELF: **76 descriptor checks PASS**; **41
  descriptor mutations and 3 malformed ELF cases rejected**.

Reproduction from repository root:

```sh
python3 tests/synth/test_descriptors.py \
  --uac-elf out/descriptor-native/descriptors.o \
  --midi-elf out/descriptor-native/descriptors-midi.o \
  --out out/descriptor-native/negative-review.json
python3 tests/synth/test_descriptors.py \
  --uac-elf out/initial-target/syn_01a.elf \
  --out out/initial-target/negative-review.json
```

Either profile may be supplied alone for a hosted target matrix. These tests
validate extraction and known-profile bytes. FIFO arithmetic is still DERIVED;
register allocation, enumeration, Windows admission and physical continuity
remain NOT-RUN. The strengthened validator is intentionally not an arbitrary
UAC/MIDI descriptor conformance checker.

## Final adapter lifecycle review

Read-only inspection of `support/synth-uac2/main.c`, `transition.h` and the SPSC
packet queue identified two further concrete concurrency risks. These were
source-reasoned findings, not observed physical board failures.

First, the producer could snapshot an old stream generation, then discard a
new-generation MIDI event as stale after a concurrent restart. The corrected
loop rechecks the epoch after observing active state and, when an event's epoch
differs, checks whether its own snapshot became obsolete before consuming the
event. A new event remains queued for the next initialized stream. The
orchestrator reports that the actual-main native fixture deterministically
injects restart plus a fresh note and passes the preservation/delivery check.

Second, both the SET_INTERFACE task callback and TX-complete ISR wrote the
TinyUSB audio FIFO. The pinned TinyUSB source schedules its initial zero-length
IN transfer before calling the task callback, and its FIFO write path has no
multi-writer protection. Task/ISR writes could therefore interleave during
startup. The task-side startup write was removed; the TX-complete ISR is now the
sole FIFO writer. This reviewer read the repaired source and the relevant
TinyUSB `audio_device.c` paths in the local reference at
`331c263400dd5ccf77264cab1fa6bbd9f374b44e` (read-only). Initial ZLP acceptance and
startup timing remain explicit physical follow-up gates.

The fade helper advances bounded 0/1 gain targets over 192 samples, supports
continuous retargeting and assigns its exact endpoint. Its caller resets or
switches engines only after fade completion, then fades in. No additional
serious lifecycle or standards issue remained from this bounded review after
the two repairs. The orchestrator reported **39/39 PASS** in its actual-main
native fixture after these changes; that is orchestrator-executed evidence,
not a second independently executed fixture run. The algorithmic author also
reported a deliberate negative control: removing only the mismatch-epoch guard
caused exactly the two expected fresh-event preservation/delivery failures.
No additional optional testing was performed after those risks were resolved.

## Exact reviewed content identities

| Repository path | SHA-256 after corrections |
| --- | --- |
| `specimens/synth/SYN-02A-phase-garden/synth.c` | `8a63824eb95468fad62e73707db9f528057b6b8673bd9d6571ba4804c6a41aa4` |
| `specimens/synth/SYN-02A-phase-garden/tests/test_synth.c` | `d85c90434f32f85806baae9651dcaea3b12fcb71d353a9014cd2b74a9a6153ac` |
| `specimens/synth/SYN-03A-modal-glass/synth.c` | `4fbbdfaa11d6e5cfc5ca9946cbc334ec699f0134d29aafe8a9279440678038b1` |
| `specimens/synth/SYN-03A-modal-glass/tests/test_synth.c` | `d46bbf88a864fcd26e3f99bde598f9447c1be05bf8c960329ee58db2838192fe` |
| `specimens/synth/SYN-03A-modal-glass/tests/test_state.c` | `89dc9e15175f593c8af853df7fb8b464d7ec7acbb4995ea86e6a96770a837500` |
| `support/synth-uac2/control.c` | `c9da45464496d55a9a1540d121caa4f3cf0a180b04977be07e851597040caf3a` |
| `support/synth-uac2/control.h` | `7e7f58d25ee4148f31ac23ed525464e643401343e5cdc4f7f83c66812614d51e` |
| `tools/synth/descriptor_check.py` | `a2d061ae65b1298d50f402477fabeea62f5a3951b61c23b5c9669ab56ff1258c` |
| `tests/synth/test_descriptors.py` | `965a87f87361eaff016087f4556f70057a99d3996f266cae58aae735bf38205a` |
| `support/synth-uac2/main.c` | `6d6dac8fcdbcde1a3094a44d85d8032b9d1204937625b5bf49c3ada72ac6a5ea` |
| `support/synth-uac2/transition.h` | `8314a2c203f1773b93ac2ef6830d4e83dbae1931c4015f9891050cf258acf7f8` |
