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
- **Mainline refresh:** current `main` at `21ec077427e4faac0a88d757763e86d1d671fb52` was integrated by ordinary merge commit `c978c55905bcb719ea98ec32659faca1415630b3`; protocol/replay work is commit `8eec07071dddd12c85e822f5056bb6a41f3819c1`, and the repository-root fixture lookup correction is local commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b`.
- **Portable tests:** the pre-change exact-head native suite passed in [CLU-05 run 47275489093](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275489093) at `d461fdd`. In [exact-head run 47334193401](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47334193401) at pre-fix head `7822f50`, CTest passed but the post-CTest direct executable launch from repository root failed because the fixture loader did not try the repo-root path. Commit `4de0e741ec38783f49c3a2a0f5254d4cb2d2164b` adds that fallback and a root-working-directory CTest regression. With the correction, Windows CMake 3.31.6/CTest passes 2/2 using MSVC 19.38.33145, direct execution from repository root passes, and WSL GCC 13.3 passes with warnings-as-errors, AddressSanitizer and UndefinedBehaviorSanitizer. The correction has not yet been hosted.
- **Hosted firmware builds:** the host and worker ESP-IDF 5.5.6 builds passed in run 47334193401 at `7822f50`, despite that run's separate direct native-executable failure. The earlier pre-change host and worker bundles are [15812319280](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275489093/artifacts/15812319280) and [15813126799](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275489093/artifacts/15813126799), with archive SHA-256 `af4f26998099f7e5b81d54e42e3218e6fd5405abe22db08b164fcfb35591944a` and `57880d39f3d78a7d46999e7e5523e548f0733c7728fea17d3c0a4c2cfaaabcc1`. A local ESP-IDF rebuild was **NOT-RUN** because this environment's ESP-IDF export reports the required compiler, CMake and Ninja tools as uninstalled. The latest correction only changes native fixture lookup and CTest working directory; it does not change firmware source.
- **Current native test artifact:** pre-change run [15812398811](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275489093/artifacts/15812398811), archive SHA-256 `b975ee99ed67acae60c94f7b6606c3fb17f1872af39fc5b0cf5a86e2f6ebc446`.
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
