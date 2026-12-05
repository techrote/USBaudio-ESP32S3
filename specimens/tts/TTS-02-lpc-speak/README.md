# TTS-02 LPC-SPEAK

**Issue:** #29 (`TTS-FOUNDRY-001`)
**Status:** BUILD-QUALIFIED / HOST-QUALIFIED at candidate `fa5b480` (13/13 exact-head hosted checks, including pinned ESP32-S3 builds; see [PR #30 checks](https://github.com/techrote/USBaudio-ESP32S3/pull/30/checks)). Physical UAC/CDC enumeration, capture continuity, timing, reconnect and speech audition remain NOT-RUN. Draft/HOLD.

## Hypothesis

A compact predictive speech representation can trade a small table of phonetic parameters and an all-pole filter for lower synthesis complexity while retaining a character distinctly different from explicit formant synthesis.

## Implementation

`lpc_speak.c/.h` is portable C11. Each phonetic class selects an original eight-coefficient reflection-vector plus energy, voiced/noise excitation and pitch parameters. Coefficients are interpolated toward the next phone and converted by step-up recursion into a stable all-pole filter. Excitation is generated procedurally; no recorded diphone corpus is included. Rate, pitch, stress and four voice registers are adjustable. The engine is heap-free and bounded.

The firmware wrapper uses the same comparison transport profile as MICROVOX: UAC2 capture at 48 kHz stereo PCM16 plus CDC text/phoneme control. The shared frontend/transport are comparison fixtures, not mandatory architecture for future TTS specimens.

## Build / native audition

```sh
python3 tools/tts/run_native.py --compiler gcc --flags='-O2' --out out/tts
out/tts/render_tts --engine lpc --text 'Predictive machine speech.' --out lpc.wav
```

Target, inside an ESP-IDF 5.5.6 environment:

```sh
bash specimens/tts/TTS-02-lpc-speak/firmware/build.sh
```

## Provenance / limitations

The current candidate advertises VID/PID `303A:80C2`, a repository-local provisional test identity. The target receipt validates the compiled descriptor; this is not an external USB allocation or a physical enumeration claim.

The LPC parameter vocabulary and synthesis implementation are original mission code, not coefficient extraction from copyrighted recordings. TinyUSB is an upstream dependency with its own MIT license. This is a compact experimental predictive synthesizer, not a claim of state-of-the-art LPC analysis/resynthesis. Human intelligibility, target timing, UAC continuity, heap/stack and long-duration operation are NOT-RUN pending physical authorization.
