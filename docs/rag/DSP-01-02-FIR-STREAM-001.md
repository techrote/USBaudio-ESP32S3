# DSP-01/02-FIR-STREAM-001 — matched float and fixed FIR

**Status:** Draft/HOLD implementation. Local GCC 13.3 native tests pass; hosted exact-head builds are pending. Physical execution and USB Audio Class streaming are not claimed.

## Hypothesis and matched conditions

This candidate addresses issue #8's initial float/fixed comparison. One 64-tap low-pass uses a shared Q15-quantized coefficient vector. PCM16 stimuli, independent left/right seeds, 48-frame blocks, persistent state and block count are matched. Float32 and signed Q15 outputs are compared with a double reference using those same quantized coefficients.

The target program runs each profile independently on one uninterrupted timer at 48 kHz stereo, 48 frames per 1 ms release, with fresh state and independent left/right PRBS seeds reused across profiles. Task notifications wake the worker; a sequence counter and timestamp are published under one critical section, and sequence deltas account for elapsed periods without pairing notification counts to a newer release time. It reports per-kernel and per-task-service p50/p95/p99/max, sequence-derived missed periods, wake lateness, deadline misses, transition drops and stop-boundary releases, checksum, heap, raw FreeRTOS stack-watermark units and a batched timer-call-pair estimate in nanoseconds that includes loop overhead. It blocks until any in-flight timer callback is complete before final accounting and task deletion. The task is pinned to core 1 at configured 240 MHz. No initial block is excluded; reverse profile order in a separate physical run. It does not use UAC, USB frames, PSRAM or wireless traffic.

## Evidence boundary

- Native C++ execution is host evidence, not S3 timing.
- ESP-IDF compilation and image hashes are build evidence, not target execution.
- The target app is a task-paced internal workload, not USB audio streaming.
- Target measurements require an owner-authorized run with identified board and app hash tied to unedited serial output.
- USB-under-load, cache/PSRAM, thermal and actual audio-deadline comparisons remain NOT-RUN.

The specimen README gives reproduction and owner evaluation steps. CI stores exact compiler/build receipts, executable, target image, map, configuration and hashes. Update this note and the Draft PR with exact run links and SHAs after hosted execution.

## Exact-head hosted result

PR head `6fcc2dd6024fa56588444fcae22844bb0452a542` passed the host oracle and ESP32-S3 build in [workflow run 47386350941](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47386350941). GCC 14 O2/O3, Clang 18 O3 and Clang 18 ASan/UBSan each reported 227,540 checks, zero failures, float maximum error 1 LSB/RMS 0.384391, and exact Q15 output for all compared samples. The [host artifact 15868206723](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47386350941/artifacts/15868206723) retains compiler identities, host metadata, JSON results, executables and SHA256SUMS.

The target image was built from firmware source at PR head `6fcc2dd6024fa56588444fcae22844bb0452a542` with ESP-IDF v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e` and Xtensa GCC 14.2.0. `dsp0102_fir_stream.bin` is 190,016 bytes with SHA-256 `bf06988787f2eb70f86f2a7286f2a55f5971d2bc77bf08c89c90eb19a6e0157e`; the [ESP32-S3 build artifact 15868541477](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47386350941/artifacts/15868541477) retains the receipt, ELF, map, SDK configuration, bootloader, partition table, flasher arguments and hashes. This is build evidence only. Physical execution, UAC enumeration and USB-loaded DSP remain NOT-RUN. The first S3 workflow attempt failed before configuration because the container selected POSIX `sh` for a script using `pipefail`; the workflow now explicitly selects Bash and the exact-head rerun passed. The failed first run is retained at [47384126150](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47384126150).
