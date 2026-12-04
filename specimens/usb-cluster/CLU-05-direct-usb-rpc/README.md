# CLU-05 direct USB RPC

An independent USB-cluster compute specimen exploring framed, vendor-specific bulk RPC between ESP32-S3 devices. It includes a portable protocol implementation and native C test source, plus ESP-IDF host and worker firmware projects. The worker exposes a vendor-specific full-speed bulk interface; this is a compute transport experiment, not USB Audio Class streaming.

## Build and test

Run these commands from this specimen directory. They build the portable library and execute its native test suite:

```sh
cmake -S . -B build
cmake --build build
ctest --test-dir build --output-on-failure
```

For target builds, activate an ESP-IDF 5.5.6 environment first. Both projects target ESP32-S3; the worker also pins `espressif/esp_tinyusb` 2.0.0 in its component manifest.

```sh
idf.py -C firmware/host set-target esp32s3
idf.py -C firmware/host build
idf.py -C firmware/worker set-target esp32s3
idf.py -C firmware/worker build
```

The commands document how to build and test; see the evidence states below for what has actually completed.

## Status and evidence

- **Implementation:** portable frame codec, stream parser, session/job handling and Q15 FIR; ESP-IDF USB host and worker projects are present.
- **Mainline refresh:** current `main` at `21ec077427e4faac0a88d757763e86d1d671fb52` was integrated by ordinary merge commit `c978c55905bcb719ea98ec32659faca1415630b3`; protocol/replay work is commit `8eec07071dddd12c85e822f5056bb6a41f3819c1`, and the repository-root fixture lookup correction is commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b`. Current exact-head CI and the latest downloaded/rehashed firmware artifact snapshot are at source commit `418d5e9630af82285ae9398872a60e1612034d90`. The following PR updates are documentation-only.
- **Portable tests:** the failure in [run 47334193401](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47334193401) at pre-fix head `7822f50` is retained: CTest passed, then the direct executable launch from repository root failed because the fixture loader did not try the repository-root path. Commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b` adds that fallback and a root-working-directory CTest regression. On the corrected head, Windows CMake 3.31.6/CTest passes 2/2 using MSVC 19.38.33145, direct execution from repository root passes, and WSL GCC 13.3 passes with warnings-as-errors, AddressSanitizer and UndefinedBehaviorSanitizer. Exact-head [CLU-05 run 47335857283](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283) passes the native protocol job and both target builds.
- **Hosted firmware builds:** exact-head [CLU-05 run 47341605343](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47341605343) built host and worker firmware from source `418d5e9630af82285ae9398872a60e1612034d90`, tree `a86d484d3f87078245a9a490dbdd7da8e7ef6f82`, with ESP-IDF 5.5.6, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, and Xtensa GCC 14.2.0. Host app: 221,568 bytes, SHA-256 `f5cd70d201a150790d9c5744880c72a0070b32a0bd54c65c784ef6cbe2473892`; [bundle 15846450433](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47341605343/artifacts/15846450433), archive SHA-256 `82533e7c2c664cb7efb97a29df1efe9cd95a76648dd6efdb588e5f99e5178ddf`. Worker app: 218,528 bytes, SHA-256 `081c75250dcdeb839f37d5ce8fc0b84c32d3a534cb953a70eb6a7f16512b3683`; [bundle 15845251367](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47341605343/artifacts/15845251367), archive SHA-256 `486d71d5915630915e43b6aa1e4db295c32f6b7d2a863f7fe31fc3eeacb2c628`. Both exact images were downloaded and rehashed against their receipts and `SHA256SUMS`. The same exact-head run passed the native protocol and both target firmware jobs; [RAG 47341605480](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47341605480) passed 2/2 and [WLD 47341605265](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47341605265) passed 1/1. Prior exact build tuples at `4c067765`, `ce0173b` and `c96b29d` remain separately archived and their hashes are historical, not aliases for these images. The earlier local ESP-IDF rebuild remains **NOT-RUN** because this environment reports required compiler, CMake and Ninja tool registrations as uninstalled; this does not negate successful hosted target builds.
- **Native test artifacts:** latest exact-head [artifact 15844551759](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47341605343/artifacts/15844551759), archive SHA-256 `08a9540c976b262ce3018894f8bbae100ff275de77f5e7f611f6f4aee0004aee`. Earlier native artifacts [15842877773](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47340282427/artifacts/15842877773), [15843475582](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47338660726/artifacts/15843475582) and [15842140671](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283/artifacts/15842140671) remain historical.
- **Transfer cleanup:** the 2-second RPC deadline waits for submitted-transfer callbacks. The timeout path avoids ESP-IDF endpoint halt/flush/clear calls because the pinned APIs can block; if a transfer remains active, the host application stops without freeing USB-owned buffers. Reset the host board to recover. This fail-safe path is source-reviewed and buildable, but physical recovery is **NOT-RUN**.
- **Physical operation:** USB enumeration, host-to-worker RPC, disconnect/recovery and sustained operation are **NOT-RUN**. No audio-continuity or deadline claim is made.

A portable test result or target build does not establish physical USB operation or audio continuity.

## Offline golden replay and injected faults

[`tests/fixtures/clu05-v1-session.hex`](tests/fixtures/clu05-v1-session.hex) stores six direction-tagged frames: HELLO plus Q15 FIR transactions 1 and 2. The fixed session ID and zero timing fields make the transcript deterministic. It is a golden offline transcript generated from the production frame encoder and worker request executor; it is **not** a capture from a physical USB link.

The native suite fragments and replays the request frames through the production parser and `clu05_execute_request`, compares worker replies byte-for-byte with the fixture, then validates the replies with `clu05_validate_response`, which the host firmware also uses. Deterministic response-boundary injections assert:

- Corrupt CRC is rejected and a following valid frame is accepted.
- A missing response and a responder lost mid-frame produce no accepted response and reach the shared 2-second `CLU05_RPC_TIMEOUT_MS` deadline.
- A duplicate old response and a reordered future response are rejected as stale transaction IDs; the expected transaction is still accepted in the replay harness.

These are offline protocol tests. They do not execute ESP-IDF USB transfer callbacks, simulate controller recovery or establish physical disconnect behavior. Physical connector/power admission and all on-board trials remain **NOT-RUN**.
