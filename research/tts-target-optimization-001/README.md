# TTS target optimization 001 — portable kernel comparison

**Status:** research candidate / GCC, Clang, and native Windows host comparisons plus integrated firmware builds / Draft-HOLD. Target firmware execution, USB streaming, physical audio, and board resource measurements are **NOT-RUN**.

This issue-scoped harness answers one narrow optimization question before any firmware change: can replacing the per-sample `tanhf` calls in MICROVOX and LPC-SPEAK with a small, linearly interpolated Q1.15 table reduce render time while keeping the generated audio close to the exact PR #30 float implementation?

## Exact reference and corpus

The production sources are checked out by commit, not copied into this research directory:

| Reference | Identity |
| --- | --- |
| Repository / PR | `techrote/USBaudio-ESP32S3`, PR #30 |
| Exact current reference commit | `56f01b9a0a1a11b73469cc58bc196d736e70adf3` |
| Source manifest | [`source_manifest.json`](source_manifest.json) |
| Input vectors | `tools/tts/corpus.txt` and `tools/tts/comparative_corpus.json` from that same commit |

The runner rejects a different commit or changed pinned source blobs, hashes the two corpus files, and records both per-file hashes and a combined corpus identity. The float build compiles those reference translation units unchanged. The candidate build uses the same files and redirects unresolved `tanhf` calls at link time with GNU ld `--wrap=tanhf` to the research-only `__wrap_tanhf` function; no preprocessor substitution changes system or production declarations.

## Candidate

`tanh_q15.c` contains a 513-entry signed Q1.15 table spanning `[-8, 8]` at `1/32` spacing, with linear interpolation and explicit saturation outside the table. The table is generated deterministically with Python's standard-library `Decimal` implementation. Its storage is 1,026 bytes, excluding code and alignment.

This is a research substitution for the nonlinear saturation primitive. It does not change or copy either engine, alter the transport, or claim that a desktop speedup predicts S3 performance. No result from this harness is sufficient to promote the candidate into target firmware.

## Method and evidence

- Each render call processes exactly 48 mono frames at 48 kHz, the 1 ms engine packet quantum.
- Each measured pass runs as a one-round block. The runner alternates reference/candidate order AB/BA within each case and engine, and alternates which variant starts across case/engine pairs. Each block performs the configured warmup passes before its measured pass. Seven measured blocks per variant are the default; raw per-packet host timings retain the block index and execution order.
- The report contains p50, p95, p99, and maximum render-call time in nanoseconds for each engine/variant and each input case. Percentiles use nearest-rank (`ceil(p*n)-1`).
- Float PCM is compared sample by sample. The report includes maximum absolute error, RMS error, SNR relative to the reference, reference/candidate RMS and peak, and the count of changed PCM16 output samples after the PR #30 clamp/rounding rule.
- The output artifact includes rendered WAV pairs, compressed per-packet timing records, a JSON report, and a Markdown summary. The order schedule reduces systematic first-versus-second run bias; packet timings within one block remain temporally correlated. Timing is **host-only** and includes the call boundary and host monotonic-clock reads; it excludes USB and target scheduling.
- The candidate test covers a deterministic dense input sweep, monotonicity, odd symmetry, finite range, infinities, NaN, and saturation. The runner also verifies malformed-input rejection by the pinned reference frontend.

### Target `STATUS` transcript analysis

`status_telemetry.py` and `analyze_status_log.py` parse a saved transcript from the PR #30 CDC control utility and preserve the input log's SHA-256. Use `python research/tts-target-optimization-001/analyze_status_log.py target-status.txt --json-out target-status.json`. The parser validates the pinned engine names and control ranges, checks adjacent command IDs, computes counter deltas only when engine and CDC session match, and rejects decreasing counters and maxima. If `SEND STATUS` lines are present, each must have a corresponding parsed STATUS response. It returns **PASS_PARSE_ONLY** only for syntactically valid adjacent snapshots whose render calls, histogram buckets, cumulative time, maximum, and workload state are mutually consistent. The cumulative render total must fit the sum of the bucket lower bounds and the sum of per-bucket upper bounds capped by the observed cumulative maximum. If the cumulative maximum increases within an interval, its value must be represented by a non-empty histogram bucket, and the interval total lower bound includes that newly observed maximum sample. Workload generation, active state, rate, pitch, stress, and voice must match at both snapshots; logged SAY/PHON/RATE/PITCH/STRESS/VOICE/CANCEL commands between them make the interval inconclusive. A stable idle interval has no speech-render timing summary. Equality at endpoints cannot prove that a workload stayed unchanged if the transcript is incomplete or a change occurs outside the captured CDC commands. The STATUS `active` field is `tts_engine_binding_active()` and does not establish that USB streaming is active. A render counter mismatch is **INCONCLUSIVE**: the STATUS command and render updates run on the same synth task, so this is not an expected concurrent snapshot race. CLI exit codes are 0 for PASS_PARSE_ONLY, 1 for malformed STATUS input, 2 for input/read errors, and 3 for INCONCLUSIVE.

STATUS v2 packet-build intervals receive the same consistency treatment: with `n` calls, `k` calls over 1000 us, and cumulative maximum `M`, the total must fit `[1001k, kM + (n-k)min(M,1000)]`, strengthened to include a newly observed maximum when `M` increases. First-app-packet timing must fit `[M, nM]` when its maximum rises, or `[0, nM]` otherwise. Inconsistent v2 timing counters make the interval **INCONCLUSIVE** and suppress the render-timing summary. These remain parser checks over synthetic STATUS text; they do not establish physical timing or USB delivery.

The firmware reports exclusive render-time buckets `0–100`, `101–250`, `251–500`, `501–750`, `751–1000`, and `>1000` microseconds. The parser reports percentile bucket bounds rather than invented exact p50/p95/p99 values. The updated PR #30 source adds STATUS v2 packet-build timing, an approximate app-queue depth, a producer-side queue-depth upper bound, and command-dequeue-to-first-app-queue-enqueue timing. The latter is a firmware application milestone, not USB or host first-audio latency. Host time between two STATUS replies remains only the interval between diagnostic queries. STATUS still has no boot identifier. Cumulative uint32 microsecond totals, including `render_total_us`, can wrap after about 71.6 minutes of accumulated measured time; a wrap that lands above the prior reading cannot always be distinguished from a valid increase. Keep physical intervals short and interpret all cumulative counters cautiously. The counters also do not prove endpoint delivery, USB transaction completion, or host receipt. All parser tests use synthetic fixtures; no physical STATUS transcript has been captured in this candidate.

The JSON also includes `resource_samples`, grouped by contiguous engine/control session and split at detectable reboot/reset boundaries (for example, a nonincreasing STATUS command ID or decreasing counter). These summaries report minimum heap-free bytes and minimum largest-free-block bytes observed at query times, plus synth/USB stack high-water values in **bytes** as documented by the pinned ESP-IDF 5.5.6 `uxTaskGetStackHighWaterMark()` header selected by this build and the matching [ESP32-S3 API reference](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/system/freertos_idf.html). Vanilla FreeRTOS documentation describes the API in words; this build-specific interpretation is bound to the exact ESP-IDF header and `sdkconfig` hashes recorded in the build evidence. Recheck the selected header if the ESP-IDF kernel configuration changes. Heap minima are only as complete as the polling cadence; stack high-water values already record minimum free stack since task creation. A reboot that reuses a session while all observed counters continue increasing remains indistinguishable without a firmware boot identifier.

### Native Windows QPC run

Two [Windows QPC jobs](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47084716061) and [run 47086371007](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47086371007) ran the harness on Windows Server 2022 with native `x86_64-w64-mingw32` UCRT64 GCC and GNU ld. Both jobs verified that the float renderer imports `QueryPerformanceCounter` and `QueryPerformanceFrequency`, that the Q1.15 executable links the `tanhf` wrapper, and that the report names the QPC clock. Each measured 25 corpus cases and 653,457 48-frame render calls per engine/variant aggregate.

| Run / source | Engine | Float p50 / p95 / p99 / max (µs) | Q1.15 p50 / p95 / p99 / max (µs) | p50 ratio |
|---|---|---:|---:|---:|
| 47084716061 / `a92be1e` | MICROVOX | 0.9 / 1.4 / 1.6 / 182.8 | 0.7 / 1.1 / 1.3 / 193.8 | 1.29× |
| 47084716061 / `a92be1e` | LPC-SPEAK | 1.1 / 1.3 / 1.5 / 179.9 | 1.0 / 1.2 / 1.3 / 261.4 | 1.10× |
| 47086371007 / `610f6f9` | MICROVOX | 1.3 / 1.8 / 2.0 / 176.0 | 1.0 / 1.5 / 1.7 / 193.9 | 1.30× |
| 47086371007 / `610f6f9` | LPC-SPEAK | 1.6 / 1.8 / 2.0 / 237.8 | 1.3 / 1.6 / 1.8 / 93.6 | 1.23× |

Both paired host runs show lower Q1.15 pooled medians and upper percentiles, but the absolute timings and maximum outliers vary across runs. Per-render values include host timer/call overhead and samples within blocks are correlated. Treat these as descriptive Windows-host comparisons only, not ESP32-S3 speed, deadline capacity, USB continuity, or real-time behavior. The compact permanent results are in the [Windows QPC receipt](evidence/host-windows-qpc/20261203-windows-qpc-runs.json). The 30-day [run 47084716061 artifact bundle](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47084716061) has SHA-256 `2288b99db5ab9c4799ed976a1272cd643cc488013cb010d38548e0fe04961251`; [run 47086371007](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47086371007) has SHA-256 `047f555698ac1e0002e425d3af341f19f90eed8721aefacfd79a235853e34f29`. Each bundle contains the host report, toolchain record, raw compressed timings, and audio comparisons.

### Paired measurement-block reanalysis

The raw CSV traces were reanalyzed using each **case / engine / round** as the paired unit: 350 pairs per run (175 per engine), with equal float/Q1.15 call counts and the report's AB/BA order checked against the observed CSV order. For each block, p50/p95/p99 use the harness's nearest-rank rule; float/Q1.15 ratios are then summarized across blocks using nearest-rank median and IQR. These are descriptive block distributions, not confidence intervals. The medians are:

| Run | Engine | p50 ratio (range) | Q1.15 lower p50 blocks | p95 / p99 median ratios |
|---|---|---:|---:|---:|
| 47084716061 | MICROVOX | 1.286 (1.000–1.571) | 174/175 | 1.182 / 1.308 |
| 47084716061 | LPC-SPEAK | 1.100 (1.083–1.300) | 175/175 | 1.083 / 1.167 |
| 47086371007 | MICROVOX | 1.300 (1.077–1.333) | 175/175 | 1.214 / 1.176 |
| 47086371007 | LPC-SPEAK | 1.154 (1.059–1.308) | 175/175 | 1.125 / 1.118 |

The block p50 favors Q1.15 in nearly every pair, and p50 medians match when split by which variant ran first. p95/p99 distributions contain individual reversals and large outliers; the complete IQRs, ranges, per-case summaries, and source hashes are in the [paired-block receipt](evidence/host-windows-qpc/20261203-paired-block-reanalysis.json). Reproduce it from downloaded workflow bundles with `analyze_qpc_paired_blocks.py --run RUN_ID ARTIFACT_ID ZIP REPORT_JSON TIMINGS_CSV_GZ` (repeat `--run` for each bundle). Both runs report a 100 ns QPC call-pair median while the render calls are sub-microsecond to low-microsecond, so timer/call overhead and quantization materially affect absolute values. This strengthens only the comparative Windows-host result; it does not establish target speed or an ESP32-S3 real-time budget.

### Exact PR #46 candidate host run

The current candidate `691733f39071a708abb9907e31c5a79144c3935b` was compared against PR #30 reference `56f01b9a0a1a11b73469cc58bc196d736e70adf3` in [hosted run 47121687207](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47121687207). Each engine/mode aggregate measured 653,457 calls of the same 48-frame render function, across 25 corpus cases and seven alternating paired rounds. The compact machine-readable summary is in [host-render-002/results.json](evidence/host-render-002/results.json).

| Hosted runner / engine | Float p50 / p95 / p99 (ns) | Q1.15 p50 / p95 / p99 (ns) | Q1.15 p50 reduction |
|---|---:|---:|---:|
| Linux GCC / MICROVOX | 1,275 / 1,654 / 1,988 | 705 / 970 / 1,096 | 44.7% |
| Linux GCC / LPC-SPEAK | 1,606 / 1,733 / 1,985 | 1,183 / 1,257 / 1,380 | 26.3% |
| Windows QPC / MICROVOX | 1,600 / 2,300 / 2,700 | 1,200 / 1,800 / 2,100 | 25.0% |
| Windows QPC / LPC-SPEAK | 2,000 / 2,400 / 2,500 | 1,700 / 2,100 / 2,300 | 15.0% |

Every exercised audio-comparison case passed the configured `max_abs_error <= 0.002 FS` and finite SNR `>= 40 dB` gates. The dense independent table test also passed its `< 0.00015` tanh approximation bound. Exact achieved RMS/SNR/error values and changed-PCM counts are not preserved in the run logs; the raw artifact bundle is retained by GitHub for 30 days. The report uses seven alternating rounds, and measurements within a render block are correlated. These descriptive percentiles are not independent-sample confidence bounds. Large maximum outliers include host scheduling noise. This hosted result supports a Q1.15 host render-time reduction with the configured audio gates; it does **not** predict ESP32-S3 cycles, deadlines, streaming headroom, or physical sound quality.

## Reproduce

From the repository root, check out the harness branch and create a separate, clean PR #30 reference checkout:

```sh
git clone https://github.com/techrote/USBaudio-ESP32S3.git pr30-reference
git -C pr30-reference checkout --detach 56f01b9a0a1a11b73469cc58bc196d736e70adf3
python3 research/tts-target-optimization-001/generate_tanh_q15_table.py --check
python3 -m unittest discover -s research/tts-target-optimization-001/tests -v
CC=gcc python3 research/tts-target-optimization-001/run.py \
  --reference pr30-reference --out build/tts-target-optimization-001 --rounds 7
```

The hosted workflow repeats the deterministic tests and comparison with GCC and Clang, and also qualifies the native Windows QPC path with UCRT64 GCC/GNU ld. Inspect the report's scope labels before interpreting timings: embedded render time, first-audio latency, USB continuity, heap, stack, and flash execution all remain **NOT-RUN** until separately authorized physical evaluation.

For a local Windows run, use native x64 UCRT64 MinGW GCC with GNU ld, set `PATH` to include its `bin` directory, and pass that `gcc.exe` path with `--compiler`. WSL and POSIX builds do not qualify the Windows QPC branch. The hosted artifact's `windows-toolchain.json` records the exact compiler/linker hashes and versions for that run.

## Xtensa kernel object receipt

The standalone Q1.15 kernel can also be compiled for ESP32-S3 with the ESP-IDF v5.5.6 Xtensa toolchain pinned to `esp-14.2.0_20260121`. This checks one object file only; it does not build or run firmware and does not access a board. On Windows PowerShell, set `IDF_TOOLS_PATH` to the ESP-IDF tools root if it is not already set, then run:

```powershell
$toolsRoot = if ($env:IDF_TOOLS_PATH) { $env:IDF_TOOLS_PATH } else { Join-Path $env:USERPROFILE '.espressif' }
$toolchainBin = Join-Path $toolsRoot 'tools/xtensa-esp-elf/esp-14.2.0_20260121/xtensa-esp-elf/bin'
$receiptDir = Join-Path $env:TEMP 'tts-target-optimization-001'
python research/tts-target-optimization-001/tools/build_xtensa_tanh.py `
  --toolchain-bin $toolchainBin `
  --out-dir (Join-Path $receiptDir 'object') `
  --receipt (Join-Path $receiptDir 'receipt.json')
```

The receipt records the harness commit, build-script and kernel-input hashes, compiler identity, object hash, section sizes and relocation check. It fails if the object still references the Xtensa software float division helper `__divsf3`. Current receipt v2 includes an upper-edge bounds fix for the float immediately below +8; it compiles to 256 bytes of `.text` and 1,026 bytes of `.rodata`. The parent revision compiled with the same toolchain and flags was 288 bytes of `.text`. Historical receipt v1 is retained, but predates the edge fix; use the [v2 receipt](evidence/xtensa/reciprocal-q15-v2/receipt.json) and [v2 object](evidence/xtensa/reciprocal-q15-v2/tanh_q15_esp32s3.o) for the current source. A `PASS_BUILD_ONLY` result is build evidence only; target execution, firmware integration, USB streaming and physical audio remain **NOT-RUN**.

## Integrated ESP32-S3 firmware profiles (build-only)

The `firmware` directory builds the pinned PR #30 transport and either TTS engine with the float reference or Q1.15 `tanhf` wrapper. It keeps the PR #30 checkout read-only and requires its exact clean commit `56f01b9a0a1a11b73469cc58bc196d736e70adf3`. This revision adds queue, packet-build and first-app-packet telemetry; the response-size change costs 3,072 bytes of static transport storage and 256 bytes of synth-task response storage. ESP-IDF 5.5.6 is pinned at `880a203ae603d08a94d06aa01e0d6761958e5e9e`; TinyUSB is locked to component `0.19.0~3` and its component hash.

From PowerShell in the repository root, build the matched float/Q15 images for both engines:

```powershell
$referenceRoot = 'C:\path\to\clean\PR30-reference'
$idfPath = 'C:\Espressif\frameworks\esp-idf-v5.5.6'
$buildProfiles = 'research\tts-target-optimization-001\firmware\tools\build_target_profiles.ps1'
& $buildProfiles -ReferenceRoot $referenceRoot -IdfPath $idfPath
```

The script uses separate output directories under `%TEMP%` by default and writes one JSON receipt per profile. Receipts contain source input hashes, IDF/compiler/component identity, image/bootloader/partition/ELF/map hashes and sizes, static `idf.py size` reports, and a link check that confirms the selected engine has `tanhf` relocations resolved through the Q15 wrapper. Use `-Engines microvox` or `-Modes q15` to select a subset. No command in this build script flashes a board.

The firmware defaults are the PR #30 lab profile: ESP32-S3, 240 MHz, 4 MiB flash layout, no PSRAM, and stereo PCM16 UAC at 48 kHz. Confirm board flash capacity and configuration before any future installation. A successful receipt is `PASS_BUILD_ONLY`; it does not establish target execution speed, first-audio latency, USB continuity, or physical audio. Those remain **NOT-RUN** until the image is run on an authorized target and measured with a host capture.

The first local build-only results are in [firmware-build evidence 001](evidence/firmware-build-001/README.md). The later exact-head rebuild, float/Q1.15 size comparison, per-file map attribution, and stack-unit provenance are in [firmware-build evidence 002](evidence/firmware-build-002/README.md); both remain bound to PR #30 `beb2ec2` and are historical. [Firmware-build evidence 003](evidence/firmware-build-003/README.md) contains the exact PR #46 candidate `691733f` hosted receipts for all four integrated target images. The original [QEMU render smoke evidence](evidence/qemu-smoke-001/README.md) remains bound to `beb2ec2`; the four-profile current-reference run is recorded in [qemu-smoke-002](evidence/qemu-smoke-002/README.md). These are build/emulator evidence only; none establishes physical USB behavior, S3 execution speed, runtime memory headroom, or target performance.
