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
- **Mainline refresh:** PR #49's current-main base `04056385d3704f9176fb6ff7a73807bb85121ac4` was integrated by ordinary merge commit `54f37a1d55fe7a10846f39d5c6a989727b03674d`. Protocol/replay work remains commit `8eec07071dddd12c85e822f5056bb6a41f3819c1`, and the repository-root fixture lookup correction remains commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b`. The most recent downloaded and rehashed image snapshot was built from source `54f37a1d55fe7a10846f39d5c6a989727b03674d`, tree `11a9ee07f8ced451b08862377229af85c6ae7fc9`.
- **Portable tests:** the failure in [run 47334193401](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47334193401) at pre-fix head `7822f50` is retained: CTest passed, then the direct executable launch from repository root failed because the fixture loader did not try the repository-root path. Commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b` adds that fallback and a root-working-directory CTest regression. On the corrected head, Windows CMake 3.31.6/CTest passes 2/2 using MSVC 19.38.33145, direct execution from repository root passes, and WSL GCC 13.3 passes with warnings-as-errors, AddressSanitizer and UndefinedBehaviorSanitizer. Exact-head [CLU-05 run 47335857283](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283) passes the native protocol job and both target builds.
- **Hosted firmware builds:** exact-head [CLU-05 run 47346725534](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47346725534) built host and worker firmware from source `54f37a1d55fe7a10846f39d5c6a989727b03674d`, tree `11a9ee07f8ced451b08862377229af85c6ae7fc9`, using ESP-IDF v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e` and Xtensa GCC 14.2.0. Host app: 221,568 bytes, SHA-256 `25f416ace19ff6a0a59de6a33e58235a61eb93bb5ec2df65fcdd563d5263829f`; [artifact 15847877872](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47346725534/artifacts/15847877872). Worker app: 218,528 bytes, SHA-256 `d8e2f7303ed32417d439dfea405bde563445fef8f5ab3c0bb64ae967e1cfb100`; [artifact 15848380698](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47346725534/artifacts/15848380698). Both images were downloaded and rehashed against their receipts and SHA256SUMS. [RAG run 47346725593](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47346725593) passed 2/2 and [WLD run 47346725470](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47346725470) passed 1/1. This totals 6/6 jobs. Earlier artifact tuples at `6676039`, `418d5e9`, `4c067765`, `ce0173b` and `c96b29d` remain historical snapshots.
- **Native test artifact:** [artifact 15847313599](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47346725534/artifacts/15847313599) is from the same exact-head run. Earlier native artifact bundles remain historical and are linked from their original workflow runs.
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
