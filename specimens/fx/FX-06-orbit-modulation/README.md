# FX-06 — Orbit modulation

**Draft/HOLD · original DSP implementation · 48 kHz stereo PCM16 · physical USB streaming NOT-RUN.**

FX-06 is a stereo chorus, negative-feedback flanger and pitch-varying vibrato built around continuously modulated fractional delay. Three phase-offset voices per channel create the normal **Orbit chorus**; the right channel has its own phase offset. Other presets reduce the voice count to expose a metallic swept comb or opposing stereo pitch movement. The firmware's startup preset needs no control utility to make audible effects.

This is an independent specimen for [USB-FX-POPULATION-001, issue #24](https://github.com/techrote/USBaudio-ESP32S3/issues/24). Its comparison question is how linear and four-point cubic interpolation trade host computation for delayed-waveform accuracy. It does not claim a matched-quality acceleration win. No external hardware, radio, cluster, DAW plug-in or shared effects runtime is required.

## Source and reproduction

[dsp.hpp](dsp.hpp), [sine_table.hpp](sine_table.hpp), numerical tests and study are original code for this repository, covered by the scoped [MIT license](LICENSE); no upstream DSP source was copied. Firmware dependencies retain their own licenses. The sine table contains `sin(2*pi*i/256)` rounded to float32, with exact cardinal values. The engine's public interface is `fx06::Engine`, `set_params(Params)`, `set_preset(unsigned)`, `set_bypass(bool)`, `reset()` and `process(const int16_t*, int16_t*, size_t stereo_frames)`.

Run from this directory:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off tests.cpp -o /tmp/fx06-tests
/tmp/fx06-tests
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off study.cpp -o /tmp/fx06-study
/tmp/fx06-study /tmp/fx06-native-block-timings.csv
```

For address and undefined-behavior instrumentation:

```sh
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  -fsanitize=address,undefined -fno-omit-frame-pointer tests.cpp -o /tmp/fx06-san
ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 /tmp/fx06-san
```

LeakSanitizer could not finalize under the local environment's ptrace. The local address/undefined-behavior run passed with `detect_leaks=0`; leak checking remains unqualified locally. The failed attempt and successful scope are preserved in [local execution provenance](evidence/local-execution.json). Hosted CI can execute leak checking where supported.

The independent [firmware](firmware/) project pins ESP-IDF 5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, `espressif/usb_device_uac ==1.3.2` and `espressif/tinyusb ==0.19.0~3`. Export that IDF environment and run `bash firmware/build.sh` or `firmware/build.cmd`. Linux `FX_PRESET=2 bash firmware/build.sh` selects vibrato at startup. The provisional transport lineage is TRN-01 `4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073`; exact later build and descriptor outcomes are in the population's qualification index. Compilation is not USB streaming proof.

## Presets

| Index | Name | Voices | Delay / depth | LFO rate | Feedback | Character |
|---|---|---|---|---|---|---|
| 0 | Orbit chorus | 3 | 15.5 / 4.5 ms | 0.43 Hz | +0.16 | Broad moving stereo texture, wet 0.42, right phase +0.25 cycle. |
| 1 | Metal ribbon flanger | 1 | 2.6 / 2.15 ms | 0.19 Hz | -0.58 | Deep, slowly swept comb, wet 0.5, right phase +0.33 cycle and modest cross feedback. |
| 2 | Stereo drift vibrato | 1 | 11 / 0.68 ms | 2.7 Hz | 0 | Fully wet pitch movement, opposed stereo phases, cubic interpolation. |

The optional USB HID adapter exposes preset/bypass/reset selection. Fine parameters are available in the typed DSP API and can be chosen in source; a live protocol for every fine control is not claimed. The default firmware remains useful without HID. Audio stays on ordinary UAC endpoints.

## Parameters and transitions

| Parameter | Accepted range | Meaning |
|---|---|---|
| `base_ms` | 0.25 to 25 ms | Centre delay time. |
| `depth_ms` | 0 to `min(12, base_ms-0.125)` | Sinusoidal delay excursion. The shortest possible delay remains at least six sample frames. |
| `rate_hz` | 0 to 8 Hz | Common phase oscillator rate. Voices have separate phase offsets; they are not independent-rate oscillators. |
| `stereo_phase` | 0 to 0.999999 cycles | Right-channel modulation phase relative to left. |
| `feedback` | -0.72 to +0.72 | Negative feedback changes comb polarity and coloration. |
| `cross_feedback` | 0 to 1 | Convex blend of same-channel and opposite-channel feedback. Normal chorus and vibrato use 0. |
| `wet` | 0 to 1 | Linear wet/dry blend; output gain still applies at zero wet. |
| `damping` | 0 to 0.95 | Feedback one-pole memory, 0 unfiltered. |
| `input_gain`, `output_gain` | 0 to 1 | History-input and final mix gains, normally 0.8. |
| `voices` | 1 to 3 | Number of delay taps per channel. The wet sum is divided by voice count. |
| `interpolation` | `linear` or `cubic` | Two-tap linear or four-tap Catmull-Rom interpolation. |

Finite out-of-range controls clamp; nonfinite controls use safe defaults. Scalar parameters use a common one-pole coefficient 0.0015 (~13.9 ms). Because base and depth use the same smoothing, the causal minimum-delay margin is retained during transitions. A time change creates intentional pitch movement. Integer voice count and interpolation changes take effect immediately; select those while stopped or reset at a block boundary. The USB preset adapter resets stream state on preset change, rather than claiming seamless live automation.

Control calls, resets and processing require one serialized audio-task owner. The engine does no callback allocation, I/O or locking. Exact in-place processing is supported; partial input/output overlap is not. Reset clears all audio history/damping state and restarts the LFO at phase zero, retaining selected parameters. Bypass copies all PCM16 samples exactly. Both bypass transitions clear history to prevent stale tails; transitions may click if switched mid-waveform, so use silence or host fades.

## Numerical and computational design

Two contiguous 2048-element float histories use **16384 bytes**. The maximum base-plus-depth is 37 ms, or 1776 frames; the history also accommodates all cubic neighbour reads. A 257-entry float32 sine table occupies **1028 bytes of read-only storage**. A wrapping unsigned 32-bit phase accumulator avoids unbounded float phase growth; interpolating the sine table gives continuous modulation without per-sample trigonometry. The increment is rounded to the nearest phase count. Tested 2 Hz modulation produces the expected ±2 Hz spectral sidebands.

Delay history and recursive state use scalar float32. PCM16 input is divided by 32768; output uses nearest rounding with ties away from zero and explicit saturation. History writes clamp at ±0.98; history, damping and control states below 1e-20 are flushed to zero to avoid persistent subnormal tails. The feedback blend is convex and its magnitude is limited to 0.72. Cubic interpolation can overshoot between stored samples, so it is not treated as a unity-gain operation; explicit history limiting retains a bounded state even for full-scale, rapidly changing controls. This limiter can be audible under pathological sustained input.

Complexity is O(frames × voices), with at most three voices per channel. Linear mode reads 12 delay-history samples per stereo frame at three voices; cubic reads 24. Each frame also has six interpolated LFO lookups, two feedback/damping updates, scalar smoothing, two history writes and two PCM conversions. There is no FFT, heap allocation or run-time trigonometry in the process loop. No S3 packed-float SIMD claim is made.

The measured native object size is **16512 bytes**; use the target ELF receipt for the S3 ABI's exact size. Two caller-owned 48-frame stereo PCM16 working blocks add **384 bytes**. USB queues/task stacks are accounted separately. Internal RAM is the intended default; PSRAM is neither required nor assumed. Small history alone does not prove the full firmware has adequate heap or deadlines.

## Executed qualification and retained limitations

The [numerical suite](evidence/native-tests.json) records **27 checks**, including every PCM16 code per channel under bypass, analytic linear/cubic impulse weights, signed feedback decay, independently calculated variable-delay sinusoid bounds, measured sidebands, stereo phase motion, three-voice distinction, channel isolation, arbitrary block sizes, in-place equality, reset, subnormal-state rejection and invalid-control stress. The [sanitizer receipt](evidence/sanitizer-tests.json) repeats the numerical workload with address/undefined-behavior instrumentation, with the leak limitation above.

At a 2 kHz tone, 2 Hz modulation and 0.2 ms depth, the linear engine differed from an ideal continuously delayed sine by at most **85.57 PCM counts** on amplitude 10000. This passes the independent interpolation-curvature bound, not an identity tolerance. Its RMS error was **46.27 counts**. The unrelated +7 Hz bin had only **0.00331 PCM** sinusoidal amplitude while each intended ±2 Hz sideband exceeded **4908 PCM**; this verifies actual modulation rather than just exposed control names.

The [interpolation study](evidence/native-study.json) uses a constant 480.5-frame delay and an independent continuous sine reference. It preserves the negative result that neither option reconstructs an ideal fractional delay at high frequency:

| Tone at 48 kHz | Linear RMS error, PCM | Cubic RMS error, PCM | Linear gain | Cubic gain |
|---|---:|---:|---:|---:|
| 1 kHz | 18.08 | 0.336 | 0.99787 | 0.99998 |
| 6 kHz | 645.57 | 71.73 | 0.92392 | 0.99155 |
| 12 kHz | 2485.28 | 985.28 | 0.70711 | 0.88388 |

Cubic was more accurate for these three cases and slower in the separate native three-voice benchmark. The benchmark uses five one-second trials and 64-frame calls; its 3750 observations per mode include clock overhead and host scheduling. Raw samples can be regenerated with `study.cpp`. Native nanoseconds do not predict S3 execution, USB deadline admission or an optimal interpolation choice for every signal. Highly time-varying delay can create sidebands/aliasing; neither interpolation mode is a general bandlimited variable-rate resampler.

## Later physical evaluation

Route ordinary 48 kHz stereo host playback to the FX-06 USB playback endpoint and record its capture endpoint. Start with low monitoring gain. Audition stereo sustained notes for chorus, noise/percussion for flanger and a steady sine or melodic note for vibrato. Compare to the provided native/offline reference WAVs, which are not USB captures. Preserve both channels so the stereo phase behavior is audible. Verify reset/reconnect silence and bit-exact bypass only through an identified format-preserving route.

No device was accessed, reset or flashed. Physical Windows enumeration, accepted endpoints, duplex integrity, stream lifecycle, CPU and heap margins, latency, dropout behavior and sustainable real-time load remain **NOT-RUN**. Coordinate exclusive board use with USB-UAC-001R and follow its existing backup/recovery procedure before owner evaluation. This implementation remains Draft/HOLD and does not authorize merge or hardware changes.
