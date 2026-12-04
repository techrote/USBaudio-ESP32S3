# SYN-03B — String Field

Six independent plucked-string feedback loops, five original presets and a
deterministic stereo performance. This is the physical-modelling variant of
the existing SYN-03 family, under [mission #25](https://github.com/techrote/USBaudio-ESP32S3/issues/25)
and [lane #4](https://github.com/techrote/USBaudio-ESP32S3/issues/4).

**Disposition: Draft/HOLD.** Native synthesis and numerical tests have executed.
Target firmware, descriptor and artifact results are reported separately in the
population qualification receipt. Physical USB operation, on-board timing,
Windows capture and owner listening evaluation are **NOT-RUN** by this specimen
work. The connected boards were not inspected, reset or flashed.

## Sound and performance

| Preset | Character | Physical choices |
| --- | --- | --- |
| Nylon Courtyard | Rounded plucked chords and arpeggios | Stronger loop damping, middle pick position, warm body weighting |
| Steel Constellation | Bright upper-register string patterns | Less damping, noisier near-bridge pick, long feedback decay |
| Muted Cedar | Short woody plucks | Fast passive decay and note release, soft body weighting |
| Glass Wire | Clear, thin harmonic plucks | Near-bridge excitation, low noise, relatively weak damping |
| Low Harp | Sustained bass and open arpeggios | Low register, longer decay and note release, warmer body weighting |

The preset names describe intended synthesis behavior. No subjective listening
claim is made. Demonstrations use a 16-second, eight-bar harmonic cycle at
120 BPM, with bass anchors, different picking densities and velocity accents.
Preset changes restart this phrase and clear old strings. `synth_demo_reset(seed)`
preserves the selected preset; its output is sample-identical across different
render block partitions in the same native build.

Manual notes support MIDI pitches **24–108**, velocities 1–127, note-off,
velocity-zero note-off, six voices, oldest/released-voice stealing and sustain.
Out-of-range pitches are rejected rather than silently transposed. A 32-sample
excitation fade and a 96-sample convex stereo replacement fade reduce transition
steps. The replacement keeps the old channel placement and cannot accumulate
earlier tails under repeated retriggers.
Panic is an immediate hard stop and disables future demo events; its abrupt
silence is deliberate. Normal note-off uses a preset-dependent release.

| Control | Operation |
| --- | --- |
| CC 7 | Master amplitude, smoothed with a 20 ms one-pole time constant |
| CC 64 | Sustain pedal; deferred releases drain when released |
| CC 71 | Decay multiplier for subsequently started strings, 0.25–2.0 |
| CC 74 | Loop brightness for subsequently started strings |
| CC 80 | 0–63: corrected fractional delay; 64–127: nearest integer-delay comparison |
| CC 120 | Immediate panic and stop demonstration |
| CC 123 | Release all current voices and stop demonstration |

Timbre and tuning controls apply at the next excitation. They do not jump the
delay read pointer of a ringing string. Invalid controllers/values and invalid
presets are ignored. The C event adapter is independent of any USB class;
standard MIDI is available only in the separately qualified firmware profile.

## Independent synthesis design

Each voice owns a 2,048-float circular delay, a convex two-tap loss filter,
velocity/release state, a warm one-pole body coloration and fixed stereo
placement. Initial excitation is a bounded triangular displacement whose apex
sets pick position, mixed with seeded bounded noise. There is no required
external audio input, PSRAM, network, additional board, ADC/DAC or host synth.

For target angular frequency `w`, the loop loss filter is
`H(z) = (1-a) + a z^-1`. Its phase delay at the fundamental is
`atan2(a*sin(w), 1-a+a*cos(w))/w`. Subtracting this from `48000/f` gives
the desired delay. After choosing its integer part `N`, let the remaining
desired phase delay be `d`. The linear-interpolator coefficient is solved as:

```text
fraction = sin(w*d) / (sin(w*d) + sin(w*(1-d)))
```

This corrects the actual fundamental phase, instead of equating coefficient
and phase delay. Linear interpolation still attenuates higher frequencies;
it is not an ideal delay or an all-pass model. The `t60` preset parameter sets
the scalar loss alone. The loss filter and interpolator introduce additional,
frequency-dependent decay, so the parameter is an upper decay target rather
than an asserted measured T60. The integer-delay mode retains the same
excitation family, loss and controls while exposing the tuning error.

The passivity argument is explicit: excitation is bounded by one; both
interpolation and the loss filter are convex combinations; feedback gain is
strictly below one; body coloration is another convex combination. Voice
amplitude, attack and channel pan never exceed one. Replacement transitions are
convex channel crossfades, so they preserve that bound even when retriggered
every sample. Six voices, scaled by 0.06, bound each output channel by **0.36** before the
master gain. No output saturator hides a growing feedback loop.

Conceptual prior art is Karplus and Strong's
[1983 paper](https://www.jstor.org/stable/10.2307/3680062), and Julius O. Smith's
[delay-line interpolation treatment](https://www.dsprelated.com/freebooks/pasp/Delay_Line_Interpolation.html).
This implementation, excitation, presets, event policy and phase-coefficient
derivation are written for this repository; no upstream synthesis code,
proprietary ROM or factory preset collection was copied. The repository does
not currently supply a top-level license; this specimen does not invent a
separate license grant. Dependency licensing is recorded with the transport.

## Memory and real-time boundary

Native x86-64 `sizeof` measurements with GCC 14.2:

| Item | Bytes |
| --- | ---: |
| Delay memory per voice | 8,192 |
| Complete voice, including alignment | 8,288 |
| Six-voice mutable instrument state | 49,784 |
| Read-only preset records, excluding string literal bytes | 200 |
| `synth_state_bytes()` (mutable state only) | 49,784 |

These are native ABI sizes, not an ESP32 linker-map result. Target pointer sizes
and alignment differ; firmware static memory is reported from target builds.
The caller owns the stereo output buffer. No heap allocation occurs in the
engine. Trigonometric, exponential and square-root setup occurs at note-on;
per-sample processing uses bounded loops and scalar floats. Note-on initializes
at most 2,048 delay slots; burst-event cost needs target measurement.
The demo uses a countdown, so it does not divide 64-bit clocks per sample.

Six compiled voices are a workload configuration, **not a claim of sustainable
S3 polyphony**. Measure 1/2/4/6 voices with 32/48/64/128-frame blocks, both delay
modes, held notes and six simultaneous onsets under active USB capture. Record
block p50/p95/p99/max, deadline misses, queue watermarks, stack, free internal
heap and event-to-sample delay. No host-to-S3 speed conversion is valid here.

## Reproduce native qualification

From this directory:

```sh
gcc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
  synth.c tests/test_synth.c -lm -o /tmp/string-field-tests
/tmp/string-field-tests

gcc -std=c11 -O1 -g -Wall -Wextra -Werror -pedantic \
  -fsanitize=address,undefined -fno-omit-frame-pointer \
  synth.c tests/test_synth.c -lm -o /tmp/string-field-sanitized
ASAN_OPTIONS=detect_leaks=0 /tmp/string-field-sanitized
```

Executed locally with Debian GCC 14.2.0: **57 grouped property checks PASS** in
optimized and AddressSanitizer/UndefinedBehaviorSanitizer configurations.
LeakSanitizer with `detect_leaks=1` failed because this execution environment
uses ptrace; it is **NOT-RUN**, not a clean leak result. The instrument allocates
no heap memory. Clang was not locally installed; hosted matrix results remain
separate. No fast-math was used.

Tests cover five 30-second musical performances, six-voice event storms,
one million single-frame retriggers and subsequent all-notes-off recovery,
finite/bounded output, velocity scaling, note lifecycle, pedal release, stealing,
malformed inputs, exact panic, silent master gain, preset/seed preservation and
sample-exact block partitioning. The largest observed native sample in the
stress test was **0.156968132**. That observation does not replace the bound.

An independent Hann-windowed spectral estimator reads output PCM and searches
its fundamental; it does not inspect delay lengths or coefficients:

| MIDI note | Expected Hz | Fractional error, cents | Integer control error, cents |
| ---: | ---: | ---: | ---: |
| 57 | 220.000000 | -0.000234 | -2.205968 |
| 69 | 440.000000 | -0.000349 | -5.847442 |
| 72 | 523.251131 | -0.000560 | +5.181754 |
| 81 | 880.000000 | -0.000814 | +2.715257 |
| 93 | 1760.000000 | -0.010959 | -11.840516 |

All five presets' late RMS is below early RMS for a held A3 string. These are
finite native observations at the documented pitches/seed, not universal
high-register or physical tuning guarantees.

## Firmware, audition and subsequent physical work

The independent project is `firmware/`; with the pinned ESP-IDF environment,
run `firmware/build.sh uac`, or explicitly `firmware/build.sh midi` for the
experimental composite variant. The project pins ESP-IDF **5.5.6** and TinyUSB
**0.19.0~3**. Root-owned transport support supplies only USB/event/PCM adaptation;
this instrument retains its own DSP, state, allocator, presets and sequencing.
See the population audition index for reproducible native WAV files and source
hashes; those WAVs are **offline synthesis**, not USB recordings.

After owner authorization and exclusive board allocation, identify one SuperMini
and its existing recovery image, follow the population physical-evaluation
instructions, select its ordinary 48 kHz stereo PCM16 recording endpoint and
capture each preset in an ordinary Windows audio application. Verify start/stop,
reconnect, exact profile admission, continuity and worst-case notes before
considering promotion. Do not automatically flash, install drivers or modify
boot/eFuse/wiring settings. Keep the current firmware and recovery procedure
available. MIDI descriptor admission and actual Windows MIDI operation are
separate physical gates. No automatic merge.
