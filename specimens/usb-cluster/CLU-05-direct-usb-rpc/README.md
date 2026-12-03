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
- **Portable tests:** hosted native CTest passes with GCC, `-Wall -Wextra -Wpedantic -Werror`, AddressSanitizer and UndefinedBehaviorSanitizer in [CI run 47223419297](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47223419297).
- **Firmware builds:** host and worker ESP32-S3 builds pass in hosted ESP-IDF 5.5.6 CI, pinned to IDF commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`. CI uploaded build receipts, SHA256SUMS, sdkconfig, firmware images, ELF/map files, bootloader, partition table and dependency locks: [host bundle](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47223419297/artifacts/15783520209), [worker bundle](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47223419297/artifacts/15783360815). The GitHub archive SHA-256 digests are `b262cff16ed6a002e029549db8ec0e14563c6e0e220515b86cc43ccee27ca50a` (host) and `8f7fa120b301627cb896f8260d823501921f492d0f8e4d17a285fe325f1178c5` (worker); GitHub lists them through 2027-03-03. Individual app SHA-256: host `6239c2f74c47d0daf89985eceaf65670351891ba892f6fc2b8db7a46dc87d963` (221,552 bytes), worker `540152bcd459ac6c6241ca6e95e4780ddcca3197b608822cf924dfbea2759e8b` (218,528 bytes).
- **Transfer cleanup:** the 2-second RPC deadline waits for submitted-transfer callbacks. The timeout path avoids ESP-IDF endpoint halt/flush/clear calls because the pinned APIs can block; if a transfer remains active, the host application stops without freeing USB-owned buffers. Reset the host board to recover. This fail-safe path is source-reviewed and buildable, but physical recovery is **NOT-RUN**.
- **Physical operation:** USB enumeration, host-to-worker RPC, disconnect/recovery and sustained operation are **NOT-RUN**. No audio-continuity or deadline claim is made.

A portable test result or target build does not establish physical USB operation or audio continuity.
