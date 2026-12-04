---
id: USB-SYNTH-POPULATION-001
version: 1.0.0
as_of: 2026-11-28
status: draft-hold
evidence: host-reproduced-and-build-reproduced
physical_usb: NOT-RUN
---

# First ESP32-S3 USB synthesis population

Campaign: [issue #25](https://github.com/techrote/USBaudio-ESP32S3/issues/25),
[Draft PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26).
The [collection guide](../synth/README.md),
[qualification report](../synth/QUALIFICATION.md) and
[source/CI evidence](../../research/usb-synth-population-001/) are authoritative
for exact revisions and gate status. None of the records below claims physical
USB admission, S3 deadlines, measured target polyphony or subjective listening.

Qualified application source: `7da4c083b1c7027466520576e4293f1cbc12585b`.
[Final synthesis CI](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46107857630):
17/17 jobs PASS, including twelve target builds, four native configurations and
the 31-WAV audition/comparison job. See the [immutable receipt](../../research/usb-synth-population-001/closure.json).
Subsequent archival documentation does not change the qualified application.

## SYN-POP-001 — Six independently implemented instrument architectures

**HOST-REPRODUCED / BUILD-REPRODUCED; physical NOT-RUN.** SYN-01A Copperline is an
eight-voice dual-oscillator polyBLEP subtractive synth with resonant TPT filters;
SYN-01B Prismatic uses Q32 phase, original signed 16-bit harmonic-bank tables, interpolation
and morphing; SYN-02A Phase Garden has six four-operator PM voices and four
algorithms; SYN-03A Modal Glass has four independently allocated objects with up
to sixteen damped complex modes each; SYN-03B String Field has six passive
fractional-delay strings; SYN-04A Seed Choir has eight three-partial/noise grains
organized by a seeded sixteen-cell generative process. These numbers are
configured allocator limits, not demonstrated sustainable S3 capacities.

Each has independent DSP state, allocation, envelope/control model, presets,
demo scheduling and native tests. Six standalone ESP-IDF projects each link one
engine and opt into a small PCM/USB adapter. There is no mandatory shared voice
runtime, modulation graph, patch format or host synthesis service. Source:
[population manifest](../../tools/synth/population.json) and each linked specimen.

## SYN-POP-002 — Capture-only UAC2 profile and optional MIDI build

**DOCUMENTED / DERIVED / BUILD-REPRODUCED; physical NOT-RUN.** Both profiles generate
48,000 stereo sample frames/s with two-byte PCM samples. A 1 ms packet is
48 ×2 ×2 =192 bytes, or 192,000 payload bytes/s. UAC-only has two interfaces and
one synchronous isochronous IN endpoint `0x81`. MIDI adds a separate Audio 1.0 /
MIDI function with bulk OUT `0x02`, IN `0x82` and two interfaces. Ordinary UAC-only
capture needs no MIDI, HID, custom driver, radio, PSRAM, DAC or additional wiring.

The fixed UAC clock exposes read-only 48 kHz frequency/range and validity.
Generated sample time follows host packet service; it is not an independently
clocked ADC/I2S source. Microsoft documents synchronous IN and fixed-frequency
clock support in its
[UAC2 driver](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/usb-2-0-audio-drivers).
This supports the design choice but does not certify admission of these exact
descriptors. Inspect actual target ELF descriptor receipts and then execute
the physical gate. Startup TinyUSB zero-length IN transfers and sustained host
service remain specifically unqualified.

The identified TinyUSB allocator yields a conservative 140/256 FIFO words for
audio-only and 156/256 for audio/MIDI when adding fourteen DMA metadata words.
These are derived resource screens, not register observations. The exact-profile
validator checks 76/128 conditions and executes malformed-descriptor/ELF cases.
Target ELF evidence requires a linked little-endian Xtensa ELF32 executable.
Source: [adapter](../../support/synth-uac2/),
[checker](../../tools/synth/descriptor_check.py), and
[primary ESP-IDF USB device documentation](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/peripherals/usb_device.html).
PR #23 at `4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073` was inspected and remains a
separate active transport mission; this campaign did not modify or physically
qualify it.

## SYN-POP-003 — Matched-quality numerical alternatives

**HOST-REPRODUCED, not target performance.** Copperline's tested polyBLEP saw
reduces RMS error against the same four-harmonic Fourier reference from
0.211777632 to 0.0847134514 at 5050.78125 Hz. This combines aliasing and in-band
waveform changes; do not retrieve it as a universal 60% alias-power reduction.
Prismatic's 256-sample signed 16-bit sine table yields about 0.000039562 linear-interpolation
RMS error versus 0.0100183 for lower-sample/floor evaluation in its independent
analytic-sine comparison. The Q32 phase increment test's maximum pitch error
over MIDI 0–127 is about 0.0008521 cents.

Phase Garden compares real 256/1024/4096-entry lookup builds with `sinf`.
The 256-entry maximum error is about 0.0000753, **FAIL** against a 0.000005 budget;
the default 1024-entry error is about 0.00000475, **PASS**. Keep this rejected
small-table control discoverable. Independent Bessel sidebands distinguish PM
behavior from frequency integration. Modal Glass compares matched 64-mode
AoS/SoA recurrences against a double reference; host layout timing does not
establish S3 SIMD dispatch. String Field's five-note spectral test finds
fractional-delay error −0.000234 to −0.010959 cents against integer-delay control
−11.840516 to +5.181754 cents. These are method/note-specific observations.

Source: each specimen's independent test suite, both actual comparison scripts,
raw timing/quality JSON and the campaign qualification report. The accepted
[S3 acceleration](S3-ACCELERATION-001.md) corpus informs subsequent target kernel
evaluation; no explicit ESP-DSP/SIMD advantage is asserted for this population.

## SYN-POP-004 — Musical references and reproducibility

**HOST-REPRODUCED-OFFLINE-PCM; physical and subjective evaluation NOT-RUN.** The
population has 31 deterministic 24-second WAVs: 29 musical presets and two
isolated reference patches, 744 seconds total, 48 kHz stereo PCM16, seed
20261128. Native render statistics and independent PCM decoding check hashes,
sample counts, levels, DC and clipping. Welch centroid/rolloff/high-band energy
characterize these demos; they are not alias-power or THD estimates. Each
instrument's first preset reproduces identical PCM across 47/128-frame
partitioning. This does not claim bit-identical results across compilers.

The audition index provides patch selection and individual WAV downloads.
Native timing CSVs retain requested and actual voices, 48/96/128/256-frame blocks,
1/2/4/8/16 requested notes, every patch and three repetitions. Above-capacity
requests exercise stealing, and decaying voices can retire during a row.
Adjacent-clock observer distributions accompany raw timing. None of these host
rows can be extrapolated into an S3 voice limit. Source:
[native runner](../../tools/synth/native_runner.c),
[independent decoder](../../tools/synth/audio_analysis.py), checked CI artifacts.

## SYN-POP-005 — Independent review repaired hidden-state and lifecycle defects

**HOST-REPRODUCED and source-inspected; physical NOT-RUN.** Original panic paths
could stop voices while leaving demo scheduling enabled. Original additive
replacement tails could recursively accumulate under one-frame retriggers even
when a final output knee hid growth. Independent review preserved reproductions
and replaced them with explicit scheduler stop and convex stereo handovers.
Internal state assertions now accompany finite-output checks. Modal individual
mode retirement eliminated reproduced subnormal state while lower modes rang.

Adapter review repaired program/note ordering, bounded demo/live switching,
fresh-event loss at an epoch boundary and competing task/ISR writes to the
TinyUSB FIFO. The production task-loop fixture uses controlled external API
stubs, not a claimed USB simulation. Failure-safe receipt generation and
self-excluding hash manifests prevent stale-pass or self-hash packaging errors.
Source: [specialist review records](../../research/usb-synth-population-001/).

## SYN-POP-006 — Remaining physical promotion gates

**NOT-RUN / PROPOSED.** The target builds, exact descriptors and offline audio do
not qualify a working Windows USB instrument. Future owner-authorized tests
must identify one released board, preserve its current image and recovery,
install only a source-hashed artifact, check UAC-only enumeration/format/clock
first, capture sustained original-level audio, exercise start/stop/reconnect and
suspend/resume, then admit the separate MIDI variant and stress actual notes,
controllers and producer deadlines. Record startup ZLP behavior and missed
service explicitly. Runtime heap, stacks, combined event/render/reset costs,
USB underflows and musical evaluation remain separate gates. No board access,
automatic flash, driver modification, merge or external wiring occurred.
Source: [future physical procedure](../synth/PHYSICAL-EVALUATION.md).
