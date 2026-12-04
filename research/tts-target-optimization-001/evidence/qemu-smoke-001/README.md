# TTS-QEMU-SMOKE-001

## Result

All four pinned target-engine profiles built and passed the ESP32-S3 QEMU render smoke test: MICROVOX float, MICROVOX with the Q1.15 tanh replacement, LPC-SPEAK float, and LPC-SPEAK with the Q1.15 replacement. Each rendered 50,304 samples at the 48 kHz configuration with both 48-sample and irregular chunk patterns. Each profile produced the same full-output IEEE-754 checksum for both chunk patterns, finite samples within the configured 0.83 limit, nonzero output, and the expected end-of-utterance transition.

Exact UART result lines, test assertions, candidate/reference revisions, toolchain identities, application and QEMU flash-image sizes, SHA-256 values, and per-profile output summaries are in [`results.json`](results.json).

## Scope

This is Xtensa firmware functional evidence under QEMU. It does not qualify USB Audio Class enumeration, host streaming, I2S, real-time deadlines, target cycle performance, subjective speech quality, or a complete deployed firmware image. Espressif's [QEMU feature matrix](https://github.com/espressif/esp-toolchain-docs/blob/main/qemu/README.md) lists USB and I2S as unsupported for this target model. QEMU's [`-icount`](https://www.qemu.org/docs/master/system/invocation.html) is also not cycle-accurate. No physical board was used.

This run verifies each float and Q1.15 profile independently. It does not measure numerical approximation error between those modes. For compiler-map and linked-image size results, see the separate [`firmware-build-002` evidence](../firmware-build-002/README.md).
