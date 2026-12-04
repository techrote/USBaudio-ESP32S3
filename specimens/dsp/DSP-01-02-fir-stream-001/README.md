# DSP-01/02-FIR-STREAM-001 — matched float and Q15 FIR block workload

**State:** implementation candidate, Draft/HOLD. Native execution and target build are separate gates; physical execution, USB audio streaming and S3 timing remain NOT-RUN until the exact app is run on an identified board.

## Question

For one 64-tap low-pass FIR with a shared Q15-quantized coefficient vector, stereo PCM16 input and 48-frame blocks, how do scalar float32 and Q15 fixed point differ in PCM error, block cost and deadline behavior?

This is a matched DSP-01 / DSP-02 comparison for issue #8. It does not claim DSP-03 acceleration or a winner. It is not the DSP-04 dual-core/cache lane.

## Implementation and evidence

- src/fir.hpp contains the independent scalar kernels and a double reference. Q15 uses a signed 64-bit accumulator, nearest rounding with ties away from zero, and PCM16 saturation. Float scales PCM16 to [-1,1), accumulates float32, and rounds to PCM16.
- tests/test_fir.cpp checks coefficient normalization and symmetry, impulse response, long seeded stereo streams, chunk boundaries, all PCM16 input codes, bounded output, numerical error and host block-time percentiles.
- firmware/ is an independently buildable ESP-IDF app. It runs separate float and fixed phases on one uninterrupted 1 ms timer, each 3,000 blocks of stereo PCM16, 48 frames per timer release, with fresh state and independent left/right PRBS seeds reused across profiles. It reports kernel/service p50/p95/p99/max, sequence-correlated release timing, missed periods, profile-transition drops and stop-boundary releases, heap observations, raw FreeRTOS stack-watermark units, output checksum and a batched timer-call-pair estimate in nanoseconds that includes loop overhead. The task is pinned to core 1 at configured 240 MHz. No warm-up blocks are excluded, and the first measured block remains visible. Sorting and printing happen after timed blocks; the release sequence and timestamp are captured under one portMUX, timer shutdown waits for any in-flight callback, and timing storage is static. The app currently runs float before Q15; physical comparisons should repeat on a fresh boot with the order reversed.
- The coefficient vector is a symmetric, 64-tap Hamming-windowed low-pass with normalized Q15 sum 32768; both kernels consume the same integer coefficients. Its calculated gain is 1.00072 at 0.10 cycles/sample, 0.50038 at the 0.18 transition, and 0.0000863 at 0.25 cycles/sample; the C++ oracle checks broad response bounds. The workload is task-paced internal processing. It does not enumerate USB or use UAC, USB frames, a host period, an audio device clock, PSRAM or network traffic. Host timing is not S3 timing. A target build is not target execution.

## Reproduction

Host tests need C++17 GCC or Clang and no external library:

    g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off -Isrc tests/test_fir.cpp -o test_fir
    ./test_fir

CI runs GCC 14 O2/O3, Clang 18 O3 and Clang sanitizers. Artifacts retain compiler identity, flags, source identity, executable, JSON result and hashes.

Target build pins ESP-IDF v5.5.6 commit 880a203ae603d08a94d06aa01e0d6761958e5e9e, ESP32-S3, performance optimization and a 1 kHz FreeRTOS tick. It uses no third-party component:

    idf.py -C firmware set-target esp32s3
    idf.py -C firmware build
    idf.py -C firmware size

CI retains IDF/compiler identities, configuration, build log, ELF, map, app image, bootloader, partition table, flasher args and hashes.

## Physical owner evaluation

Do not flash automatically. Before an owner-run target measurement, identify the board/module and connector, confirm no other agent or process is using it, and follow its approved recovery procedure. Capture unedited serial output. Record board alias, app hash, toolchain receipt, log hash, cold-boot repetition, timing percentiles, missed periods, deadline misses, checksums and heap values.

Do not present the internal task workload as USB streaming evidence. Actual audio qualification requires a separately justified UAC integration with an independent continuity oracle and the real host configuration. This specimen does not implement that transport.

## Current status

- Native numerical/reference tests and host timing: local WSL Ubuntu 24.04 / GCC 13.3.0 O2, O3 and ASan/UBSan PASS; hosted GCC 14 O2/O3 and Clang 18 O3/ASan/UBSan each PASS with 227,540 checks and zero failures in [run 47386350941](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47386350941). Host oracle artifact: [15868206723](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47386350941/artifacts/15868206723).
- ESP32-S3 firmware build: PASS for the firmware source at PR head `6fcc2dd6024fa56588444fcae22844bb0452a542`, using ESP-IDF v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e` and Xtensa GCC 14.2.0. The app image is 190,016 bytes, SHA-256 `bf06988787f2eb70f86f2a7286f2a55f5971d2bc77bf08c89c90eb19a6e0157e`; build receipt and binaries are in [artifact 15868541477](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47386350941/artifacts/15868541477). Subsequent changes to this README and the RAG/catalog records do not modify firmware or tests.
- S3 execution and physical timing: NOT-RUN.
- UAC enumeration, USB streaming, playback/capture continuity, audio latency, suspend/resume and reconnect: NOT-RUN.
- DSP under USB, cache/PSRAM, thermal, observer and audio deadline comparisons: NOT-RUN.
