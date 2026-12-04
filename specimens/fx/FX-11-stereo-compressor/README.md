# FX-11 — Stereo-linked compressor

Independent USB effects specimen for [issue #24](https://github.com/techrote/USBaudio-ESP32S3/issues/24). **Draft/HOLD.** The DSP, native numerical oracle, firmware build, compiled descriptors and Windows USB operation are separate qualification gates. Physical streaming is **NOT-RUN**; no board was accessed or flashed for this specimen.

**Question:** does a bounded, feed-forward compressor with one shared stereo peak detector provide useful level control while preserving stereo balance, and can its float32 PCM output stay within two PCM16 codes of an independent double-precision reference across a full-range deterministic stimulus?

The candidate is intentionally a no-lookahead peak compressor. It is a new dynamics processor beside FX-05 through FX-10; it does not modify or depend on another effect engine. The UAC adapter is a specimen-local copy of the population's pinned full-duplex transport pattern. Its USB and deadline behavior remain unqualified until physically measured.

## Presets and routing

| Index | Preset | Threshold | Ratio | Knee | Attack | Release | Makeup | Output |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | Glue compressor (default) | −18 dBFS | 4:1 | 6 dB | 10 ms | 180 ms | +3 dB | 0.70 |
| 1 | Punch bus | −22 dBFS | 5:1 | 3 dB | 35 ms | 90 ms | +5 dB | 0.54 |
| 2 | Fast safety | −9 dBFS | 12:1 | 2 dB | 0.5 ms | 60 ms | 0 dB | 0.65 |

Route a host application's stereo playback output to the FX-11 playback endpoint and its stereo recording input from the FX-11 capture endpoint. Device enumeration does not connect an application's tracks automatically. Start the host and interface at a low level; disable software monitoring paths that could feed the captured signal back to the input. This is ordinary UAC audio and requires no plug-in, custom driver, external converter, Wi-Fi or second board. No ASIO or DAW-specific compatibility is claimed.

## Controls and DSP behavior

`fx11::Engine` in `dsp.hpp` processes interleaved signed PCM16 stereo at **48 kHz**. `process(input, output, frames)` supports exact in-place operation and arbitrary complete-frame segmentation. Buffers may not partially overlap. A zero-frame call is a no-op; null pointers are ignored. Control changes, reset and processing must be serialized by the processing owner.

| Parameter | Accepted range | Default | Meaning |
|---|---:|---:|---|
| `threshold_db` | −48 to −3 dBFS | −18 | Level at which compression starts |
| `ratio` | 1:1 to 12:1 | 4:1 | Above-threshold input dB per output dB |
| `knee_db` | 0 to 18 dB | 6 | Soft-knee width; zero selects hard knee |
| `attack_ms` | 0.1 to 100 ms | 10 | Envelope response while linked peak rises |
| `release_ms` | 10 to 1000 ms | 180 | Envelope recovery while linked peak falls |
| `makeup_db` | 0 to +18 dB | +3 | Gain on the compressed path |
| `mix` | 0 to 1 | 0.85 | Compressed-path blend; zero is the uncompressed path |
| `output` | 0 to 1 linear | 0.70 | Final gain before PCM conversion |

One peak detector uses `max(abs(left), abs(right))` for each stereo frame. That detector drives one envelope and one gain for both channels; a loud signal on either side therefore compresses the other side by the same amount. Attack and release coefficients are calculated when parameters change. Threshold, ratio, knee, makeup, mix and output glide toward their requested values with a 10 ms one-pole. Changing attack/release takes effect immediately; callers should serialize controls with processing. Nonfinite values fall back to documented defaults, finite values clamp to the ranges above, and invalid preset indices select preset 0.

The detector converts its smoothed peak to dBFS. For a hard knee, the reduction above threshold is `-(1 - 1/ratio) * (level - threshold)`. A soft knee uses the continuous quadratic segment over half the configured knee width and joins the uncompressed and constant-ratio regions continuously. Makeup gain is added after this reduction; wet/dry and output controls follow. The sample loop currently evaluates one `log10` and one `exp2` per 48 kHz stereo frame; their ESP32-S3 callback cost has not been measured and may dominate the small state update. Native host timing cannot establish target capacity.

This is peak detection without lookahead: the first samples of a transient can pass before the envelope rises. It does not promise brick-wall limiting, loudness normalization or true-peak control. PCM output is hard-saturated to `[-32768, 32767]` with nearest rounding and ties away from zero; excessive makeup or output settings can clip but cannot wrap. All three shipped presets retain at least 3% digital peak headroom for a full-scale attack burst, including the first sample before the detector responds; the regression suite checks both settled presets and preset transitions. Custom control combinations can still clip, but always saturate rather than wrap. Exact hard bypass uses `memmove` and preserves all PCM16 bit patterns. `mix=0, output=1` also reproduces PCM16 samples exactly, while bypass avoids the detector entirely.

## Native numerical oracle and reproduction

`reference.hpp` is an independent double-precision renderer. It computes the detector and soft-knee transfer in the power/dB domain using `10*log10` and `pow(10, dB/20)`; production uses float amplitude dB and `exp2`. Tests compare a deterministic full-range stereo vector against this separate formulation and require at most two PCM codes of error. They also cover every PCM16 code in bypass, exact zero-wet identity, stereo-link gain, attack and release, silence, reset and segmentation invariance, control sanitization, full-range saturation, and curve joins.

From the repository root, the population runner executes all registered native suites and source-specific firmware adapter tests:

```sh
python3 tools/fx_population/run_native.py --compiler g++ --flags='-O2' --out /tmp/fx-native --audio
```

With ESP-IDF v5.5.6 at commit `880a203ae603d08a94d06aa01e0d6761958e5e9e` and the committed component lock:

```sh
cd specimens/fx/FX-11-stereo-compressor/firmware
idf.py set-target esp32s3
idf.py build
```

Windows uses `build.cmd`; Bash uses `build.sh`; both verify the active ESP-IDF checkout has the pinned commit before building. The target audit checks the linked ELF descriptor identity/endpoints, compiled USB budget and state sizes. The hosted population workflow separately audits lifecycle hook call sites and assembles native/offline audition evidence. A successful build or host renderer run is not USB execution.

## Hardware profile and qualification boundary

- Target: ESP32-S3, full-speed native USB, UAC2, 48 kHz stereo PCM16 playback and capture, plus optional vendor HID controls.
- Audio sample data uses ordinary UAC endpoints. HID is optional control/diagnostic only; host audio does not depend on it.
- USB VID/PID: `303A:80FB`; product string: `FX-11 Stereo Compressor`; serial is generated locally by firmware from the device MAC.
- ESP-IDF 5.5.6 and `espressif/usb_device_uac` 1.3.2 / `espressif/tinyusb` 0.19.0~3 are pinned. The dependency lock and compile-time configuration are specimen-local. No PSRAM or radio is required.
- Native reference and target build evidence do not establish Windows enumeration, host playback/capture, duplex continuity, callback deadlines, latency, clock drift, physical output level, suspend/resume or reconnect. Every physical USB gate is **NOT-RUN** for this image.

Before any later owner evaluation, select this product explicitly in the host, confirm 48 kHz stereo PCM16, start at low host volume, record the loopback, verify the selected USB identity, test all three presets and exact bypass, then stop/restart and reconnect. Follow the repository's specimen contract for current board identity and authorization. No installer or automatic flash is included.

The specimen-local [Windows host qualifier](host/windows_qualifier/README.md) provides an offline build/self-check plus an explicitly selected, simultaneous WASAPI render/capture evaluator with raw PCM retention, an independent strict reference and optional FX-11 HID freshness check. The offline build and negative checks pass; the evaluator has not enumerated endpoints or streamed to hardware in this source campaign. Windows endpoint streaming, FX-11 VID/PID association, HID control freshness, physical USB behavior and all other physical gates remain **NOT-RUN** until an owner runs the documented evaluator on the intended device.

## Provenance and disposition

The DSP and independent oracle are new C++17 source under MIT terms. The specimen-local UAC adapter and descriptors retain the upstream notices present in the copied Espressif/TinyUSB-derived files; dependencies remain pinned and unmodified. The only claim from this implementation is the scope of the executed native and build receipts. Physical USB behavior, on-target timing and sustainable full-duplex processing remain **NOT-RUN**. Keep this specimen Draft/HOLD pending review and any separately authorized physical evaluation.
