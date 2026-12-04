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
