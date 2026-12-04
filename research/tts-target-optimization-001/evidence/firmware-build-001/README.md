# TTS integrated firmware build evidence 001

**Disposition:** `PASS_BUILD_ONLY` for four firmware images. Device execution, target cycle timing, first-audio latency, USB continuity, and physical audio are `NOT-RUN`.

## Post-hardening matrix (current candidate)

All six hosted jobs passed on [run 47060367889](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47060367889), source commit `343375251dc605d4fc527912da8806b64bfb0a36`: GCC and Clang host comparisons plus all four ESP-IDF target profiles. The firmware jobs checked out the PR head SHA, removed any prior `sdkconfig`, verified all four reproducibility settings in the generated configuration, and recorded `SOURCE_DATE_EPOCH` and the Xtensa GCC executable hash. SHA256 manifests for all four downloaded target bundles were verified.

| Engine | Tanh path | Application `.bin` bytes | IDF image bytes | Flash code bytes | Flash data bytes | DIRAM used / total |
|---|---|---:|---:|---:|---:|---:|
| MICROVOX | float reference | 239,920 | 239,811 | 125,728 | 47,224 | 73,787 / 341,760 |
| MICROVOX | Q1.15 table | 240,016 | 239,903 | 124,812 | 48,232 | 73,787 / 341,760 |
| LPC-SPEAK | float reference | 236,208 | 236,091 | 122,832 | 46,400 | 73,795 / 341,760 |
| LPC-SPEAK | Q1.15 table | 236,240 | 236,131 | 121,864 | 47,408 | 73,795 / 341,760 |

For these current profiles, Q1.15 reduces IDF-reported Flash Code by 916 bytes for MICROVOX and 968 bytes for LPC-SPEAK. The 1,026-byte table increases Flash Data by 1,008 bytes in both profiles. IDF image growth is 92 bytes for MICROVOX and 40 bytes for LPC-SPEAK; raw `.bin` growth is 96 and 32 bytes. These are static build figures, not target cycle-time or runtime-memory measurements.

Hosted bundles (30-day Actions retention): [MICROVOX float](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47060367889/artifacts/15697630418), [MICROVOX Q1.15](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47060367889/artifacts/15696412821), [LPC-SPEAK float](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47060367889/artifacts/15696722476), and [LPC-SPEAK Q1.15](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47060367889/artifacts/15697288132). Host reports: [GCC](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47060367889/artifacts/15696167802) and [Clang](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47060367889/artifacts/15696709440).

The committed LPC-SPEAK float profile was rebuilt in two clean Windows directories with the same source commit, configuration, ESP-IDF, compiler, and `SOURCE_DATE_EPOCH`. The application BIN, bootloader, partition table, ELF, map, `sdkconfig`, and generated `sdkconfig.h` hashes match exactly; only size reports differ because they print the temporary output paths. See the [committed-source repeated-build receipt](reproducibility-pilot-lpc-speak-float-3433752.json).

The cross-platform comparison was extended to all four profiles at source commit `39593b16ea773392500f344cda563f13d4e5bc67` in [run 47064449740](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47064449740). For every Windows/Linux profile pair, the application BIN length matches and exactly 65 bytes differ: the 32-byte `esp_app_desc_t.app_elf_sha256` field, the dependent one-byte image checksum, and the trailing 32-byte image SHA-256. Both embedded ELF hashes and trailing image hashes verify; every other application BIN byte is identical. Bootloader and partition-table binaries match across platforms, and normalized `sdkconfig` and `sdkconfig.h` contents match. All hosted artifact manifests were verified (21 entries for each float profile and 26 for each Q1.15 profile). ELF and map hashes differ; the LPC-SPEAK float ELF `.debug_line` section is 56 bytes larger in the Linux build. See the [four-profile comparison receipt](cross-platform-build-comparison-matrix-39593.json); the earlier [LPC-SPEAK float receipt](cross-platform-build-comparison-lpc-speak-float.json) is retained as the first scoped comparison. Physical execution remains `NOT-RUN`.

## Host timing-trace integrity correction

The current renderer harness validates the timing CSV header, expected build variant, row count, round and packet order, and decimal duration fields before summarizing timing. A previous implementation aliased the first per-variant execution block with the accumulating result list, so later rounds could duplicate rows in the exported raw timing CSV. The summary percentiles were computed from a separate duration list and were not affected by that export alias; preserve the older archives, but do not treat their raw CSV row chronology as clean. The corrected exporter snapshots each execution block and has regression checks for block row counts and order. The host renderer also aborts on failed monotonic-clock calls or clock regression rather than converting an API error into a plausible zero-duration sample; equal successful clock readings are retained as zero-nanosecond quantization observations.

The correction is build- and host-qualified by [run 47071859713](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47071859713) at source commit `3d8b8db842659d1244159b13faa0bf3adfd0a119`. GCC and Clang host comparisons and all four ESP-IDF profile builds passed. The hosted comparison exercises Linux `clock_gettime`; the Windows `QueryPerformanceCounter` branch has not been exercised in hosted CI. This correction improves evidence integrity and makes no S3 runtime speed claim.

## USB identity and compiled-descriptor gate

The target profiles assign MICROVOX `VID:PID 303A:80C1` and LPC-SPEAK `303A:80C2`, shared across each engine's float and Q1.15 variants. These are provisional, repository-local TTS identity reservations from the identity ledger, not an external allocation or deployment clearance. They replace the previous compiled `80B1`/`80B2` identities that overlapped existing synth MIDI products. The firmware still needs physical Windows enumeration before any host behavior or coexistence claim is made.

The standard-library validator `firmware/tools/verify_usb_descriptors.py` checks each compiled application BIN for exactly one complete expected 18-byte device descriptor and one 211-byte configuration descriptor with SHA-256 `918b4a7d89575c4a1673396d743c60487177a1209163377ff772e4ab17695ec0`. Both the hosted matrix and local PowerShell profile builder run it and retain its JSON proof hash in the profile receipt. Four clean local profile builds passed this check: both MICROVOX images contain `303A:80C1`, both LPC-SPEAK images contain `303A:80C2`, and all four configuration descriptors match. This is compiled-image evidence only; physical enumeration remains `NOT-RUN` under issue #33's separate authorization gate.

The first matrix was built on Windows from candidate commit `40626e2adf9e8c58db4c3e81929655ced5bfd1eb` using ESP-IDF 5.5.6 at `880a203ae603d08a94d06aa01e0d6761958e5e9e`, Xtensa GCC 14.2.0 (`esp-14.2.0_20260121`), and the clean PR #30 reference at `beb2ec2848fc8a38d6114e6a23272c74b08365f1`. The component lock pins TinyUSB `0.19.0~3` with its exact component hash. Each profile used its own build directory and `sdkconfig`.

## Initial Windows build and static size results (historical)

| Engine | Tanh path | Application `.bin` bytes | IDF image bytes | Flash code bytes | Flash data bytes | DIRAM used / total |
|---|---|---:|---:|---:|---:|---:|
| MICROVOX | float reference | 240,032 | 239,919 | 125,772 | 47,288 | 73,787 / 341,760 |
| MICROVOX | Q1.15 table | 240,128 | 240,011 | 124,856 | 48,296 | 73,787 / 341,760 |
| LPC-SPEAK | float reference | 236,320 | 236,199 | 122,876 | 46,464 | 73,795 / 341,760 |
| LPC-SPEAK | Q1.15 table | 236,368 | 236,255 | 121,908 | 47,488 | 73,795 / 341,760 |

The matched Q1.15 images reduce IDF-reported flash code by 916 bytes for MICROVOX and 968 bytes for LPC-SPEAK. The table itself is 1,026 bytes; the net `Flash Data` section growth is 1,008 bytes for MICROVOX and 1,024 bytes for LPC-SPEAK. Net IDF image growth is 92 and 56 bytes respectively; the raw `.bin` sizes grow by 96 and 48 bytes. The IDF size report counts 16,384 / 16,384 bytes in its IRAM region for all four profiles. These are static link results, not runtime memory or speed measurements.

All four application images fit the configured 1 MiB app partition; the build reports 77% partition space free. The profile uses the PR #30 no-PSRAM, 240 MHz, 48 kHz UAC configuration.

## Initial hosted Linux matrix (historical)

The hosted ESP-IDF workflow passed all four profiles on run [47051745717](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47051745717), at candidate commit `bbb578e774183358f328c1800c972f85bd7fa567`. It used the same pinned IDF, Xtensa compiler, TinyUSB lock and PR #30 source revision.

| Engine | Tanh path | Application `.bin` bytes | IDF image bytes | Flash code bytes | Flash data bytes |
|---|---|---:|---:|---:|---:|
| MICROVOX | float reference | 240,032 | 239,919 | 125,772 | 47,288 |
| MICROVOX | Q1.15 table | 240,144 | 240,027 | 124,856 | 48,312 |
| LPC-SPEAK | float reference | 236,336 | 236,215 | 122,876 | 46,480 |
| LPC-SPEAK | Q1.15 table | 236,368 | 236,255 | 121,908 | 47,488 |

The workflow uploaded a separate, hash-manifested bundle for each firmware profile: [MICROVOX float](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47051745717/artifacts/15691994545), [MICROVOX Q1.15](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47051745717/artifacts/15692398753), [LPC-SPEAK float](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47051745717/artifacts/15693920293), and [LPC-SPEAK Q1.15](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47051745717/artifacts/15692124263). Each bundle contains its application, bootloader, partition table, ELF, map, configuration, size reports, receipt, and `SHA256SUMS`. The host-comparison jobs also passed on the same run.

The **initial** Windows and Linux outputs were not byte-identical. Normalized `sdkconfig` contents and partition-table hashes matched. The application descriptor contained the candidate short revision, build time, and ELF SHA-256; the application image also embedded an absolute `adapter.c` path from the PR #30 reference checkout. The different revision and clock values changed the descriptor, and the different path changed flash read-only data and its references. Two Linux application images were 16 bytes larger, entirely in `.flash.rodata`: LPC-SPEAK float and MICROVOX Q1.15. Small byte differences remained in code/data sections; those old receipts did not record compiler executable hashes, so those deltas were not fully attributed.

The bootloader images have the same size. Their differing bytes are isolated to the build clock in the bootloader descriptor and the dependent image checksum and trailing SHA-256. These findings replace the earlier unlocalized bootloader-hash note.

## Reproducible-build settings

The target profiles enable ESP-IDF 5.5.6 `CONFIG_APP_REPRODUCIBLE_BUILD`, which disables the app and bootloader build-time fields and enables IDF's path mappings. A stable app version (`CONFIG_APP_PROJECT_VER_FROM_CONFIG=y`, `CONFIG_APP_PROJECT_VER="1"`) preserves a meaningful version field while the app name and USB product identity continue to identify the profile and engine. The external PR #30 source root maps to `/PR30_REFERENCE`; the candidate Q15 research tree maps to `/TTS_RESEARCH`. Both build entrypoints set `SOURCE_DATE_EPOCH` from the candidate commit timestamp, and receipts record that value and the Xtensa compiler binary hash.

The initial same-host pilot is retained in [reproducibility-pilot-lpc-speak-float.json](reproducibility-pilot-lpc-speak-float.json) with the exact uncommitted input hashes from that run. The committed-source repeat and the four-profile cross-platform matrix are recorded separately above. Physical execution remains `NOT-RUN`.

## Link and provenance checks

For each Q1.15 image, the build receipt verifies all of the following:

- The final Ninja link command contains `--wrap=tanhf`.
- The selected engine object contains `tanhf` relocations.
- The final ELF defines `__wrap_tanhf` and the 1,026-byte `q15_table`.
- Disassembly of `__wrap_tanhf` references `q15_table`.

The float images contain no wrapper or Q1.15 table symbol. Each per-profile JSON receipt also records exact candidate and reference input hashes, source commits, compiler and component identities, application/bootloader/partition/ELF/map hashes, effective `sdkconfig`, and static size-report hashes.

## Receipts and limits

- [MICROVOX float receipt](receipts/microvox-float.json)
- [MICROVOX Q1.15 receipt](receipts/microvox-q15.json)
- [LPC-SPEAK float receipt](receipts/lpc-speak-float.json)
- [LPC-SPEAK Q1.15 receipt](receipts/lpc-speak-q15.json)

The image, ELF, map, effective configuration, and full size reports were generated under the local temporary build root and are identified by SHA-256 in the receipts. The CI workflow uploads the corresponding build products for retrieval. No board was accessed or flashed for this evidence. Do not interpret these builds as target execution, a Q1.15 runtime speedup, USB streaming stability, speech intelligibility, or physical qualification.
