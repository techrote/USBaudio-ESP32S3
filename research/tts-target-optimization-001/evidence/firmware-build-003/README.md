# TTS integrated ESP32-S3 build evidence 003

**Disposition:** `PASS_BUILD_ONLY` for four hosted ESP32-S3 firmware images at candidate commit `691733f39071a708abb9907e31c5a79144c3935b`. This evidence supersedes build-002 for the current PR #46 candidate. It does not establish target render speed, runtime heap or stack margin, USB streaming continuity, or physical execution; those remain `NOT-RUN`.

## Exact source and toolchain

- Candidate: `691733f39071a708abb9907e31c5a79144c3935b`
- Pinned PR #30 reference: `56f01b9a0a1a11b73469cc58bc196d736e70adf3`
- ESP-IDF: v5.5.6, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`
- Compiler: `xtensa-esp-elf-gcc` 14.2.0; SHA-256 `004e294577ab054218508eaba90f92f9c2d504217ba6b78ecbd1d81f58f6ae73`
- Target/profile: ESP32-S3, with MICROVOX and LPC-SPEAK each built in float and Q1.15-tanh modes
- Hosted run: [target optimization workflow 47121687207](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47121687207)

The exact per-profile hosted receipts are retained in [`receipts/`](receipts/). They include source and toolchain pins, application/ELF/map/bootloader/partition hashes, IDF size output hashes, and link proof. The complete CI artifacts are named `tts-target-firmware-microvox-float`, `tts-target-firmware-microvox-q15`, `tts-target-firmware-lpc-speak-float`, and `tts-target-firmware-lpc-speak-q15`; GitHub retains them for 30 days after the run. Only small receipts are committed here.

## Static image comparison

| Engine | Mode | App BIN bytes | IDF image bytes | Flash Code | Flash Data | DIRAM used / 341,760 bytes | IRAM reported / 16,384 bytes |
|---|---|---:|---:|---:|---:|---:|---:|
| MICROVOX | float | 241,456 | 241,335 | 126,868 | 47,608 | 76,915 | 16,384 |
| MICROVOX | Q1.15 tanh | 241,536 | 241,427 | 125,952 | 48,616 | 76,915 | 16,384 |
| LPC-SPEAK | float | 237,728 | 237,615 | 123,972 | 46,784 | 76,923 | 16,384 |
| LPC-SPEAK | Q1.15 tanh | 237,776 | 237,655 | 123,004 | 47,792 | 76,923 | 16,384 |

Relative to float, Q1.15 adds 80/48 raw app bytes for MICROVOX/LPC-SPEAK and 92/40 IDF image bytes. Flash Code falls by 916/968 bytes while Flash Data rises by 1,008 bytes in both engines. Static DIRAM is unchanged. These are link-time size results only; the Q1.15 table/wrapper is linked and proven, but these figures say nothing about runtime cycles or whether the approximation is acceptable for the complete spoken output.

IRAM is reported as fully occupied in every profile, with the same 15,356 bytes of text plus 1,028 bytes of vectors. The Q1.15 change does not alter that reported footprint. Do not interpret the reported IRAM total as additional free IRAM.

## Application image identity

| Profile | Bytes | SHA-256 |
|---|---:|---|
| MICROVOX float | 241,456 | `f3346a913fc1ea919731a18e91c577b180a709665f3c1e968eef06b589ebedba` |
| MICROVOX Q1.15 | 241,536 | `d7d5bb19e43042ec660ff0d7064778c72e01cb57e75d7c93216f2d4cf8db0ed5` |
| LPC-SPEAK float | 237,728 | `f294068704a865ed630f4aec399c8f9d461891cde58aee451c286eb074c56eb1` |
| LPC-SPEAK Q1.15 | 237,776 | `49483ceb4906693779608b1e4698616a886cdad2e3d37ad30c3045d0dc4dc8fd` |

No firmware was installed on physical hardware for this build receipt. See [`qemu-smoke-002`](../qemu-smoke-002/README.md) for the separate render-only emulator checks. Physical streaming, performance, and runtime memory gates remain outstanding.
