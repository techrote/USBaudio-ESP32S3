# TTS integrated ESP32-S3 build evidence 002

**Disposition:** `PASS_BUILD_ONLY` for four firmware images built from candidate commit `80f4943e990138e98be3a89d5d8980da39f9ec30`. Current PR #46 head `757f30b3a344692e330c388526242b720477250c` changes only host telemetry parsing, tests, and evidence documentation; the firmware inputs listed in the receipts are unchanged. Physical execution, target render timing, first-audio latency, USB continuity, and target runtime heap/stack measurements remain `NOT-RUN`.

## Exact source and toolchain

- Candidate source commit: `80f4943e990138e98be3a89d5d8980da39f9ec30`
- Pinned PR #30 reference commit: `beb2ec2848fc8a38d6114e6a23272c74b08365f1`
- ESP-IDF v5.5.6 commit: `880a203ae603d08a94d06aa01e0d6761958e5e9e`
- Xtensa compiler: `esp-14.2.0_20260121`, GCC 14.2.0
- TinyUSB component: `0.19.0~3`, component hash recorded in each receipt
- Target: ESP32-S3, 240 MHz, 4 MiB flash layout, no PSRAM

The four clean build profiles passed their compiled USB descriptor checks for VID/PID `303A:80C1` (MICROVOX) and `303A:80C2` (LPC-SPEAK). Each receipt records source input hashes, SDK/compiler/component identity, app/bootloader/partition/ELF/map hashes and sizes, static `idf.py size` reports, and the `tanhf` wrapper link proof. Only the compact receipts are committed here; raw build directories and binaries remain in the local temporary build tree.

All profiles use the same generated `sdkconfig` SHA-256 `40ab0579b4d6f4785b3527ac43a78ca7712b2bf3eec4ba63debd44c82ee0efb2`. The pinned ESP-IDF header `components/freertos/FreeRTOS-Kernel/include/freertos/task.h` (SHA-256 `e5d2dd8cd12a077e42c2b3eb5e07d97ac9657591efb2af759dd99672c54436fa`) documents `uxTaskGetStackHighWaterMark()` values in bytes. The exact FreeRTOS configuration and header identity are recorded in [`size-files/manifest.json`](size-files/manifest.json); recheck the unit if the SDK or kernel configuration changes.

## Float / Q1.15 static comparison

| Engine | Mode | App BIN bytes | IDF image bytes | Flash Code bytes | Flash Data bytes | DIRAM used / 341,760 bytes | `.bss` / `.data` bytes | IRAM used / 16,384 bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| MICROVOX | float | 239,920 | 239,811 | 125,728 | 47,224 | 73,787 | 23,344 / 11,892 | 16,384 |
| MICROVOX | Q1.15 table | 240,016 | 239,903 | 124,812 | 48,232 | 73,787 | 23,344 / 11,892 | 16,384 |
| LPC-SPEAK | float | 236,208 | 236,091 | 122,832 | 46,400 | 73,795 | 23,352 / 11,892 | 16,384 |
| LPC-SPEAK | Q1.15 table | 236,240 | 236,131 | 121,864 | 47,408 | 73,795 | 23,352 / 11,892 | 16,384 |

For MICROVOX, Q1.15 adds 96 raw BIN bytes and 92 IDF image bytes, reduces Flash Code by 916 bytes, and adds 1,008 Flash Data bytes. For LPC-SPEAK, it adds 32 raw BIN bytes and 40 IDF image bytes, reduces Flash Code by 968 bytes, and adds the same 1,008 Flash Data bytes. The 1,026-byte Q1.15 table is present only in the candidate images. Neither engine has a static DIRAM or IRAM change between modes.

The per-file `esp_idf_size` JSON is in [`size-files/`](size-files/) with map/output hashes in [`manifest.json`](size-files/manifest.json). The committed JSON is UTF-8 with LF line endings and one final LF; its byte counts and hashes bind this normalized form for stable text diffs. It attributes 5,426 Flash bytes and 16,156 static RAM bytes to the shared `adapter.c.obj` in all four profiles. The synthesizer objects contribute 3,368/3,380 Flash bytes (MICROVOX float/Q1.15) and 3,660/3,640 bytes (LPC-SPEAK float/Q1.15). In both Q1.15 profiles the table/wrapper object is 1,178 Flash bytes (1,026 read-only data plus 152 code); the linked float path removes `sf_tanh` (353 Flash bytes) and `sf_expm1` (764 bytes for MICROVOX; 768 for LPC-SPEAK). The adapter's static RAM is unchanged. Per-object attribution is explanatory and is not used as a substitute for the `idf.py size` summary totals.

These are static linked-image measurements. They do **not** establish target render speed, heap available at runtime, stack margin, USB continuity, or audible output. In particular, a lower Flash Code figure is not proof of lower execution time on the ESP32-S3. See `receipts/` for exact artifact hashes and profile-level sizes.

## Application image identities

| Profile | Bytes | SHA-256 |
|---|---:|---|
| MICROVOX float | 239,920 | `691f6b4304d50f2d45275d7da88fc55796440b5c1e0799274472bf8b6b7cbe7e` |
| MICROVOX Q1.15 | 240,016 | `fcccd692149d17645c17045b0e78676b793347b4ec46cdf481ba6e4528afd9fc` |
| LPC-SPEAK float | 236,208 | `72d53af4e85eece7523904f07e55fe9df3eb5967533d35d4124e30cbf5e4f189` |
| LPC-SPEAK Q1.15 | 236,240 | `4ce162811bd2088f9bc80dfd9b5d62f7d58c14c174914cbe9c3b1ff7cd3b50f9` |

No image was installed on a device. Keep issue #33 physical timing, first-audio and continuity gates `NOT-RUN` until the issue-specific authorization gate is satisfied for an identified board.
