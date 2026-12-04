# FX-10 — Granular Cloud

**USB-FX-POPULATION-001 / issue #24; Draft/HOLD.** A self-contained live stereo
granular processor for one ESP32-S3 SuperMini. It records incoming audio into a
bounded PCM16 history, then reads it through overlapping, independently pitched
and positioned grains. It is an actual time-domain granular transformation,
including reverse playback and captured freeze. USB and physical qualification
are separate gates from its executed native DSP tests.

## Sound and presets

| Preset | Sound | Grain duration / rate | Wet / level |
|---|---|---|---|
| 0 `pitch-cloud` | Live, stereo scattered pitch cloud | 48 ms / 60 grains per second | 65% / 0.80 |
| 1 `reverse-mist` | Slower, reversed grains with broad pitch scatter | 72 ms / 75 per second | 82% / 0.72 |
| 2 `capture-freeze` | Captured texture continuing after the input changes | 65 ms / 65 per second | 88% / 0.72 |

Preset 0 works immediately with ordinary input audio and requires no utility.
Freeze preset 2 first records **16,384 frames (341.33 ms)** and then latches that
history after a 256-frame wet fade. Feed sound immediately after stream start or
reset: leading silence is also audio and will be frozen as silence. Subsequent
incoming audio still contributes through the preset's 12% dry path. For a purely
captured output, set `wet=1` through the source-level API/build configuration.

## Build and ordinary audio routing

From this specimen directory:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off tests.cpp -o fx10-tests
./fx10-tests
```

The independent firmware project pins ESP-IDF **5.5.6**, Espressif
`usb_device_uac` **1.3.2** and TinyUSB **0.19.0~3** in `firmware/`:

```sh
idf.py -C firmware set-target esp32s3
idf.py -C firmware -DFX_DEFAULT_PRESET=0 build
```

Select preset 1 or 2 at build time if desired. These commands do not flash a
board. The adapter's transport lineage is TRN-01 source
`4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073`; this specimen carries isolated
configuration/identity and does not modify or depend on the active transport PR.

When separately authorized for physical evaluation, send host audio to the
specimen's ordinary **48 kHz stereo PCM16 UAC playback endpoint** and record the
corresponding capture endpoint using an ordinary compatible Windows application.
Avoid routing capture back into playback. No custom DAW plugin, proprietary PCM
protocol, external converter, peer board, radio, driver installation or soldering
is required by the implementation. Physical Windows streaming and ASIO behavior
are not implied by compilation or the UAC descriptor.

The optional HID feature report ID 1 accepts eight payload bytes:
`command, value, 0, 0, 0, 0, 0, 0`. Command 1 selects preset 0–2, command 2 sets
bypass 0/1, and command 3 resets. HID host APIs may prepend a report-ID byte.
Firmware preset/reset/bypass commands clear captured history at the serialized
DSP boundary; this intentionally re-arms capture-freeze. Standard playback
gain/mute are separate transport controls. The effect is useful without HID.

## Independent DSP and controls

`dsp.hpp` contains the entire DSP implementation. History is stereo PCM16;
playback positions use an integer ring index plus a Q25 fractional accumulator.
Interpolation, envelopes and mixing use scalar float32.
Output is rounded to nearest with ties away from zero, then saturated to PCM16.
The bypass adapter copies PCM bits exactly; `wet=0, level=1` also preserves all
PCM16 codes. Exact input/output aliasing and arbitrary block segmentation are
supported. There is no shared effects runtime or allocation inside processing.

| Parameter | Valid range | Meaning |
|---|---:|---|
| `grain_ms` | 8–80 ms | Grain duration, fixed at birth |
| `density` | 5–100 /s | Deterministic periodic birth clock |
| `position_ms` | 5–280 ms | Requested lookback behind the recording head |
| `spray_ms` | 0–120 ms | Uniform random position variation |
| `pitch_semitones` | -24 to +12 | Central playback pitch |
| `pitch_spread` | 0–12 semitones | Symmetric random pitch variation |
| `stereo_spread` | 0–1 | Independent per-grain stereo weighting |
| `wet`, `level` | 0–1 | Linear mix and attenuation |
| `reverse`, `freeze` | false/true | Reverse grains; latch history after filling |
| `envelope` | Hann / Parabolic | Taper shape; default interpolated Hann table |
| `interpolation` | Linear / Nearest | History interpolation; default linear |

Actual playback magnitude is clamped to **0.25–2.0**; reverse changes its sign.
Consequently pitch spread near the extremes is clipped and is not a symmetric
pitch distribution there. Requested positions are clamped to fit the **complete
grain trajectory** within recorded, unoverwritten history. During early startup
a birth is skipped if insufficient history exists. This is recorded by a counter,
not replaced with invented or stale samples. Twelve fixed grain slots bound the
worst-case work; a full population skips the next birth.

At each frame, the scheduler advances by density/48000. A xorshift32 generator
determines position, pitch and pan only at birth. Reset restores its fixed seed,
so renders are repeatable and independent of host block size. `set_seed()` changes
the sequence intentionally. Birth-time parameters remain fixed for each grain;
overlap naturally blends subsequent changes. Wet, level and density use a
480-frame smoothing time constant. Invalid/nonfinite controls are clamped or
replaced with defaults; invalid enum values select Hann/linear.
Control magnitudes below 1e-20 snap to zero, including smoothing state; this
prevents a zero-target wet/level ramp from stranding subnormal values.

Each float playback rate in the admitted 0.25–2.0 range is represented exactly
by a signed Q25 step. Separate integer/fractional position updates avoid losing
small increments near the end of the 16,384-frame ring. Only bounded 32-bit
integer arithmetic is needed for that per-sample update; no software double or
64-bit audio-rate phase arithmetic is used. The birth position likewise splits
integer/fractional delay before subtracting the recording-head index.

The Hann table has 1,025 float samples with linear interpolation. Every grain
begins and ends at zero. The optional parabolic envelope has the same endpoint
contract but a different shape; it is a sonic/computational alternative, not a
claim of equal quality. Grain positions advance by at most two frames and use a
bounded circular wrap. Stereo samples remain separate: pan changes their weights
but does not silently collapse input to mono.

Each output channel divides its weighted grain sum by `max(1, sum(weights))`.
The result is a convex combination or attenuation of recorded PCM; combined
with nonnegative wet/dry weights and level ≤1, the wet processor cannot amplify
the magnitude beyond the input history's bound. No feedback network is present.

Freeze/release transitions fade the wet contribution down over 256 frames,
switch the write state and clear the old grains, then fade the wet contribution
back up. New grains avoid the frozen ring seam. This avoids abrupt switching but
creates a short intentional wet-level dip; it is not seamless time stretching.
`reset()` erases the entire history and all grains. Controls/reset/process have
one owner; the firmware serializes them through its capture task.

## Executed evidence and comparisons

[Native evidence](evidence/README.md) includes all-code bypass, every preset's
silence behavior, independent analytic grain-envelope/source-time oracles,
fractional playback interpolation, channel identity, actual overlapping grains,
segmentation/in-place/reset, freeze ignoring later inputs, release, nonfinite
controls and sixteen seconds of extreme valid trajectory/freeze changes.

A single 384-frame Hann grain is checked against an analytic cosine envelope
and the independently calculated source-time mapping. Its maximum error in the
recorded GCC run is **1 PCM LSB**; the independent 1.5x fractional trajectory
with a parabolic envelope matches within **0 LSB**. Independent review exposed
large accumulated errors in the original absolute-float playback coordinate.
That implementation was replaced by the split Q25 position. Four non-dyadic
rates, each forward and reverse, now run for 200,000 frames across repeated ring
wraps and match independently calculated source-time trajectories within
**1 PCM LSB**. The original negative receipt is preserved. The full-scale stress run
observed eight simultaneously active grains and preserved separate input-channel
signs. These are native numerical witnesses, not physical DSP speed or USB tests.

Linear and nearest interpolation use the same captured PCM, grain schedule,
1.5x playback rate, source positions and envelope. Tests measure both waveform
differences and error against the originating continuous 997 Hz sine. This is a
**quality tradeoff**, not a matched-quality speedup. The default Hann table's
source-time oracle bounds its error without asserting exact analytic equality.
Whole-engine host timings use 4,000 128-frame blocks with consumed checksums;
they must not be extrapolated to the S3.

## Resources and unresolved gates

Recorded host `sizeof(Engine)` is **70,124 bytes**. The PCM16 stereo history uses
65,536 B; the Hann table uses 4,100 B; twelve grains and controls use 488 B. An
otherwise identical float32 stereo history would require 131,072 B before grain
state: the PCM16 choice saves 65,536 B but commits the stored source to PCM16
precision. This is storage arithmetic, not a measured PSRAM or CPU comparison.
Default firmware requires no PSRAM. Target ELF receipts independently report the
actual target object, image, static RAM and transport buffers.

Per sample work is bounded by twelve grains, each with at most four PCM history
reads, two table reads, scalar interpolation/mix and index updates. Birth costs
include one power and two square roots at no more than 100 births/s. Reset is an
O(history size) lifecycle operation; no blocking I/O or allocation is performed
by `process()`.

Pitch-up and discontinuous/reversed source material can alias: linear
interpolation is **not bandlimited resampling**. No anti-alias guarantee is made.
The short history limits long time smears; the finite polyphony and position
clamps constrain extreme settings. The periodic birth clock is deterministic,
with random grain attributes rather than a Poisson scheduler. Freeze captures
leading silence if that is the actual input. Physical CPU load, USB timing,
continuous capture integrity and long board runs remain **NOT-RUN** until
executed. DSP code is original to this specimen; no external granular engine was
copied.
