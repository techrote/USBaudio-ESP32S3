# FX-09 — FDN Reverb

**USB-FX-POPULATION-001 / issue #24; Draft/HOLD.** An independent stereo digital
reverb for a single ESP32-S3 SuperMini. The effect is implemented, with native
numerical evidence. USB transport, target build and physical gates have separate
receipts in the population delivery index; native execution is not USB streaming.
No radio, peer board, analog converter, custom DAW plugin or external wiring is
needed by this design.

## What it sounds like

Eight unequal recirculating delays create a dense tail, preceded by asymmetric
stereo early reflections and two all-pass diffusion stages per input channel.
Feedback damping progressively removes high-frequency energy. The left and right
injection/output vectors differ, so even a left-only impulse produces a stereo
tail rather than two identical mono reverbs.

| Preset | Character | Decay setting | Wet | Output level |
|---|---|---:|---:|---:|
| 0 `short-room` | Compact, damped room with audible early reflections | 0.65 s | 28% | 0.78 |
| 1 `wide-hall` | Diffuse, wider and longer acoustic space | 2.8 s | 42% | 0.74 |
| 2 `glass-orbit` | Bright, long experimental ringing space | 6.2 s | 60% | 0.62 |

Preset 0 is useful without a control utility. The decay parameter is the
**undamped network's designed RT60**, not a promise that every frequency or
preset has that measured decay: damping shortens broadband decay. Native impulse
analysis measures the difference explicitly.

## Build and operate

From this directory, native tests require only a C++17 compiler:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off tests.cpp -o fx09-tests
./fx09-tests
```

The independent `firmware/` project pins ESP-IDF **5.5.6**, Espressif
`usb_device_uac` **1.3.2** and TinyUSB **0.19.0~3** in its component manifest and
lockfile. In that IDF environment, from this directory:

```sh
idf.py -C firmware set-target esp32s3
idf.py -C firmware -DFX_DEFAULT_PRESET=0 build
```

Use `FX_DEFAULT_PRESET=1` or `2` for a different stand-alone default. No flash is
performed by these commands. The transport source lineage is TRN-01 at
`4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073`, with an isolated effects adapter and
specimen identity; the active transport PR is not a dependency checkout.

After separately authorized physical installation, route ordinary Windows audio
playback to this specimen's **48 kHz stereo PCM16 playback endpoint** and record
the associated capture endpoint in an ordinary compatible audio application.
Keep monitoring gain low initially and avoid routing the capture endpoint back
into the same playback endpoint. Windows recognition, continuity and sustainable
DSP speed remain physical evaluation gates. No ASIO compatibility is asserted.

The optional vendor HID feature report ID 1 has eight payload bytes:
`command, value, 0, 0, 0, 0, 0, 0`. Command 1 selects preset 0–2; command 2 selects
bypass 0/1; command 3 resets. Host HID APIs may prepend the report-ID byte.
Preset/bypass/reset changes clear the complete DSP history at a serialized
capture-task boundary. The diagnostic interface is optional; it does not carry
audio. Standard playback gain/mute are also handled by the transport.

## DSP and parameter contract

`dsp.hpp` owns all state; no shared effects runtime or graph is required.
`fx09::Engine::process()` accepts interleaved stereo PCM16 and supports exact
input/output aliasing. Conversion scales samples by 1/32768, uses float32
recursive state, then rounds to nearest with ties away from zero and saturates
to [-32768, 32767]. Bypass and `wet=0, level=1` preserve every PCM16 code exactly.
`reset()` discards all history and restores the current controls immediately.

| Parameter | Valid range | Meaning |
|---|---:|---|
| `decay_seconds` | 0.12–8 s | Per-line undamped RT60 design; gains are derived at control rate |
| `damping` | 0–0.98 | One-pole memory in each feedback path; larger values darken the tail |
| `diffusion` | 0–0.72 | Input all-pass coefficient; zero retains the all-passes' pure delay |
| `early` | 0–0.5 | Early-reflection contribution |
| `wet` | 0–1 | Linear dry/reverb mix |
| `level` | 0–1 | Final attenuation |

Out-of-range finite controls are clamped; nonfinite values use documented struct
defaults. Control magnitudes below 1e-20 snap to zero; the same floor on smoothing
state prevents zero-target transitions from stranding subnormal values.
`set_params()` performs eight powers once on the control path.
Feedback gains, damping, diffusion, early level, wet mix and output gain then
smooth at audio rate with a 480-sample one-pole time constant. This avoids abrupt
coefficient/level changes; delay lengths remain fixed. The firmware intentionally
offers presets rather than a live arbitrary-parameter protocol in this revision.

The eight packed delay lines contain 15,540 floats at lengths
1493, 1601, 1747, 1867, 1999, 2141, 2281 and 2411 frames. A normalized
Walsh–Hadamard matrix mixes the feedback paths. For a line of length `L`,
`gain = 10^(-3 L / (48000 decay_seconds))`. The orthonormal mixing and gains below
one form a dissipative network. Feedback low-pass filters are convex one-pole
updates. State is additionally bounded to ±8 and values below 1e-20 are cleared;
this nonlinear guard is deliberately not a claim of a perfectly linear reverb
under every sustained overload. The PCM output saturates. Floating analysis
retains overload visibility before that output saturation.

The two left input all-passes have lengths 127 and 389; the right stages have
lengths 173 and 463. At zero diffusion their delays remain 516 and 636 frames.
With early reflections disabled and zero diffusion, the first left impulse
return is therefore at **2009 frames**, not 1493. Enabled early reflections begin
at 211 frames on the left. These are algorithm delays, excluding USB/host queues.

## Executed native evidence

See [evidence](evidence/README.md) and `tests.cpp`. Tests use an independently
written dense double matrix reference, separate delay storage and an independent
PCM converter. The whole impulse trajectory is compared, not just its peak.
Additional gates cover exact all-code bypass, silence in every preset, arbitrary
block segmentation, in-place processing, reset/bypass cleanup, nonfinite
controls, ten seconds of full-scale/control-corner stress, stereo correlation,
late density and reverse-integrated energy decay (Schroeder EDC).

The undamped 1.8-second design measured **1.7973 s** by a -5 to -25 dB EDC fit
extrapolated to -60 dB. The supplied room and hall presets measured approximately
**0.600 s** and **1.551 s**, respectively, under the same native impulse method.
These are numerical impulse responses, not room acoustics or physical captures.
The dense-double comparison's maximum float error was approximately **5.07e-9**
and its PCM difference **0 LSB** in the recorded GCC run. Exact final-source CI
receipts take precedence over these rounded summaries.

The production butterfly is compared with a scalar dense float matrix on the
same 256 eight-element vectors and separately timed for 200,000 transforms.
The equivalence gate is 2e-6 absolute error; both implement the same matrix.
The 24-add/subtract butterfly avoids the dense loop's 64 signed accumulations.
Benchmark timings are host-only; they do not establish S3 instruction execution,
deadline margin or benefit under concurrent USB load.

## Resource, scheduling and limitations

The recorded host `sizeof(Engine)` is **83,352 bytes**: 62,160 B long delays,
16,384 B stereo early history, 4,608 B all-passes and 200 B controls/indices/state.
Target `sizeof`, linked image, static RAM and transport working buffers are
extracted separately from the target ELF. No PSRAM is required or enabled by the
default. A PSRAM implementation is **NOT-RUN**, not an inferred performance win.

Processing is O(8) per sample frame, allocation-free and bounded, with eight
feedback reads/writes, four all-passes and fixed early taps. Reset is O(state
size); call it only through the serialized stream lifecycle, never concurrently
with processing. `state_peak()` scans the complete state for tests/stopped-stream
diagnostics and is not an audio callback operation. `process_frame()` is a float
analysis entry point; bit-exact bypass belongs to `process()`.

Fixed delay lengths can yield characteristic coloration. There is no modulation
or true infinite freeze. Bright long presets can ring and full-scale sustained
inputs can engage protective state/output clipping. Physical CPU load, internal
RAM headroom under the complete stack, USB latency/continuity and long-duration
board execution remain **NOT-RUN** until independently executed. All DSP code is
original to this specimen; no external reverb implementation was copied.
