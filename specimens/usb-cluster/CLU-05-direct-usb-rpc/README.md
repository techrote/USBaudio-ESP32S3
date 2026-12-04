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
- **Mainline refresh:** current `main` at `21ec077427e4faac0a88d757763e86d1d671fb52` was integrated by ordinary merge commit `c978c55905bcb719ea98ec32659faca1415630b3`; protocol/replay work is commit `8eec07071dddd12c85e822f5056bb6a41f3819c1`, and the repository-root fixture lookup correction is commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b`. Current PR head is `c96b29dd6f371893caa4838ba8a5388af1520ea9`.
- **Portable tests:** the failure in [run 47334193401](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47334193401) at pre-fix head `7822f50` is retained: CTest passed, then the direct executable launch from repository root failed because the fixture loader did not try the repository-root path. Commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b` adds that fallback and a root-working-directory CTest regression. On the corrected head, Windows CMake 3.31.6/CTest passes 2/2 using MSVC 19.38.33145, direct execution from repository root passes, and WSL GCC 13.3 passes with warnings-as-errors, AddressSanitizer and UndefinedBehaviorSanitizer. Exact-head [CLU-05 run 47335857283](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283) passes the native protocol job and both target builds.
- **Hosted firmware builds:** exact-head [CLU-05 run 47335857283](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283) built host and worker firmware with ESP-IDF 5.5.6, commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, Xtensa GCC 14.2.0. Host app: 221,568 bytes, SHA-256 `f0613bc7b32009a65fea20f08f7d348db8414f9017ec2333efe44378d1702d48`; [bundle 15840603698](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283/artifacts/15840603698), archive SHA-256 `c81a8aa951a0ce5f5fe76b2e61403aae3ab68b099b35268a6712bbdbb100300d`. Worker app: 218,528 bytes, SHA-256 `95254c51ef69746d19169853081e9598d99638b1e7cbd0a841b5b46a5b1e5188`; [bundle 15841023942](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283/artifacts/15841023942), archive SHA-256 `c7976b4a437f61a5076f3f09cdee5989209d4072b35c8d5efbb3647e4bca04a8`. The images were independently downloaded and rehashed against their build receipts. The earlier local ESP-IDF rebuild remains **NOT-RUN** because this environment reports required compiler, CMake and Ninja tool registrations as uninstalled; this does not negate the successful hosted target builds. The native fixture correction changes no firmware source.
- **Native test artifacts:** current exact-head [artifact 15842140671](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47335857283/artifacts/15842140671), archive SHA-256 `ea96c54a048004ebe6764eee15e3e5e3644c42105a3658abaf3152a0f5fe400a`. The pre-change artifact [15812398811](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275489093/artifacts/15812398811), archive SHA-256 `b975ee99ed67acae60c94f7b6606c3fb17f1872af39fc5b0cf5a86e2f6ebc446`, remains historical.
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
