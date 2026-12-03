# TTS QEMU renderer smoke 002

**Disposition:** `PASS_FUNCTIONAL_QEMU_ONLY` for four ESP32-S3 test-image profiles. The smoke harness and engines are from candidate `691733f39071a708abb9907e31c5a79144c3935b`; the integrated PR #30 reference is pinned to `56f01b9a0a1a11b73469cc58bc196d736e70adf3`. Exact UART result lines and binary SHA-256 identities are in [`results.json`](results.json).

## Results

All profiles rendered 50,304 samples at 48 kHz. Each produced finite, nonzero output below the test peak bound and the same IEEE-754 output checksum when rendered using 48-sample blocks or an irregular block sequence. Profile outputs are not required to match across float and Q1.15 modes; this test verifies chunk invariance within each profile, not approximation error between modes.

| Profile | Result | Nonzero samples | Peak | Output hash | Engine state bytes | App BIN bytes |
|---|---|---:|---:|---|---:|---:|
| MICROVOX float | PASS | 48,949 | 0.4100573 | `554b5c73` | 1,648 | 194,656 |
| MICROVOX Q1.15 tanh | PASS | 48,949 | 0.4100501 | `ce72da53` | 1,648 | 194,752 |
| LPC-SPEAK float | PASS | 48,949 | 0.3007339 | `0b3ae3e9` | 1,656 | 190,944 |
| LPC-SPEAK Q1.15 tanh | PASS | 48,948 | 0.3006989 | `990253e9` | 1,656 | 190,976 |

## Reproduction and limits

The builds used ESP-IDF v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, Xtensa GCC 14.2.0 (`esp-14.2.0_20260121`), and Espressif QEMU `9.2.2 (esp_develop_9.2.2_20260417)` on Windows. The reference checkout must be clean and exactly pinned as described in [`qemu-smoke/README.md`](../../qemu-smoke/README.md). Build each profile in its own fresh temporary directory and run `idf.py -C <qemu-smoke-project> -B <profile-build-dir> qemu`; retain the line beginning `QEMU_TTS_SMOKE PASS` and the app/flash hashes.

This is a render-function smoke test under emulation. It does **not** measure ESP32-S3 execution time, audio deadlines, runtime heap or stack margin, UAC enumeration, USB transport, I2S, or physical output. Espressif's QEMU support matrix does not support target USB or I2S, and QEMU elapsed time is not a cycle-accurate proxy. No physical hardware was accessed.

The QEMU application images are separate from the four full target firmware images in [`firmware-build-003`](../firmware-build-003/README.md). No image was flashed.
