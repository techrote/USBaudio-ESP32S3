# DSP-03 / RAG-S3-ACCEL-001 — independent computational specimen

**State:** implemented research candidate; Draft/HOLD. Physical NOT-RUN. This is a portable opt-in library and benchmark, not a streaming UAC device or mandatory framework. No USB descriptors, network, radio, CYD or FM-1 dependencies. Scope: matched numerical kernels and isolated single-core throughput. Reference issue #8; baseline [Diviner PR #7](https://github.com/techrote/cyd-diviner/pull/7) is physically reported scalar work, not measured speedup of this specimen.

## Build and tests

Host, GCC or Clang GNU driver (Linux or MinGW/WSL on Windows):
```sh
cmake -S . -B build-host -DCMAKE_BUILD_TYPE=Release
cmake --build build-host
ctest --test-dir build-host --output-on-failure
./build-host/s3_accel > host-results.csv
python spectral_oracle.py > spectral-results.json
python budget.py --sample-rate 48000 --block 64 --reserve 0.5
```
The benchmark excludes allocation/table setup; reset state for labelled cases is included, FFT includes input copy, vendor FFT includes bit reversal. Stateful blocks repeat the stimulus with persistent state where labelled. 8 warmups, 101 repetitions; nearest-rank p50/p95/p99/max. The original v0.1 summary-only export is superseded on the convergence branch: RAW rows preserve all 101 paired observations per workload before sorting, with cycles or NA. Independently replay with research/rag-convergence-001/trace_verify.py from repository root. Physical capture provenance remains separate. Observer empty case is measured, never blindly subtracted. No fast-math; contraction disabled in local C++ (vendor assembly can fuse operations). Host clocks and machine code do not establish Xtensa behavior.

Pinned target: ESP-IDF v5.4.2 commit f5c3654a1c2d2a01f7f67def7a0dc48e691f63c0; recommended Xtensa toolchain esp-14.2.0_20241119; ESP-DSP v1.6.0 commit 3a8bade3e4f702770cc8e9ff22329c803acea51b. Both upstream projects Apache-2.0; no vendor source vendored. Record actual compiler and installed tools, SDK config and source SHA. CI workflow builds only and retains ELF/map/size/disassembly/hash receipts.

From the pinned ESP-IDF environment:
```sh
git clone --branch v1.6.0 --depth 1 https://github.com/espressif/esp-dsp.git esp-dsp
git -C esp-dsp rev-parse HEAD
export ESP_DSP_PATH="$PWD/esp-dsp"
idf.py -C firmware set-target esp32s3
idf.py -C firmware build
idf.py -C firmware size
xtensa-esp32s3-elf-objdump -d -C firmware/build/s3_accel_benchmark.elf > target-disassembly.txt
```
The default configuration is internal RAM, CPU0 at configured 240 MHz. For an identified compatible quad PSRAM board only, use a fresh separate build directory and config, e.g. from firmware directory set SDKCONFIG_DEFAULTS to "sdkconfig.defaults;sdkconfig.psram-quad.defaults" using CMake -D, with IDF_TARGET=esp32s3; verify resulting sdkconfig before use. Do not select the quad profile for octal or no-PSRAM boards. The PSRAM mode is optional, 40 MHz, not a proxy for the previously reported Diviner configuration.

## Numerical witnesses

Seed xorshift32 23063, 16-bit bounded input, 32–512 block lengths, arbitrary tail sizes for dot, 32 modal states, 64-tap FIR, 1024-sample delay and 64×48 cellular grid. Long state: 48,000 oscillator/PM samples, 48,000 filter samples with finite drive then silence, 8,192 modal/delay/dynamics samples. Direct DFT, double recurrence, exact Q15 product accumulations, coherent centroid/Parseval, known Life oscillator, and independent analytic Python study. One sample rate interpretation is 48 kHz; kernels themselves use normalized coefficients/phase.

See [RAG acceleration note](../../../docs/rag/S3-ACCELERATION-001.md). This is research coverage, not arbitrary input validation. Inputs must meet header contracts; coefficients stable and finite; no arbitrary dynamic modulation, nonlinear resonant ladder or general fractional-ratio antialias SRC yet. Linear interpolation is not a general-purpose SRC. Tanh approximation intentionally has different transfer curve and is not interchangeable in a quality-neutral ranking.

## Manual physical protocol (authorization required)

Do not flash automatically. Identify board/module revision, PSRAM type/capacity, native USB versus UART bridge, COM port, existing image and approved recovery method. Save approved prior firmware backup/restore instructions outside Git; do not publish unique MAC or private dumps. Build and retain exact ELF, binaries, hashes, sdkconfig, flasher_args and toolchain receipt. If owner authorizes flashing, use the documented SDK flasher for the selected port only, then capture serial monitor text at configured console baud (typically 115200) to a file on Windows. No audio or analog wiring required for this specimen. The baseline bench runs once after boot; wait for SUMMARY and END. If reset/watchdog/FAIL/missing END, retain the failed log. Restore only the explicitly approved prior image.

Use `python capture.py raw-serial.txt target-results.csv`, retain raw unmodified capture, and `python budget.py --capture target-results.csv --block 64 --reserve 0.5 --kernel osc_float:8 --kernel biquad_df2_aes3_reset:2`. The capture validator requires the target schema and complete deterministic `qualify.cpp` benchmark inventory. It pins and validates each `QUALITY` ID multiplicity, ordered observation count and tolerance, plus each `CHECK` ID multiplicity and threshold against `qualify.cpp` (including looped AES3/FFT gates and one `memory_dot_numeric` check per allocated memory region/size pair). Tests check source gate/report multiplicities across the qualifier's explicit loops. The validator also requires all 101 ordered raw observations per workload, exact recomputation of nearest-rank elapsed-time and cycle percentiles, paired CHECK/QUALITY values and status, consistent check/failure counters, and a complete `SUMMARY`/`END`. Each memory region/size must either produce both expected benchmarks or one explicit `allocation_unavailable` SKIP; each explicit SKIP removes exactly one expected `memory_dot_numeric` check, and partially missing workload pairs are rejected. It writes the bounded META-to-END candidate CSV before semantic validation, so rejected captures that have valid record boundaries remain inspectable. Its success JSON receipt contains source-log and CSV hashes, but a log label cannot authenticate which board or firmware produced it. Record board alias, exact firmware hash, USB/UART port type, core/frequency/PSRAM settings, ambient conditions, three fresh boots, allocation skips and observed observer overhead. The parser enforces the CPU0 profile and 1 us timer resolution, including requiring every elapsed-time sample to be a multiple of 1 us. For capture-based budgets, the model uses the configured CPU frequency recorded in the capture; an explicit `--clock-mhz` must match it. Without a capture, the model defaults to 240 MHz. Wall time includes cycle observer, interrupts/preemption; raw cycle deltas are a distinct measure. Repeats on warm buffers, including region sweeps 4/16/64/256 KiB combined input working sets; skips are not zero or successes. No audio deadline or USB continuity gate in this isolated image.

Run the capture oracle's offline negative tests with `python tests/run_tests.py capture-tests.json`. The receipt is machine-readable. The target-shaped synthetic log includes repeated FFT QUALITY rows, target-pinned observation counts/tolerances and CHECK limits, the complete pinned target CHECK inventory (83 rows when one memory pair is skipped), and the full expected benchmark inventory; mutation cases alter source loop multiplicities, inflate limits, change QUALITY sample counts, remove workload or CHECK groups, and corrupt timing, quality, counters, order and boundaries. These tests do not add new physical DSP or USB measurements.

Follow-on physical stages: add matched cold/streaming working sets, compiler O2/O3 and auto-vectorization toggle on target, second core active control, actual UAC 48 kHz stereo duplex workload, then stress with network/graphics only for hybrid variants. Measure block start/end, missed deadlines, gaps, queue and xrun counts, p99.9/max and long-duration continuity; no sums of isolated tails as proof. No physical success until separately evidenced.
