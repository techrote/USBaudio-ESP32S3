# FX-05 — Stereo feedback delay

**Draft/HOLD · original DSP implementation · 48 kHz stereo PCM16 · physical USB streaming NOT-RUN.**

FX-05 turns incoming stereo audio into warm slapback, separated stereo echoes or a slowly evolving cross-feedback field. Each channel has an independently adjustable fractional delay. A convex stereo feedback matrix and a one-pole damping filter let repetitions move between channels and lose high-frequency energy. The normal firmware starts in **Stereo echo** and processes useful audio without a control application.

This is an independent implementation under [USB-FX-POPULATION-001, issue #24](https://github.com/techrote/USBaudio-ESP32S3/issues/24). It does not redefine the older FX-02 candidate brief. The comparison question is whether PCM16 delay history can preserve useful repeat fidelity while halving persistent history memory relative to float storage. No radio, external codec, wiring, cluster, DAW plug-in or shared DSP runtime is required.

## Source and build

The algorithm, numerical conversion, feedback matrix and test code in this directory are original repository code, covered by the scoped [MIT license](LICENSE); no external DSP implementation was copied. Firmware dependencies retain their own licenses. [dsp.hpp](dsp.hpp) is self-contained C++17. It exposes `fx05::Engine`, with constructor, `set_params(Params)`, `set_preset(unsigned)`, `set_bypass(bool)`, `reset()` and `process(const int16_t*, int16_t*, size_t stereo_frames)`. The optional `FloatEngine` differs only in delay storage. It is a native comparison implementation, not an assertion that this SuperMini has PSRAM or enough internal RAM for that variant.

Build and run the numerical suite from this directory:

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off tests.cpp -o /tmp/fx05-tests
/tmp/fx05-tests
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off study.cpp -o /tmp/fx05-study
/tmp/fx05-study /tmp/fx05-native-block-timings.csv
```

AddressSanitizer and UndefinedBehaviorSanitizer:

```sh
g++ -std=c++17 -O1 -g -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
  -fsanitize=address,undefined -fno-omit-frame-pointer tests.cpp -o /tmp/fx05-san
ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 /tmp/fx05-san
```

The local execution environment runs under ptrace, so LeakSanitizer could not finalize. Its failed attempt is recorded in [local execution provenance](evidence/local-execution.json). The completed local address/undefined-behavior run uses `detect_leaks=0`; it is **not** a leak-check pass. Hosted qualification may run LeakSanitizer separately where supported.

The independent ESP-IDF project is [firmware](firmware/). Use ESP-IDF 5.5.6 at commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, export its environment, and run `bash firmware/build.sh` or `firmware/build.cmd`. Linux `FX_PRESET=1 bash firmware/build.sh` chooses a different startup preset. `FX_PRESET` is 0, 1 or 2. The component lock pins `espressif/usb_device_uac ==1.3.2` and `espressif/tinyusb ==0.19.0~3`. The provisional transport lineage is TRN-01 source `4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073`; descriptor/build/adapter receipts and later source corrections belong to the population qualification index. **A successful target build does not establish USB enumeration, audio continuity or S3 processing capacity.**

## Sound and presets

| Index | Name | Left / right time | Feedback / cross fraction | Wet | Character |
|---|---|---|---|---|---|
| 0 | Stereo echo | 245 / 367 ms | 0.48 / 0.65 | 0.33 | Separate repeats with gradual stereo migration; normal startup. |
| 1 | Slapback | 82 / 111 ms | 0.17 / 0.12 | 0.25 | Short, restrained doubling for percussion and dry instruments. |
| 2 | Evolving cross echo | 517 / 643 ms | 0.76 / 0.84 | 0.39 | Longer, darker repeats that interact across channels; reduced input/output gains. |

The firmware offers preset, bypass and reset controls through its optional HID adapter. The fine parameters below are the typed DSP API and can be selected in source; no live knob protocol for every parameter is claimed. Exact HID commands and ordinary Windows routing are documented by the population's transport/control instructions.

## Parameter contract

| Parameter | Accepted range | Meaning |
|---|---|---|
| `left_ms`, `right_ms` | 1 frame (0.0208333 ms) to 682.625 ms | Independent delay lengths. No tempo clock is required. |
| `feedback` | 0 to 0.86 | Overall recurrence gain; maximum magnitude of the stereo feedback matrix is bounded by this value. |
| `cross_feedback` | 0 to 1 | 0 feeds each channel back to itself; 1 sends each repeat to the other channel. Intermediate settings are convex mixtures. |
| `wet` | 0 to 1 | Linear wet/dry blend. `wet=0` still applies output gain; use bypass for exact identity. |
| `damping` | 0 to 0.98 | Feedback low-pass pole. 0 is unfiltered; higher values darken successive repeats. For nonzero pole, the corresponding exponential decay rate is `-log(pole)*48000/(2*pi)` Hz; this is not an exact digital -3 dB cutoff. |
| `input_gain`, `output_gain` | 0 to 1 | Gain into the delay history and final wet/dry output gain. Normal startup uses 0.8 for each. |
| `interpolation` | `linear` or `nearest` | Linear is normal. Nearest is an explicitly lower-resolution timing comparator. |

Nonfinite values revert to documented defaults and other out-of-range values clamp. Delay changes slew by at most 0.25 frames per audio frame; pitch moves during the transition, like changing tape speed. Scalar gain/mix/feedback/damping controls use a 1000-sample one-pole transition (~20.8 ms). Changing interpolation is immediate; select it while stopped or reset at a block boundary. Preset changes in the provisional USB adapter reset the stream state rather than promise uninterrupted automation.

All controls and `reset()` must be serialized with `process()` by the same audio task. The engine performs no allocation, I/O or locking in `process()`. Exact in-place processing is supported; partially overlapping buffers are not. `reset()` clears history and filter memory, keeps the selected controls, and snaps smoothing to those controls. It is a bounded 32768-frame history clear, not an interrupt handler. Bypass is bit-exact copy of both PCM16 channels; either bypass transition clears the tail so that re-engagement cannot resurrect old audio. Immediate bypass switching can create a discontinuity; switch during silence or use host fades.

## Numerical design and resource cost

Stereo history is two contiguous 32768-element PCM16 arrays: **131072 bytes**. Each stored sample represents its integer divided by 32768; scalar float32 handles interpolation, damping and mixing. Output conversion rounds to nearest with ties away from zero, then saturates to `[-32768,32767]`. History conversion truncates toward zero after clamping to normalized ±0.98. This prevents unbounded state under full-scale sustained input and avoids nearest-rounding feedback limit cycles. A one-PCM-count deadband is applied in both storage variants. The storage experiment therefore compares the compact truncating representation with float history using the same surrounding DSP.

The convex interpolation/filter/cross-feedback stages do not increase the maximum state magnitude; feedback is at most 0.86 before the explicit limiter. Damping and control states smaller than 1e-20 are explicitly zeroed to prevent persistent subnormal tails or controls; this is far below one PCM16 count. Loud sustained signals can still drive the limiter and intentionally alter the timbre. The output saturator is a final numeric bound, not a transparent mastering limiter. Default mix and gains leave conservative headroom.

Complexity is O(frames), independent of selected delay length. Per stereo frame, the linear mode reads four history values and writes two; it adds interpolation, two damping recurrences, a two-by-two feedback mix, two history conversions and two output conversions. Scalar control interpolation runs per sample. No desktop-style float SIMD or S3 speedup is claimed. The measured 64-bit native object size is **131176 bytes**; target ABI size is taken from the target ELF receipt. Caller input/output blocks are additional: two 48-frame stereo PCM16 blocks require **384 bytes**. The USB adapter's queue/tasks are separately accounted for.

`FloatEngine` history is **262144 bytes**, plus metadata. It is a useful optional PSRAM candidate only after identifying a board with supported PSRAM and explicitly placing the object there; no PSRAM allocation, contention result or PSRAM-equipped-board assumption is shipped here. Native timing cannot choose the faster storage placement on an S3.

## Executed native evidence

The [numerical receipt](evidence/native-tests.json) records 26 checks, including all 65536 PCM codes in each channel under bypass, independent impulse timing, exact geometric feedback, ping-pong routing, analytic damping response, fractional delay response, bounded delay slew, stereo isolation, segmentation/in-place equality, invalid controls, ring wrap, resets, subnormal-state rejection and maximum-feedback decay to exact silence after 120 seconds of native sample processing. [Sanitizer receipt](evidence/sanitizer-tests.json) repeats this workload with address and undefined-behavior instrumentation. These are native/offline results, not physical audio captures.

The [matched storage study](evidence/native-study.json) uses 288000 stereo frames at 48 kHz, seeded deterministic stereo material, preset 2, five trials and 64-frame calls. The PCM16 and float32 history versions produced a maximum difference of **1 PCM count**, RMS difference **0.4364 count**, and signal-to-difference ratio **69.82 dB** for this workload. This is precision comparison against the float-storage result, not device SNR, analog noise or a universal perceptual guarantee. The PCM16 history saves exactly 131072 bytes. Native timing varies across executions and smaller storage is not reported as a CPU optimization.

The [retained failed regression](evidence/negative-nearest-feedback-limit-cycle.json) shows why history quantization changed. Nearest rounding sustained a **3-PCM-count** state after 120 native seconds at feedback 0.86 and maximum delay, despite a one-count deadband. History truncation repaired this without relaxing the exact-silence gate. Output rounding and all sample-exact bypass behavior remain unchanged.

Native timing summaries and raw timing CSV generation are in `study.cpp`. They include clock-call overhead, have no core pinning, and are affected by host scheduling; p95/max are observations from that execution, not worst-case deadlines. Linear half-frame interpolation loses high-frequency amplitude: the 12 kHz test at 48 kHz measured gain **0.707107**. Nearest interpolation preserves tone magnitude but quantizes time and can step during modulation. Neither alternative is a bandlimited fractional-delay reconstruction.

## Owner evaluation and remaining gates

Use ordinary host playback routed to the specimen's USB playback endpoint and capture its recording endpoint in a 48 kHz stereo session. Begin at a low monitoring level and audition the native reference WAVs before any hardware test. For a chosen preset, compare a short pulse, stereo-distinct notes and sustained audio against the matching offline render. Preset 2 needs a longer capture window to include its tail. Check bypass with exact PCM patterns only when the Windows route is format-preserving; shared-mode gain/resampling can invalidate an otherwise correct comparison.

No board was accessed or flashed for this specimen. The two active SuperMinis remain allocated to USB-UAC-001R. Physical enumeration, endpoints admitted by Windows, actual duplex integrity, audio latency, stream interruption/restart, CPU tails, sustained capacity, heap/largest-block headroom and audible USB captures remain **NOT-RUN**. The owner must coordinate exclusive device access and retain the transport mission's backup/recovery procedure before a later firmware evaluation. Draft/HOLD is retained; no merge or physical modification is authorized by this implementation.
