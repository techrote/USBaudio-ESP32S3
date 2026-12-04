# SYN-02A — Phase Garden

An independent, six-voice, four-operator **phase-modulation** instrument. This is
the SYN-02 family implementation in USB-SYNTH-POPULATION-001 / issue #25, with
original synthesis code, original patches and a deterministic musical demo.
It has no dependency on another specimen's oscillator, envelopes or allocator.

**Disposition: Draft/HOLD.** Native synthesis tests have been executed. Target
firmware build, descriptor validation and binary identity are recorded by the
mission's final target receipts, not inferred from the native tests. Physical USB
enumeration, streaming, MIDI admission, S3 deadlines and subjective listening
evaluation are **NOT-RUN** for this specimen. No connected board was inspected,
reset or flashed.

## Sound and interaction

The musical range includes soft electric-piano-like keys, inharmonic bells,
substantial bass, metallic percussion and slow evolving tones. The demo plays a
16-second minor/modal arpeggio and bass progression, with varied velocity and
stereo placement. It continues indefinitely and releases old notes at the phrase
boundary. Events occur at exact sample positions, independent of render block
size. The seed changes deterministic stereo placement; it is not global entropy.

| Preset index | Patch | Architecture and performance |
| --- | --- | --- |
| 0 | Velvet Keys | Two parallel two-operator stacks; fast bright attack and softer sustained body |
| 1 | Bronze Chimes | Serial four-operator stack; irrational ratios and independently decaying modulators |
| 2 | Root Drive | Fundamental/subharmonic carriers with a modulated feedback pair; compact bass envelopes |
| 3 | Alloy Kit | Three modulators into one carrier; a 1739 Hz fixed-frequency operator and short metallic envelopes |
| 4 | Orbital Choir | Fan-in modulation, slow independent attacks, sustained partials and gentle phase wobble |
| 5 | Sine Reference | Single audible carrier; diagnostic tuning/envelope control, not an extra instrument |

Note on accepts MIDI note 0–127 and velocity 1–127. Velocity affects both amplitude
and modulation depth. Velocity zero is note off. A repeated note retriggers its
existing voice. Otherwise an inactive slot is used, then the oldest of six
active slots is stolen. A 64-frame continuation of the displaced voice's last
stereo output softens stealing; it is not an extra full synthesis voice.
Ordinary note off releases all matching held states. Emergency panic clears
all voices immediately and disarms demo scheduling until `synth_demo_reset`. A preset change clears old operator state and fades its
last output over 64 frames. Gain and index controls are smoothed.

| Control | Implemented behavior |
| --- | --- |
| CC 1 | Global modulation-index scale, 0.2–2.0, smoothed over approximately 20 ms |
| CC 7 | Master gain, 0–1, smoothed |
| CC 64 | Sustain pedal; pedal-up releases unheld notes |
| CC 120 | Immediate panic and exact silence |
| CC 123 | Release all notes and cancel sustain |
| Other CC | Ignored safely |

These functions exist in the engine regardless of the chosen transport. The
default firmware is UAC-only and starts its demonstration without MIDI. The
separate experimental MIDI build uses standard USB MIDI, requires its own
descriptor and physical admission gates, and does not turn a firmware build into
a demonstrated Windows instrument. See the mission transport guide for its
program-change and demo controls.

## Implementation and numerical choices

Each voice has four unsigned 32-bit phase accumulators, four independent
attack/decay/sustain/release envelopes, a delayed feedback state, velocity and
stereo gains. Pitch increments are computed when a note starts. Attack is linear;
decay and release are exponential. The release values in the source are
e-folding times, not T60. Values below 1e-7 are explicitly retired to avoid
denormals and silent active voices.

The operator computes `sin(phase + modulation_radians)`. The modulator is **not**
integrated into instantaneous frequency. This is PM; describing it as true
frequency-modulation under time-varying modulation envelopes would be incorrect.
The common musical name “FM synth” does not change that mathematical distinction.

The default sine implementation interpolates a 1024-entry float table. The table
is generated from analytic sine at initialization, outside the sample loop.
The phase accumulators are fixed-point; envelope and modulation calculations
are float. No heap allocation, locks, logging, radio, networking, PSRAM or external
ADC/DAC occurs in the synthesis path. Constant patch data are separate from
mutable state. Default mutable state, including table, is **5,020 bytes**.

The optional compile-time configurations are:

| Configuration | Persistent bytes | Purpose |
| --- | --- | --- |
| `PG_TABLE_BITS=8` | 1,948 | Lower-memory, lower-accuracy 256-entry comparison |
| `PG_TABLE_BITS=10` | 5,020 | Default 1024-entry interpolation |
| `PG_TABLE_BITS=12` | 17,308 | Higher-accuracy 4096-entry comparison |
| `PG_USE_LIBM_SINE=1` | 920 | Independent `sinf` alternative with no lookup table |

The comparison runs the actual engine lookup function over identical phases,
not a surrogate oscillator. In the first GCC 14.2.0 native execution, maximum
absolute sine errors were 7.532e-5, 4.747e-6, 3.482e-7 and 4.124e-7 respectively.
The 256-entry variant **failed** the chosen 5e-6 error gate and remains available
as an explicit memory/quality tradeoff. Host timing results are evidence about
the recorded Linux x86-64 environment only; no S3 speedup or polyphony follows.

## Native qualification

From this directory:

```sh
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  synth.c tests/test_synth.c -lm -o /tmp/phase-garden-test
/tmp/phase-garden-test
python3 tests/compare.py --output /tmp/phase-garden-comparison.json
```

The first complete native suite passed **55/55 checks**. It includes an
independent double-precision sine oracle over 100,003 samples; controlled
two-operator PM carrier and sideband amplitudes against a Bessel-series oracle;
complete-engine A4 tuning; independently reconstructed two-millisecond attack;
note and pedal lifecycle; stealing; malformed events; immediate panic; six patch
performances; exact block-partition reproducibility; seed variation; and 192
seconds of aggregate note/control boundary stress plus complete release tails.

The default sine maximum error was **4.742e-6**. Measured PM carrier amplitude
was **0.511828661** and the first upper sideband was **0.557933930**, for index 1.5,
1000 Hz carrier and 100 Hz modulator. These are controlled kernel checks, not
claims that every evolving patch has those spectra or is alias-free.

ASan and UBSan executed the same suite successfully with
`ASAN_OPTIONS=detect_leaks=0`. The local runtime's LeakSanitizer failed at process
exit because ptrace is active; local leak detection is **NOT-RUN**, not PASS.
The engine itself makes no dynamic allocations. Hosted CI may qualify the
ordinary sanitizer configuration separately.

## Firmware build and audition

The `firmware/` directory is an independent ESP-IDF project linking exactly this
engine and the optional PCM/USB adapter. Dependencies are pinned in its component
manifest: ESP-IDF 5.5.6 and Espressif TinyUSB 0.19.0~3. It targets ESP32-S3,
240 MHz, 4 MiB flash and no PSRAM.

```sh
cd firmware
bash build.sh uac
# Separate experimental composite profile:
bash build.sh midi
```

In a configured ESP-IDF PowerShell environment use `./build.ps1 -Profile uac`
or `-Profile midi`. These scripts build; they do not flash. The primary device
profile is ordinary capture-only UAC2, 48 kHz stereo PCM16, with no playback
endpoint or custom audio transport. The firmware's default preset and demo seed
are Kconfig options. The mission audition collection contains reproducibly
rendered native WAVs; they are not physical USB captures.

## Limits and physical follow-up

- Six voices are an implemented state limit, not measured sustainable S3
  polyphony. Measure complete producer work including note-on coefficient
  calculation, USB service and event bursts at 48-frame blocks.
- PM produces sidebands. Operators above 18 kHz are suppressed and modulation
  depth is reduced for high fundamentals, but there is no oversampling or proof
  of alias-free complex patches. Compare upper-octave spectra and listening on
  the actual board before accepting a high-register patch.
- The phase LFO is small PM wobble, not a constant-cent musical pitch bend.
- Same-note retrigger consolidates one pitch into one voice; it does not support
  independent overlapping voices with the same MIDI note number.
- Stealing uses a short held-output fade, not reconstruction of the displaced
  oscillator trajectory. Very dense note storms may remain audible; the output
  clamp bounds them at ±0.8.
- Panic is deliberately immediate and can click. Normal release, sustain and
  preset transitions have separate behavior.
- Physical follow-up requires separately authorized exclusive board access:
  identify the exact board and binary; evaluate UAC-only enumeration/capture
  first; test every preset, stream restart, reconnection, long capture and
  counters; then independently test the MIDI composite. Do not flash either
  board while USB-UAC-001R owns them. Use the transport mission's known recovery
  process rather than changing boot/eFuse/driver configuration here.

Source and preset data are original to this specimen. There are no imported
proprietary presets, ROMs, samples or external musical assets.

A cross-review found that additive displaced-output tails could retain or accumulate
under dense retriggers. The current code uses convex old/new blends for both
voice stealing and preset handover. Regressions execute 100,000 rapid retriggers
and 10,000 per-sample preset changes with bounds below the final limiter.

Original implementation for this repository; no repository-wide license is
asserted. No third-party ROM data or audio samples imported.

Capture start, reopen and resume restart the selected deterministic demo and
the transport's default preset cycling. The first standard-MIDI note requests
a bounded four-millisecond handover to live playing. Panic remains silent until
CC119 requests a demo or capture undergoes a lifecycle restart. These are source
and native fixture behaviors; physical USB operation remains NOT-RUN.
