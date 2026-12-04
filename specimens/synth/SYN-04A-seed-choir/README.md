# SYN-04A — Seed Choir

A seeded cellular population drives an eight-grain stereo instrument, with
four original sound worlds and independent note control. This implements the
existing SYN-04 stochastic/generative family under
[mission #25](https://github.com/techrote/USBaudio-ESP32S3/issues/25) and
[lane #4](https://github.com/techrote/USBaudio-ESP32S3/issues/4).

**Disposition: Draft/HOLD.** Native DSP and numerical tests have executed.
Consult the population qualification receipt for target build, descriptor and
artifact status. Physical USB, S3 deadline capacity, Windows admission and
owner listening evaluation are **NOT-RUN** by this specimen work. No connected
board was inspected, reset or flashed.

## Musical behavior

| Preset | Population and synthesis |
| --- | --- |
| Pentatonic Dew | Rule-90 lattice, five-tone-like pitch vocabulary, clear short harmonic droplets |
| Cellular Choir | Rule-110 lattice, minor/modal scale, slow attack and overlapping detuned sustained grains |
| Dust Loom | Rule-30 lattice, fast rhythmic grid, inharmonic partials and coloured percussive breath |
| Orbital Crickets | Rule-150 lattice, upper-register beating grains, restrained density and long enough release to overlap |

These names describe the implemented settings and intended character, not an
assertion that someone listened. Demonstrations use an evolving 16-cell periodic
lattice. The current cell proposes a note, metrical accents admit low-density
anchors, and a bounded reflected pitch walk selects a scale degree. Eight
harmonic offsets evolve over 256 grid steps. Presets choose 4,000–12,000 sample
grids, grain envelopes, pitch sets, ratios and elementary rules. A seeded,
bounded disturbance prevents an absorbing empty lattice. This is not a stream
of unconstrained random full-scale events.

The event RNG and oscillator/noise RNGs are separate: rendering block size and
voice noise do not change the population's event decisions. Each grid point
can emit **at most two events**. A fixed eight-grain allocator bounds cost even
when the density is maximum. Old or quiet releasing grains are stolen with a
96-sample convex stereo crossfade preserving their old channel placement.
Repeated retriggers cannot recursively amplify a previous replacement tail.
The per-preset grid is sample-clocked with a countdown;
there is no wall clock, thread, allocation or per-sample 64-bit division.

Manual notes accept MIDI pitches **24–108** and velocity 1–127. Each creates a
pitched grain with the selected synthesis character. Note-off, velocity-zero
note-off, sustain pedal, stealing and panic are implemented. Choir-style
manual notes sustain until released; percussive presets naturally decay even
while held. Internally generated events have their own finite gate and are not
held indefinitely by the pedal. Invalid note ranges and MIDI values are
ignored. Preset changes clear grains and restart the seeded population.

| Control | Operation |
| --- | --- |
| CC 1 | Probability of bounded cellular disturbance and larger pitch-walk moves |
| CC 7 | Master amplitude, smoothed with a 20 ms one-pole time constant |
| CC 10 | Stereo spread for subsequently started grains |
| CC 16 | Root note `36 + (value mod 25)` |
| CC 17 | Event density; zero produces no new events |
| CC 64 | Sustain pedal for manual note-off |
| CC 71 | Envelope-time multiplier, 0.30–2.0, for subsequent grains |
| CC 74 | Bounded noise/tonal balance; deliberately changes the current texture |
| CC 120 | Immediate panic and disable future generation |
| CC 123 | Release all grains and disable future generation |

`synth_demo_reset(seed)` preserves the selected preset and restores reproducible
default controls. Call controls after that reset to customize a reproduction.
`synth_render` plays manual events only; `synth_demo_render` also advances the
population when enabled. After panic, neither call restarts it until an explicit
demo reset. Standard MIDI depends on the separate firmware profile; no
proprietary host utility is required for the autonomous demonstration.

## Independent synthesis and numerical bounds

Each grain has three float quadrature oscillators with independent frequency
ratios and seeded initial phase. Rotations use precomputed sine/cosine values;
each sample uses multiply/add operations. Radial normalization every 256
samples limits accumulated float drift. A one-pole coloured-noise process
supplies breath/excitation, mixed with bounded tonal partials. Envelopes have
explicit attack, decay, sustain and release states. Frequency setup and
envelope exponentials happen at note-on, not every audio sample.

Partials taper between 18 kHz and 21.6 kHz and are suppressed above that range.
This avoids admitting those nominal partials beyond Nyquist. It is not a claim
of perfectly alias-free transients: short envelopes and control changes still
have sidebands. Stereo placement is seeded and fixed during each grain.

Tonal weights sum to one, the noise mixture is convex, envelopes and velocity
are bounded by one, and each replacement is a convex channel crossfade. With
eight grains at gain 0.04, the nominal output bound is **0.32**; the test
allows **0.321** for recursive float roundoff. There is no nonlinear limiter
concealing unstable state. The native stress peak observed was **0.074888103**.
The default master gain is 0.82, leaving conservative headroom.

All source, presets, population rules and sequencing were implemented for this
repository. No third-party synthesis code, recorded sample, ROM data or factory
patches were copied. Elementary cellular update rules are expressed directly
as a three-neighbor truth table; the selected rule numbers are design settings,
not a claim that any rule guarantees a particular musical quality. The
repository currently supplies no top-level source license; this specimen does
not invent one. Transport dependency licensing is recorded separately.

## Memory and computational interpretation

Native x86-64 GCC 14.2 `sizeof` results:

| Item | Bytes |
| --- | ---: |
| One complete grain | 144 |
| Eight-grain mutable state and population | 1,232 |
| Read-only preset records, excluding string literal bytes | 288 |
| `synth_state_bytes()` (mutable state only) | 1,232 |

There are no wave tables, sample assets, delay buffers, PSRAM assumptions or
engine heap allocations. The caller owns the stereo PCM buffer. Target ABI and
linker-map sizes remain separate from these native measurements.

A maximum of eight grains, three oscillators per grain and two new events per
grid point bounds the algorithmic workload. Renormalization makes occasional
blocks more expensive than neighboring blocks; note-on includes six
trigonometric values, envelope setup and phase initialization. Measure tails
and simultaneous onsets under USB load. The configured eight grains are **not
a measured S3 capacity**. Useful target sweeps are 1/2/4/8 manual held grains,
each preset at density 0/24/83/127, 32/48/64/128-frame blocks and an active
standard-MIDI event burst if that profile is admitted. Record deadline misses,
queue watermarks, stack and internal heap as well as average CPU cost.

## Reproduce native tests

From this directory:

```sh
gcc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
  synth.c tests/test_synth.c -lm -o /tmp/seed-choir-tests
/tmp/seed-choir-tests

gcc -std=c11 -O1 -g -Wall -Wextra -Werror -pedantic \
  -fsanitize=address,undefined -fno-omit-frame-pointer \
  synth.c tests/test_synth.c -lm -o /tmp/seed-choir-sanitized
ASAN_OPTIONS=detect_leaks=0 /tmp/seed-choir-sanitized
```

Debian GCC 14.2.0 optimized and ASan/UBSan runs each completed **62 grouped
property checks PASS**. LeakSanitizer with `detect_leaks=1` failed because the
execution environment uses ptrace; its leak gate is **NOT-RUN**. The engine has
no heap allocation. Clang was not available locally; hosted compiler receipts
are separate. No fast-math was used.

Executed checks include manual lifecycle/pedal/velocity-zero release, boundary
inputs, bounded stealing, exact panic that prevents future events, all-notes-off,
per-preset seed reproduction and block-partition identity, different-seed
variation, zero-density exact silence, density response, event-budget bounds,
four 60-second evolving high-density runs, 120 seconds of eight held choir
grains, one million single-frame retriggers and subsequent release recovery.
The independent spectral oracle found the A4 fundamental at
**440.000 Hz** on a 0.01 Hz search grid and checked the second partial at its
intended 2.001 ratio against an off-partial control. This finite resolution is
not an assertion of zero mathematical tuning error.

For seed 1701, density 24 versus 127 over 40 native seconds:

| Preset | Sparse events | Dense events | Independent two-events/grid upper bound |
| --- | ---: | ---: | ---: |
| Pentatonic Dew | 37 | 173 | 642 |
| Cellular Choir | 21 | 109 | 322 |
| Dust Loom | 53 | 326 | 962 |
| Orbital Crickets | 33 | 159 | 482 |

These are event-count and correctness observations, not a subjective sound
ranking or a physical CPU benchmark.

## Firmware, auditions and physical evaluation

`firmware/` is an independently buildable project. With the pinned environment,
run `firmware/build.sh uac`; use `firmware/build.sh midi` explicitly for the
experimental composite variant. ESP-IDF **5.5.6** and TinyUSB **0.19.0~3** are
pinned. Root-owned USB/event adaptation does not dictate the grain state,
population, envelope, oscillator or preset implementation. The normal output
is locally generated 48 kHz stereo PCM16 through standard UAC capture. There
is no required playback input, radio, cluster, external converter or host synth.

The population audition collection contains per-preset deterministic native
WAVs with seed and source provenance. They are **offline reference audio**, not
physical USB recordings. After owner authorization and exclusive access to an
identified SuperMini, follow the population evaluator, keep a known recovery
image and capture all four patterns through an ordinary Windows recording
application. Test density zero/maximum, panic, notes, suspend/reconnect and
long continuity. MIDI admission and USB deadlines are separate physical gates.
Do not automatically flash, alter drivers/boot/eFuses/wiring or merge this work.
