# TTS integrated firmware build evidence 001

**Disposition:** `PASS_BUILD_ONLY` for four firmware images. Device execution, target cycle timing, first-audio latency, USB continuity, and physical audio are `NOT-RUN`.

The profiles were built on Windows from candidate commit `40626e2adf9e8c58db4c3e81929655ced5bfd1eb` using ESP-IDF 5.5.6 at `880a203ae603d08a94d06aa01e0d6761958e5e9e`, Xtensa GCC 14.2.0 (`esp-14.2.0_20260121`), and the clean PR #30 reference at `beb2ec2848fc8a38d6114e6a23272c74b08365f1`. The component lock pins TinyUSB `0.19.0~3` with its exact component hash. Each profile used its own build directory and `sdkconfig`.

## Build and static size results

| Engine | Tanh path | Application `.bin` bytes | IDF image bytes | Flash code bytes | Flash data bytes | DIRAM used / total |
|---|---|---:|---:|---:|---:|---:|
| MICROVOX | float reference | 240,032 | 239,919 | 125,772 | 47,288 | 73,787 / 341,760 |
| MICROVOX | Q1.15 table | 240,128 | 240,011 | 124,856 | 48,296 | 73,787 / 341,760 |
| LPC-SPEAK | float reference | 236,320 | 236,199 | 122,876 | 46,464 | 73,795 / 341,760 |
| LPC-SPEAK | Q1.15 table | 236,368 | 236,255 | 121,908 | 47,488 | 73,795 / 341,760 |

The matched Q1.15 images reduce IDF-reported flash code by 916 bytes for MICROVOX and 968 bytes for LPC-SPEAK, while adding the 1,026-byte table to flash data. Net IDF image growth is 92 and 56 bytes respectively; the raw `.bin` sizes grow by 96 and 48 bytes. The IDF size report counts 16,384 / 16,384 bytes in its IRAM region for all four profiles. These are static link results, not runtime memory or speed measurements.

All four application images fit the configured 1 MiB app partition; the build reports 77% partition space free. The profile uses the PR #30 no-PSRAM, 240 MHz, 48 kHz UAC configuration.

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
