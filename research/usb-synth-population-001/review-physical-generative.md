# Independent synthesis and evidence-tool review

Reviewer: physical/generative implementation specialist, independently reviewing
the conventional specialist's SYN-01A/SYN-01B source. No conventional specimen
file was edited by this reviewer. Date: 2026-11-28. Native Linux/x86-64,
Debian GCC 14.2.0, C11 `-O2`; no fast-math. Physical work and listening: NOT-RUN.

## Source identities

The original implementation is commit
[`5b8b597a80c16201a75323435fab31574140ca9d`](https://github.com/techrote/USBaudio-ESP32S3/commit/5b8b597a80c16201a75323435fab31574140ca9d).
The repaired review snapshot was still in the shared working tree at review;
the integration owner assigns its eventual commit. Exact content identities:

| File | Original SHA-256 | Repaired snapshot SHA-256 |
| --- | --- | --- |
| `specimens/synth/SYN-01A-subtractive/synth.c` | `edc3f240a16a4f46aebfdaee15a708fea5d44a74ffde9a6ddd1395c3c1625f75` | `a4360e09109ade5e67c5df2b9341f90c8c8a09301dde948c86159f3c18f3f72f` |
| `specimens/synth/SYN-01B-wavetable/synth.c` | `8b72423d27c7edbe744f912b3671ff07e891ad0ae9ba39154742257ae142b95a` | `934ad80700caf81126e5d3aa0639ca660300babcf61591fa3364c1656a4cc252` |

Repaired test source identities: SYN-01A
`e05b35639fe3b478bd1d250629d938986785d98dac239fffb9380cdb86df6458`;
SYN-01B
`57cc3de1a6e7d4ea12c1229cc08908b04b31fa2d883d8516a3aec9701138d175`.
Tests were not present in the first implementation commit. Later source changes
require their own qualification receipt; these hashes identify this review.

## Finding: recursive replacement-tail accumulation

**Original result: reproduced defect. Repaired result: independent replay PASS.**

Both original engines saved `last_l/r` after adding the previous replacement
tail. A new note captured that mixed value as its next tail. The first fade
sample had weight one, so retriggering once per sample never reduced the old
tail before adding another new sample. The output soft knee bounded the final
PCM while hiding growing internal voice state. This is a numerical/event-flood
and musical-continuity defect; it is not evidence of an unbounded USB sample.

Independent probe: initialize seed 1, select preset 0 for SYN-01A or preset 3
for SYN-01B, call note-on(60,127) and render exactly one stereo frame repeatedly.
Record internal `state.voice[0].last_l` before the output knee.

| Instrument | Events | Original internal last-L | Repaired internal last-L |
| --- | ---: | ---: | ---: |
| SYN-01A | 10,000 | 0.000539216 | 0.0000000539209 |
| SYN-01A | 100,000 | 0.00539767 | 0.0000000539209 |
| SYN-01A | 1,000,000 | 0.0532278 | 0.0000000539209 |
| SYN-01B | 10,000 | 0.139181 | 0.00117343 |
| SYN-01B | 100,000 | 0.129702 | 0.00117343 |
| SYN-01B | 1,000,000 | 1.92352 | 0.00117343 |

The original SYN-01B maximum absolute internal last-L was **3.28499** over this
million-event sequence; its last output sample was **0.773248**, demonstrating
why checking only limited output missed the defect. The repaired maximum was
**0.00117343**. The conventional owner replaced additive tails with a convex
channel crossfade. This preserves first-sample continuity and prevents the
recursive amplification. Freezing at the old sample under uninterrupted
one-frame retriggers is a bounded overload behavior, not a musical capacity
claim. The owner added million-event internal-state and normal-audio recovery
regressions; this reviewer separately reran the probe above.

Minimal reproducible probe, saved outside the repository as `/tmp/probe.c`:

```c
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "synth.c"
int main(int argc, char **argv) {
    float x[2], peak = 0;
    synth_init(1);
    synth_set_preset(argc > 1 ? (unsigned)atoi(argv[1]) : 0u);
    for (unsigned i = 0; i < 1000000u; ++i) {
        synth_note_on(60, 127);
        synth_render(x, 1);
        if (fabsf(state.voice[0].last_l) > peak)
            peak = fabsf(state.voice[0].last_l);
        if (i == 9999u || i == 99999u || i == 999999u)
            printf("%u output=%g internal=%g peak=%g\n",
                   i + 1u, x[0], state.voice[0].last_l, peak);
    }
    return 0;
}
```

Compile separately against each specimen, not both:

```sh
gcc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
  -I specimens/synth/SYN-01A-subtractive /tmp/probe.c -lm -o /tmp/probe-a
/tmp/probe-a 0
gcc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
  -I specimens/synth/SYN-01B-wavetable /tmp/probe.c -lm -o /tmp/probe-b
/tmp/probe-b 3
```

This internal-state probe intentionally includes one engine translation unit;
it is a review diagnostic, not a required public instrument ABI.

## Finding: panic did not stop future demonstration events

**Original result: source-confirmed defect. Repaired result: executed PASS.**

Original `synth_panic` cleared current voices but `synth_demo_render` continued
to invoke the scheduler unconditionally. Thus later grid boundaries could
start new notes. Existing panic tests used `synth_render`, so they did not
exercise the scheduler. This review initially identified that path by source
inspection; it does not claim a separately saved original panic waveform.

The conventional owner added `demo_running`, enabled explicitly by demo reset,
and disabled it on panic/all-notes-off. The independent repaired probe called
`synth_demo_reset(1)`, rendered one frame, panicked, then rendered **40,000** more
demo frames individually. Both channels remained exactly zero for both
specimens. This crosses more than two note-event boundaries in each engine.
The owner's regression covers an additional 38,800 post-panic frames per
preset. Scheduler modulo/division was also moved out of the per-sample path.

## Application of the review to the physical/generative pair

SYN-03B/SYN-04A originally stored their pre-tail mono output, so they did not
share the recursive-addition defect. Inspection did find that a stolen mono
tail was repanned using the replacement note's new channel placement. Their
owner changed this to convex stereo replacement crossfades preserving old
channel placement. Their exact receipt identities live under each specimen's
`evidence/native-qualification.json`.

Executed native optimized and ASan/UBSan checks include **one million
single-frame retriggers per engine**, periodically interspersed with note-off,
followed by all-notes-off drain. String Field completed 57 grouped checks,
observed peak **0.156968132**, writable native state **49,784 bytes**. Seed Choir
completed 62 grouped checks, observed peak **0.0748881027**, writable native state
**1,232 bytes**. The channel bounds are respectively 0.36 and 0.321, with the
latter including a small float-rotation margin. Neither uses an output limiter.

LeakSanitizer's separate leak gate failed to execute under ptrace and is retained
as NOT-RUN. Address and undefined-behavior sanitizers executed with
`ASAN_OPTIONS=detect_leaks=0`. No target timing or physical USB result follows
from these native tests.

## Evidence-tool audit and interpretation notes

The root-owned scripts were inspected without editing them. The following
issues were reported to the integration owner for closure:

- `make_audition.py` originally included an existing `SHA256SUMS` in the next
  checksum scan, then overwrote it. Reusing an output directory would therefore
  create an invalid self-hash. Exclude the generated checksum index or require
  a new empty output directory.
- `target_receipt.py` had the corresponding rerun risk for existing
  `receipt.json` and `SHA256SUMS` before overwriting those files.
- `run_native.py` originally wrote its receipt only after the whole run passed.
  A failed rerun in a prior successful directory could leave a stale PASS
  receipt. Use new output directories, fail on reuse, or write current
  RUNNING/FAILED status before work.
- Native benchmark rows already include `requested_notes`, `active_start` and
  `active_end`; interpretation must use all three. Requests above a specimen's
  voice limit exercise stealing, and decaying instruments can finish voices
  during timing. Different block sizes over 256 blocks cover different musical
  durations. These rows cannot establish a matched-quality ranking or S3
  capacity. Clock-observer overhead was disclosed but not yet independently
  calibrated at the inspected snapshot.

The Python audio analysis correctly distinguishes Welch spectral descriptors
from aliasing/THD tests and identifies the files as native/offline PCM. It
independently decodes sample format, sample count, levels, DC and clipping and
checks audio hashes. It does not make a listening or physical-capture claim.
Packaging and provenance fixes must be verified against the final source; this
review is not an assertion that a later workflow completed.

## Follow-up tool closure and observer calibration

After the integration owner's repairs, this reviewer executed a packaging-only
fixture twice into the same audition output directory. Both runs produced ten
valid listed hashes, excluded `SHA256SUMS` from its own contents and passed
independent SHA-256 verification. The six 48-frame zero WAVs were explicitly
labelled **TEST-FIXTURE-NOT-A-QUALIFICATION**, remained in a temporary directory,
and are not part of the audition population. Target packaging's analogous
exclusion of `receipt.json`/`SHA256SUMS` was verified in source, not by rebuilding
an ESP32 target in this child session.

A separate fixture seeded an output directory with an old PASS receipt, then
ran `run_native.py` with a deliberately nonexistent compiler. It exited 1 and
left current status **RUNNING**, replacing the old PASS. Thus it no longer
retained stale success. A final FAILED exception receipt was still to be added
by the integration owner at this reviewed snapshot.

At the integration owner's request this reviewer added the native runner's
`calibration` command, then returned exclusive file ownership. It measures
three trials of 10,000 adjacent `CLOCK_MONOTONIC` call pairs after 256 warmups,
reports clock resolution and min/mean/median/p95/p99/max, and explicitly does
not subtract that observation from benchmark wall times. Native GCC 14.2 O2
execution observed 1 ns clock resolution, 21 ns median and 31 ns p99 in each
trial. Trial 1 included a **13,810 ns** scheduling outlier; retaining it is
intentional. This is empty-call observer calibration, not complete
instrumentation overhead or an S3 performance result.

The runner also retains requested and actual active-note counts, appends
rendered-frame count, musical duration and output peak, validates PCM outside
the timed interval, and uses the mean of the two central observations for an
even-sized median. An independent CSV audit executed **240** Seed Choir rows
(4 presets × 4 blocks × 5 requested-note counts × 3 trials), checking row
dimensions, active-voice bounds, percentile ordering, durations and the 0.321
sample bound. All passed. This validation does not make unlike decaying and
sustained instruments comparable by a single speed rank.

| Tool at follow-up inspection | SHA-256 |
| --- | --- |
| `tools/synth/native_runner.c` | `1a50868a789fa0debb6dfca3171575f8f8936a2b630ff4ac9fa283da2f78fb6e` |
| `tools/synth/make_audition.py` | `bbe5b0443bdedddae2246eb14c8c233079b6ebb8e7db7b23245aee5d5faca5b8` |
| `tools/synth/target_receipt.py` | `a40f0d64935ccdb0dea7115481a2014a8cb8a447bad5464071a339db35e57b31` |
| `tools/synth/run_native.py` | `5951996cfdfda0fb362a0f29eeb93da8498be4733ad82616974e2c2b541a1819` |
