# Algorithmic specialist review and qualification

**Reviewer:** algorithmic implementation specialist in USB-SYNTH-POPULATION-001.
**Date:** 2026-11-28. **Disposition:** Draft/HOLD.

This reviewer authored SYN-02A and SYN-03A and then independently inspected the
orchestrator's USB adapter. The adapter findings below were repaired by this
reviewer after explicit delegation. Engine tests are implementation-owned
qualification, not independent review of the reviewer's own code. The
conventional specialist separately reviews the two engines. The orchestrator
owns final source/build identities and overall acceptance.

## Executed scope

| Executed suite | Result | Evidence boundary |
| --- | --- | --- |
| Phase Garden analytical and musical suite | 55/55 PASS | GCC native; includes independent double sine, Bessel-series PM, complete-engine tuning and envelope checks |
| Modal Glass analytical and musical suite | 64/64 PASS | GCC native; independent analytic damped sine and T60, note lifecycle, deterministic musical replay |
| Modal hidden-state safety | 3/3 PASS | Inspects actual mode and stored-tail state; cannot be masked by output limiter |
| Actual adapter control-flow fixture | 39/39 PASS over 55 producer iterations | Executes production `main.c` loops with deterministic external API/synthesis stubs |
| PCM transition helper | 7/7 PASS | Analytic ramps, mid-ramp retargeting, 100,000 command retargets and exact endpoints |
| Address/undefined behavior sanitizers | PASS for Phase Garden suite, adapter fixture, transition suite and final modal state suite | Leak detection disabled locally after ptrace-related LeakSanitizer failure; hosted final-source matrix remains authoritative |

Native compiler: GCC 14.2.0 on Linux x86-64. Ordinary tests used C11, `-O2`,
`-Wall -Wextra -Wpedantic -Werror -ffp-contract=off`. Sanitizer builds used `-O1 -g
-fsanitize=address,undefined -fno-omit-frame-pointer` and
`ASAN_OPTIONS=detect_leaks=0`. LeakSanitizer's initial execution failed at process
exit with its documented ptrace incompatibility; that gate is **NOT-RUN locally**.

There was no subjective listening, connected-board access, target execution,
USB enumeration, on-wire descriptor capture, physical latency measurement or
S3 performance measurement. Hardware and real-time admission remain **NOT-RUN**.
The fixture's clock costs are deliberately synthetic values used to check timing
scope accounting; they are not benchmark results.

## Adapter findings and repairs

| Finding | Repair and executed witness |
| --- | --- |
| Demo-to-live note handling panicked the demo immediately, creating an un-ramped handover | Four-millisecond fade to zero before engine reset; original note remains queued and is replayed in order under fade-in. Fixture verifies note-on and following note-off survive. |
| Program change could be followed by a note rendered in the old preset and then erased by delayed preset reset | Queue draining pauses during preset handover. Fixture checks the note is delivered only after the requested preset is installed and remains active. |
| Resetting fade-out to full scale during an unfinished fade-in could jump amplitude | A small PCM-only ramp helper retargets from its actual current gain. Analytic and dense-retarget tests verify continuity and bounded output. |
| Panic could wait behind a pending transition or full control queue | MIDI panic is out of band through the existing atomic panic serial. Fixture verifies pending note-ons are discarded and a 70-message burst causes six recorded overflows and no stuck voice. |
| MIDI packets could be read before a stream change but tagged with the new generation afterward | Snapshot epoch before the external read, reject a changed generation, and tag the packet with that snapshot. Queue generation filtering remains in the actual consumer. |
| Fresh-generation MIDI events could be discarded as stale if restart occurred after the DSP snapshot | Re-check epoch after active observation and before discarding a mismatched event. An actual-loop scheduling hook injects the race and verifies the note remains queued and is delivered once after restart. |
| Resume selection was not cleared by unmount/close | Clear it on mount, unmount and audio alternate closure. Fixture verifies a late resume cannot revive an unmounted stream. |
| `next_stream` publishes inactive, then epoch, then active; the DSP could initialize the new epoch while temporarily inactive, then panic/disarm its demo permanently | Initialize only after observing active and track explicit stream readiness. Fixture exercises a new inactive epoch, later activation, close/reopen and suspend/resume. |
| Render-only timing omitted note creation, parameter work, conversion and preset/demo initialization | Retain isolated render counters and add separate event, complete-producer, transition and lifecycle maxima. Fixture uses an expensive synthetic note event to verify a producer deadline count without mislabeling isolated render cost. |

Capture start/reopen/resume now explicitly restarts the selected deterministic
demo and default preset cycling. The first MIDI note hands over to live mode;
panic remains silent until a demo request or capture lifecycle restart. The
fixture asserts this behavior after both reopen and resume.

A negative-control run deliberately removed only the fresh-event epoch guard.
The same 39-check fixture then failed two assertions: the fresh note was no
longer queued, and it was never delivered after restart. Restoring the guard
returned all 39 checks to PASS. This was a temporary local intervention, not a
change to the delivered source.

The actual producer fixture includes `main.c` under `SYNTH_ADAPTER_TEST`; only
external APIs and the instrument output are stubs. Test-only loop-boundary hooks
provide deterministic scheduling while task-local state persists across all
iterations. It uses the production event parser, ring operations, epoch logic,
transition helper and producer code. It also checks full-queue pacing does not
advance synthesis time or discard a rendered block. This is stronger than a
second model of the state machine, but it does **not** emulate USB ISR timing,
hardware FIFOs, FreeRTOS preemption, board flash or Windows admission.

The packet ring's one-producer/one-consumer ownership and acquire/release
publication were inspected. The endpoint descriptor layout is coherent on
source inspection. A final independent TinyUSB source review also found that
task-side startup FIFO priming could race the ISR writer: the pinned stack arms
the initial IN transfer before calling the interface callback. The orchestrator
removed that task-side write, leaving one FIFO writer. TinyUSB can consequently
submit startup zero-length packets before PCM becomes available. Exact on-wire
startup and Windows admission remain physical gates; no fixed packet count is
promised. Actual linked descriptor tests and target builds belong to
the orchestrator's final qualification; this review does not substitute for them.

## Engine findings retained

Cross-review identified additive displaced-output tails as a possible source of
recursive state growth during dense retriggers. Both Phase Garden and Modal
Glass now use convex old/new blends for stealing and preset handover. Their
regressions run 100,000 dense retriggers and 10,000 per-sample preset changes with
limits below the final output clamp. Modal's additional state test directly
checks mode amplitudes and stored tails, not just PCM output.

Panic initially cleared voices without preventing future demonstration events.
Both engines now explicitly disarm the demo; `synth_demo_reset` is the only
operation that rearms it. Tests render across four whole event intervals after
panic and require exact silence before explicit rearm.

The modal engine originally retired whole objects but allowed fast-decaying
high modes to become subnormal while a lower mode still rang. The actual
pre-fix state test observed **4,522 subnormal real/imaginary state values** across
1,000 blocks of 512 frames from a held low glass note. Per-mode cleanup below
1e-18 energy at the existing 256-sample control interval reduced the same count
to **zero**, with the 64-check analytical suite still passing. The failed
predecessor observation is retained here rather than hidden by the later PASS.

## Computational comparisons

Phase Garden retains 256-, 1024- and 4096-entry lookup variants plus a `sinf`
alternative. Its comparison script invokes the actual engine kernel on the same
phase vectors, records error against analytic double sine, nine timing trials,
compiler/options and source hashes. The 256-entry table **fails** the chosen
5e-6 maximum-error gate; it remains an explicit lower-memory alternative.
The default 1024-entry kernel's analytical suite measured 4.742e-6 maximum
error. Controlled two-operator PM carrier and first upper sideband amplitudes
agree with an independent Bessel series. These checks do not establish
alias-free evolving four-operator patches.

Modal's separate 64-mode AoS/SoA comparison retains equal coefficient/state
initialization and accumulation order. It produced zero output difference in
48,000 frames and records nine alternating-order native timing trials. The
benchmark excludes stereo voice management, note creation and USB. No S3 SIMD,
speedup or sustainable polyphony is claimed from it.

Small reproducible raw comparison receipts are in each specimen's
`evidence/native-comparison.json`; the corresponding `tests/compare.py` scripts
regenerate them. Large reference audio and final firmware artifacts are owned
by the mission collection and hosted qualification.

## Reproduction

Normal engine tests link the selected engine and `tests/test_synth.c` separately.
Modal's white-box state test includes the real source and must be compiled alone:

```sh
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  specimens/synth/SYN-03A-modal-glass/tests/test_state.c -lm -o /tmp/modal-state
/tmp/modal-state
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror \
  support/synth-uac2/tests/test_transition.c -lm -o /tmp/pcm-transition
/tmp/pcm-transition
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  -Itests/synth/adapter-stubs support/synth-uac2/tests/test_main.c \
  support/synth-uac2/audio_queue.c support/synth-uac2/control.c -lm \
  -o /tmp/adapter-runtime
/tmp/adapter-runtime
```

Each executable emits a machine-readable JSON result and exits nonzero on a
failed assertion. Source SHA-256 identities are in
[`review-algorithmic-source-hashes.json`](review-algorithmic-source-hashes.json).
The hashes bind this review snapshot; later source edits require a fresh review
or a narrower statement of coverage.

## Remaining gates

Final-source target builds and hosted native matrix must run after these fixes.
Physical UAC-only capture should precede composite MIDI admission. Evaluate
complete producer cost, event bursts, long captures, stream lifecycle, actual
buffer occupancy, on-wire packet sizes, deadlines and recovery on the identified
SuperMini. First-event latency includes the software queue and the intentional
four-millisecond transition; it is not zero. A panic cannot retroactively remove
audio already submitted to controller/host buffers. Exact suspend/resume and
on-wire FIFO behavior remain physical gates. No merge or hardware action is
authorized by this review.

## Population claim and provenance audit

Read-only inspection of all six README/test pairs found explicit offline/native
versus target versus physical boundaries. Table interpolation and polyBLEP
comparisons state their numerical metric rather than claiming universal alias
removal; String Field reports finite pitch measurements rather than universal
perfect tuning; Seed Choir distinguishes its spectral search-grid resolution
from zero mathematical error. Capacity figures are configured state limits,
not embedded performance claims. All listening/physical claims remain NOT-RUN.

Two conventional README passages incorrectly referred to a repository license.
They now say that the implementations are original and no repository-wide
license is asserted. No new license was introduced. Current source inspection
finds no SPDX declaration or original-adapter MIT grant; the remaining MIT
mention attributes upstream TinyUSB descriptor macros, whose dependency rights
remain separate. The physical/generative READMEs already state that no top-level
license is supplied.
