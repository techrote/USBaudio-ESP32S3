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
- **Portable tests:** hosted native CTest passes with GCC, `-Wall -Wextra -Wpedantic -Werror`, AddressSanitizer and UndefinedBehaviorSanitizer in [CI run 47218224247](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47218224247).
- **Firmware builds:** host and worker ESP32-S3 builds pass locally and in hosted ESP-IDF 5.5.6 CI, pinned to IDF commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`. CI uploaded build receipts, SHA256SUMS, firmware images, ELF/map files, bootloader, partition table and dependency locks: [host bundle](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47218224247/artifacts/15781015477), [worker bundle](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47218224247/artifacts/15780357052). The GitHub archive SHA-256 digests are `53d51276023690ea1b5a0849536c88baafece16fde5b98cef2fc5991a418c612` (host) and `ed46084c70880c6ce266cf9a4f9d47780706798f5b685093167c378cf057201d` (worker); GitHub lists them through 2027-03-03.
- **Transfer cleanup:** after endpoint halt/flush, the host waits at most 2 seconds for submitted-transfer callbacks. If a transfer still has not retired, the application stops without freeing its live transfer buffers; reset the host board to recover. This fail-safe path is source-reviewed and buildable, but physical recovery is **NOT-RUN**.
- **Physical operation:** USB enumeration, host-to-worker RPC, disconnect/recovery and sustained operation are **NOT-RUN**. No audio-continuity or deadline claim is made.

A portable test result or target build does not establish physical USB operation or audio continuity.
