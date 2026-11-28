# TTS-FOUNDRY-001 qualification contract

## Automated host gates

1. Build the shared frontend and both portable synthesis cores with GCC and Clang.
2. Run deterministic, malformed-input, range, finite-output and bounded-state tests.
3. Run ASan/UBSan.
4. Render the common eight-utterance corpus with both engines and retain WAVs plus hashes, peak/RMS, duration and host real-time factor.
5. Build each ESP32-S3 firmware using pinned ESP-IDF 5.5.6 and TinyUSB 0.19.0~3 with PSRAM disabled.
6. Retain target binary hashes, sizes, target metadata and exact source SHA.

## Physical gates — NOT RUN without owner authorization

For each exact binary on an identified board: enumerate UAC2 capture and CDC; submit text and phonetic commands; record first-audio latency; verify repeated start/stop and cancellation; pressure the command queue; disconnect/reconnect; sustain at least 30 minutes; inspect packet underflows, clipping, render deadline counters and host discontinuities; repeat without PSRAM. Subjective intelligibility must be separately reported by listeners and may not be inferred from spectral or deterministic tests.

## Comparative metrics

Report host and target scopes separately: source SHA, engine state bytes, firmware bytes/flash, heap and stack where target-measured, render time per 1 ms packet, real-time factor, latency to first packet, underflow/discontinuity counters and corpus-specific audition notes. Do not rank engines on throughput alone.
