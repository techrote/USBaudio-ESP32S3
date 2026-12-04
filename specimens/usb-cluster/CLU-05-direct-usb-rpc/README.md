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
- **Mainline refresh:** current `main` at `21ec077427e4faac0a88d757763e86d1d671fb52` was integrated by ordinary merge commit `c978c55905bcb719ea98ec32659faca1415630b3`; protocol/replay work is commit `8eec07071dddd12c85e822f5056bb6a41f3819c1`, and the repository-root fixture lookup correction is commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b`. The artifact snapshot recorded below was built from source commit `66760390f260dfc47e500dbfe003e58179d213dc`, tree `4733fddf6fbcd79d01ae470e9a9c48ab8a742053`. Subsequent PR updates are documentation-only.
- **Portable tests:** the failure in [run 47334193401](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47334193401) at pre-fix head `7822f50` is retained: CTest passed, then the direct executable launch from repository root failed because the fixture loader did not try the repository-root path. Commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b` adds that fallback and a root-working-directory CTest regression. On the corrected head, Windows CMake 3.31.6/CTest passes 2/2 using MSVC 19.38.33145, direct execution from repository root passes, and WSL GCC 13.3 passes with warnings-as-errors, AddressSanitizer and UndefinedBehaviorSanitizer. Exact-head [CLU-05 run 47335857283](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283) passes the native protocol job and both target builds.
- **Hosted firmware builds:** exact-head [CLU-05 run 47343944069](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944069) built host and worker firmware from source `66760390f260dfc47e500dbfe003e58179d213dc`, tree `4733fddf6fbcd79d01ae470e9a9c48ab8a742053`, with ESP-IDF 5.5.6, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, and Xtensa GCC 14.2.0. Host app: 221,568 bytes, SHA-256 `d006d0a1ea46fe33eca0bdef4229e8371d71652b97afb3014914367ae97db68a`; [bundle 15845342914](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944069/artifacts/15845342914), archive SHA-256 `4733057895f0180e860667a2f307c8daae3510cef05d12c8d2e81595778dd70e`. Worker app: 218,528 bytes, SHA-256 `79aa8baaebf848e29f79f5aaae71da004dc1429445dafba14c9fbdf449467a00`; [bundle 15845183209](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944069/artifacts/15845183209), archive SHA-256 `06b6893b84eb2bcdc88de29196ae1e90c696052e6b5a580fcd9d60f4e5bc13a4`. Host and worker images were downloaded and rehashed against their receipts and `SHA256SUMS`. At this source snapshot, [RAG run 47343944216](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944216) passed 2/2 and [WLD run 47343943823](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343943823) passed 1/1. Prior exact build tuples at `418d5e9`, `4c067765`, `ce0173b` and `c96b29d` remain separately archived and their hashes are historical, not aliases for these images. The earlier local ESP-IDF rebuild remains **NOT-RUN** because this environment reports required compiler, CMake and Ninja tool registrations as uninstalled; this does not negate successful hosted target builds.
- **Native test artifacts:** [artifact 15846272326](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47343944069/artifacts/15846272326), archive SHA-256 `9a4150435265467477e069dc413afaa6bb4fca838d05206a1a095e1f9ceb40e4`. Earlier native artifacts [15844551759](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47341605343/artifacts/15844551759), [15842877773](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47340282427/artifacts/15842877773), [15843475582](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47338660726/artifacts/15843475582) and [15842140671](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283/artifacts/15842140671) remain historical.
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
