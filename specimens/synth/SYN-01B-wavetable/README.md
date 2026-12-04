# SYN-01B — Prismatic wavetable instrument

**Draft/HOLD.** An original eight-voice morphing wavetable instrument for one
ESP32-S3 SuperMini, generating 48 kHz stereo PCM locally. The native synthesis
tests execute successfully. Consult the population qualification record for
firmware build and descriptor receipts. Physical USB operation, on-board timing
and subjective listening evaluation are **NOT-RUN**.

This is variant **SYN-01B** of the established SYN-01 family, developed for
[USB-SYNTH-POPULATION-001](https://github.com/techrote/USBaudio-ESP32S3/issues/25)
and [DAW-SYNTH-001](https://github.com/techrote/USBaudio-ESP32S3/issues/4).
The hypothesis is that small, spectrally truncated PCM16 tables with fixed-point
phase, interpolation and continuous morphing can produce an evolving instrument
with a modest, explicit internal-RAM footprint.

## Sound and presets

| Preset | Character and construction | Demonstration |
| --- | --- | --- |
| 0 — Glass Bloom | Fast excitation, long decay, movement from bright to rounded spectrum | Accented broken chords |
| 1 — Hollow Reed | Odd-rich tables, little detune, sustained exponential envelope | Melodic minor phrase |
| 2 — Prism Pad | Slow envelopes, ten-cent detuning, wide stereo and long morph cycle | Four-note minor/add-nine progression |
| 3 — Liquid Bass | Low register, short envelope, strong brightness sweep | Articulated bass arpeggio |
| 4 — Vowel Motion | Harmonic formant-like lobes with continuous spectral movement | Expressive higher-register sequence |

The deterministic demo is a 32-eighth-note phrase at 100 BPM (9.6 seconds).
Velocities, note-off timing and color/modulation changes are explicit. Initial
oscillator and LFO phases derive from the seed. Different seeds vary the phase
relationships while the same seed/events reproduce byte-identically within a
build, independently of render block partitioning. `synth_demo_reset(seed)`
preserves the selected preset and restores default controllers. Native reference
WAVs are offline renders, not recorded USB audio.

## Independent architecture

This engine has its own voice allocation, exponential envelope state, preset
format and sample scheduling. It does not share the subtractive instrument's
oscillators, filters or envelopes. Each voice has two unsigned Q0.32 phase
accumulators, independently detuned increments, a slow phase LFO, equal-power
placement, stereo oscillator difference and a smoothed waveform coordinate.
Unsigned wrap is defined by C. Floating point is used for amplitude, envelopes,
interpolation and morphing; this is a mixed-representation implementation, not an
all-fixed-point DSP claim.

There are four original analytic spectra: rounded sine/low harmonics, harmonic
ramp, odd-rich hollow and a pair of harmonic formant-like lobes. Each has seven
octave banks with maximum harmonics **64, 32, 16, 8, 4, 2, 1**. Each table contains
256 periodic samples plus an exact wrap sample, quantized to signed 16-bit values.
At note-on the bank is selected against the higher detuned oscillator frequency
using a 0.45 × sample-rate guard. The bank stays fixed for the note; there is no
unqualified dynamic bank-crossfade or pitch-bend mechanism.

Both sample-table interpolation and waveform morphing are linear. The morph
coordinate combines patch position, envelope sweep, velocity, control color and
per-voice LFO, then follows a 0.0015-per-sample smoothing coefficient. Waveform
boundaries are continuous. Table harmonic truncation limits intended harmonic
content but does not eliminate interpolation images or slow modulation sidebands.
The tests explicitly quantify numerical interpolation error and table spectra;
they do not claim an alias-free complete instrument.

The allocator reuses a held instance of the same pitch, otherwise uses an idle
voice, then the quietest released voice or oldest held voice. A 96-sample convex crossfade from the replaced output value avoids an abrupt
replacement jump. Its complementary old/new weights prevent recursive
amplification during a per-sample retrigger storm. Envelopes are
exponential segments with a 0.001 residual at the end, followed by an exact target
assignment. Release ends in exact zero and clears voice activity. This bounded
segment-end correction can produce a small slope/level discontinuity; it is
deliberately distinct from the subtractive instrument's linear envelope.

The render loop allocates no memory and performs no blocking I/O, radio or
logging. Functions are called serially by one audio/event owner. No other
specimen, mandatory shared voice engine or common patch schema is required.

## Memory and generated table provenance

| Resource | Size / placement |
| --- | --- |
| 28 PCM16 tables | 14,392 bytes: 4 × 7 × 257 × 2 |
| Immutable table source | The same 14,392 bytes in the firmware image, generated header |
| Audio working tables | Explicit 14,392-byte writable BSS copy in internal RAM |
| Per-voice state | 96 bytes on the native compiler; eight voices |
| Complete persistent engine state | 15,228 bytes on the native compiler, including working tables |
| Optional PSRAM | None |

The flash tables are copied once by `synth_init`; the hot path reads the internal
RAM copy. This trades 14 KiB of internal RAM for predictable table placement.
Exact target section sizes are in the target build receipt; native structure
sizes alone are not target heap/stack measurements.

`generate_tables.py` uses Python's standard library to build the original
harmonic sums, peak-normalize each bank and quantize it. No vendor factory data,
ROM, recordings or copyrighted sample library is used. Reproduce or verify:

```sh
python3 generate_tables.py --check
```

## Performance controls

| Input | Behavior |
| --- | --- |
| Note-on, velocity 1–127 | Independent eight-voice allocation and velocity-sensitive amplitude/color |
| Velocity 0 | Note-off |
| Pitch above 127 | Ignored |
| Velocity/control value above 127 | Clamped to 127 |
| CC1 | Smoothed per-voice morph-LFO depth |
| CC7 | Smoothed volume, default 0.8 |
| CC64 | Sustain pedal, threshold 64 |
| CC71 | Stereo oscillator-difference width |
| CC74 | Smoothed waveform-color offset |
| CC120 / `synth_panic()` | Immediate exact silence and pedal reset |
| CC121 | Reset modulation/color/width and release sustain |
| CC123 | Release all notes including pedal-held voices |
| `synth_set_preset(n)` | Clear notes and select preset; invalid index selects 0 |

Panic and preset changes clear notes and disable demo scheduling. CC123 releases
voices and also stops future demo events. Only `synth_demo_reset` enables the
scheduler again. Repeated calls to demo render after panic remain exactly silent. Below
0.66 FS output is linear; a continuous safety knee bounds extremes below 0.79 FS.
The stereo presentation and oscillator phase differences mean the sum of both
channels can differ in timbre from an individual channel.

## Build and executed qualification

From this directory with a C11 GCC or Clang toolchain:

```sh
mkdir -p build-native
cc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -DSYNTH_TEST \
  synth.c tests/test_synth.c -lm -o build-native/test-synth
./build-native/test-synth
python3 generate_tables.py --check
```

Nine substantive test groups cover API/silence; independent double-sine
interpolation reference; all 28 tables' spectral truncation and bank selection;
Q32 tuning, morph-boundary and table-wrap continuity; note/pedal/retrigger/steal
lifecycle; deterministic and seed-varying demos with arbitrary block splits; and
adversarial full-range note/control stability; panic/demo stop across multiple
event boundaries; and one million consecutive one-frame retriggers checking
internal pre-limiter output state and recovery. Assertion counts include each
sample, not millions of independent experiments. Adversarial rendering spans
10.104 seconds per preset, 50.521 seconds total, plus lifecycle/reference audio.

Local GCC O0/O2/O3 passed. Local ASan/UBSan passed with leak checks disabled
because this executor uses `ptrace`, which prevents LeakSanitizer operation. The
failed default LeakSanitizer attempt remains recorded; hosted qualification
should keep normal leak detection. The engine allocates no heap memory. See
[source-hashed local receipt](evidence/native-local.json).

| Native numerical witness | Result |
| --- | --- |
| Linear interpolation RMS error versus double sine | 0.0000395615896 |
| Lower-sample lookup RMS error against the same sine | 0.0100182864 |
| Linear interpolation improvement | Approximately 253× smaller RMS error, at identical table size/representation |
| Maximum Q32 tuning error, MIDI 0–127 | 0.00085208198 cents |
| Maximum forbidden DFT-bin amplitude in generated tables | 0.0000046004193 FS, below PCM16 quantization scale |
| Maximum output magnitude in the deterministic test corpus | 0.362293512 FS |

The interpolation control is a lower-sample (floor) lookup, not rounded nearest
neighbor; it preserves a genuinely cheaper lookup comparison. Table tests use
256 exact sample positions and exclude deliberately retained harmonics. They do
not measure interpolation images in the final modulated stereo signal. No native
speed or precision result is converted to an ESP32-S3 polyphony claim.

## Target firmware and owner evaluation

The independent [firmware project](firmware/) integrates this engine with the
population's pinned provisional USB transport. After exporting its pinned
ESP-IDF environment, `bash firmware/build.sh uac` builds UAC-only firmware;
`bash firmware/build.sh midi` builds the separately qualified experimental
standard-MIDI composite profile. Consult exact source/dependency identities,
descriptor results and target artifact hashes in the population receipts.

After the transport owner releases an identified board and physical evaluation
is authorized, preserve the existing image/recovery path, install the intended
artifact, and record the standard Windows recording endpoint at stereo
PCM16/48 kHz. Compare the five demos against offline references; test note/pedal
behavior in the experimental MIDI variant only after actual composite admission.
Measure eight-voice deadline tails, USB discontinuities, heap/stack and sustained
capture across start/stop/reconnect. Table or firmware build success alone does
not establish endpoint admission, stream continuity or useful target polyphony.

No physical board inspection, flashing, boot configuration, driver installation,
wiring or adjacent-repository changes occurred during engine qualification.
No audio-input excitation, pitch bend, PSRAM, radio, SIMD or multicore speedup is
claimed. Original implementation for this repository; no repository-wide license is
asserted. No third-party ROM data or audio samples imported. No common synthesis
framework is imposed on other instruments.

## Independent review corrections

Independent review found that the original demo scheduler could restart notes
after panic and that additive held-output replacement tails could accumulate
under a one-frame retrigger storm. Both behaviors were repaired before final
qualification. Explicit demo-running state and a convex replacement crossfade
now have executed regression tests. Demo scheduling uses bounded sample/step
counters instead of a per-sample 64-bit divide. These corrections do not assert
physical timing or erase the original negative findings.
