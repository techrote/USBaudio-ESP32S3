# CMP-01 — CDC bulk Q15 block compute

**Issue:** [DAW-COMPUTE-001 (#5)](https://github.com/techrote/USBaudio-ESP32S3/issues/5)

**Candidate:** CMP-01, one independent compute specimen
**Disposition:** Draft/HOLD; physical USB/host qualification is NOT-RUN.

## Hypothesis and scope

A very small, stateless fixed-point block processor can be submitted through the ESP32-S3's native USB-OTG CDC-ACM serial interface and returned exactly. This implementation makes the host pay the full submit-to-result cost explicitly; it does not claim that USB bulk is a real-time audio path or that offloading beats local computation.

The service processes one signed Q15 sample vector at a time, with a maximum of 128 samples and a one-job device queue. The 8-tap FIR starts with zero history for every block. The same scalar integer kernel is implemented as a Python host reference and as portable C in the firmware. Input and output values are little-endian signed 16-bit integers. The host checks every returned sample exactly.

This uses **CDC-ACM class endpoints**, not a vendor-specific USB interface: the application's private binary records travel over CDC's bulk OUT and bulk IN endpoints. The pinned Espressif `esp_tinyusb` wrapper supplies the CDC descriptors and device stack; the target is USB full-speed on the ESP32-S3 native OTG port. The ESP-IDF v5.5.6 pinned example uses the same `tinyusb_driver_install`, `tinyusb_cdcacm_init`, RX callback, and CDC read/write APIs. No serial driver is supplied or modified here; Windows 11, Linux, and macOS CDC port discovery and traffic are physical qualification gates.

Not included: UAC audio, analog codec, DAW plug-in, real-time callback, radio, CYD/FM-1, peer/cluster support, persistent DSP state, firmware update path, or custom USB VID/PID. No board revision or native connector has been identified for physical qualification.

## Wire protocol v1

CDC is a byte stream, so protocol frames carry both a bounded payload length and integrity checks. Integer fields are little-endian. Each frame starts with a fixed 24-byte header:

| Offset | Size | Field |
| ---: | ---: | --- |
| 0 | 4 | ASCII `CMP1` magic |
| 4 | 1 | version, `1` |
| 5 | 1 | kind: request `1`, response `2` |
| 6 | 1 | opcode: `0` capabilities, `1` Q15 FIR8 |
| 7 | 1 | response status; requests must set zero |
| 8 | 4 | transaction ID, echoed by the response |
| 12 | 2 | payload length |
| 14 | 2 | reserved, must be zero |
| 16 | 4 | IEEE CRC-32 of payload |
| 20 | 4 | IEEE CRC-32 of header bytes 0–19 |

The maximum request payload is 258 bytes: a 16-bit sample count plus 128 Q15 samples. A FIR response is at most 262 bytes: device compute time in microseconds, sample count, and 128 Q15 outputs. There is no heap allocation based on a received length. The parser resynchronizes on `CMP1`, validates the header before trusting its length, expires an incomplete frame after 250 ms without bytes, and discards over-limit input. The host defaults to a 1-second full-response deadline, requires exact transaction/opcode echo, and flushes stale input before a new transaction.

Statuses are `OK`, `BAD_FRAME`, `BAD_VERSION`, `BAD_OPCODE`, `BAD_LENGTH`, `BAD_PAYLOAD`, `BAD_CRC`, `BUSY`, `TIMEOUT`, `QUEUE_OVERFLOW`, and `INTERNAL`. The device uses a four-chunk CDC receive queue, one queued compute job, and a two-response queue. Queue-full/response-flush failures are counted in logs and become host-visible timeouts if no complete response can be delivered. Disconnect/reopen is the owner-side recovery path; the host tool does not toggle reset, DTR or RTS.

## DSP definition

Coefficients in Q15 are `[16384, 8192, 4096, -2048, 1024, -512, 256, -128]`. For output index `n`, the accumulator is `sum(input[n-k] * coefficient[k])` for available samples only; earlier samples are zero. Divide the signed accumulator by 32768, round half away from zero, then saturate to signed 16-bit. The coefficient absolute sum is 32640, so all legal inputs fit the checked accumulator. The golden impulse vector `[16384, 0, 0, 0, 0, 0, 0, 0]` produces `[8192, 4096, 2048, -1024, 512, -256, 128, -64]`.

The returned `device_compute_us` times the C operation and response packing. The host benchmark measures request-write through fully received/CRC-checked response, host process CPU during that transaction, and matched local Python wall/CPU time. Host generation, serial-port open and the capability query are outside per-block timing. The device timer is not a USB-wire measurement. Use the results to expose transfer/scheduling overhead, including negative offload results.

## Pins and upstream basis

- ESP-IDF **5.5.6**, immutable commit [`880a203ae603d08a94d06aa01e0d6761958e5e9e`](https://github.com/espressif/esp-idf/tree/880a203ae603d08a94d06aa01e0d6761958e5e9e). The local build refuses another revision.
- `espressif/esp_tinyusb` **exactly 2.0.0**; generated Component Manager `dependencies.lock` also fixes the transitive TinyUSB package hash/version.
- Python 3.12.8 in hosted CI; `pyserial==3.5` for explicit host CDC access. Offline protocol tests otherwise use Python's standard library.
- Primary upstream usage contract: [esp_tinyusb 2.0.0 registry page](https://components.espressif.com/components/espressif/esp_tinyusb/versions/2.0.0); [ESP-IDF v5.5.6 CDC serial example manifest](https://github.com/espressif/esp-idf/blob/880a203ae603d08a94d06aa01e0d6761958e5e9e/examples/peripherals/usb/device/tusb_serial_device/main/idf_component.yml); [same pinned example source](https://github.com/espressif/esp-idf/blob/880a203ae603d08a94d06aa01e0d6761958e5e9e/examples/peripherals/usb/device/tusb_serial_device/main/tusb_serial_device_main.c).

No upstream source is copied into the specimen. The exact package archive identity, resolved lock, compiler, config, firmware outputs and hashes are recorded under [`evidence/build/`](evidence/build/) after the local target build. The pinned Espressif SDK/toolchain licenses remain upstream-owned.

## Build and host use

In the pinned Windows Espressif installation used for the local reproduction:

```powershell
cmd /d /c specimens\daw-compute\CMP-01-cdc-fir\firmware\build.cmd
python specimens\daw-compute\CMP-01-cdc-fir\host\run_offline_tests.py
python -m pip install -r specimens\daw-compute\CMP-01-cdc-fir\host\requirements.txt
python specimens\daw-compute\CMP-01-cdc-fir\host\cmpctl.py list
python specimens\daw-compute\CMP-01-cdc-fir\host\cmpctl.py info --port COM12
python specimens\daw-compute\CMP-01-cdc-fir\host\cmpctl.py run --port COM12 --samples 128 --seed 23063
python specimens\daw-compute\CMP-01-cdc-fir\host\cmpctl.py benchmark --port COM12 --sizes 8 32 64 128 --repeats 30
python specimens\daw-compute\CMP-01-cdc-fir\host\cmpctl.py selftest --port COM12
```

`COM12` is an example only. Choose the exact port explicitly; `list` never opens a port. CDC line coding is set to 115200 for host API compatibility but does not limit USB bulk rate. `run` saves raw little-endian input/output samples and a JSON report. `benchmark` saves per-size timing summaries, including local reference CPU and full host-to-device-to-host latency. The utility refuses mismatched output and returns nonzero on malformed records, device errors, or timeouts.

The offline suite covers protocol framing/CRC, declared bounds, truncated records, exact FIR vectors, partial host reads, stale transaction IDs, corrupt replies, device status errors and host timeout. Hosted CI also builds and executes the portable C firmware-core conformance witness and builds the exact ESP32-S3 image. The local conformance witness is NOT-RUN if no native C compiler is installed; the cross target build still compiles that same C core.

## Qualification gates and owner evaluation

| Gate | State | Boundary |
| --- | --- | --- |
| Firmware target | BUILD-REPRODUCED after pinned IDF build; artifact hashes in receipt | Compilation only |
| Offline reference/protocol | HOST-REPRODUCED for recorded test source and result | Python/native host behavior, not target execution |
| Host CDC enumeration/traffic | NOT-RUN | Requires identified ESP32-S3 board and native data port |
| Exact physical output/selftest | NOT-RUN | Requires owner-approved image write to identified board |
| Submission-to-result / CPU comparison | NOT-RUN | Requires connected target, fixed host and retained benchmark report |
| Real-time DAW behavior | OUT-OF-SCOPE | USB bulk has no periodic deadline guarantee |

Physical evaluation is manual and separately authorized. Identify the exact S3 module/board and connector, record existing image/recovery route, and obtain explicit owner approval before any firmware write. Use the build receipt's app, bootloader, partition table and `flasher_args.json` only as a matched set. Verify the system enumerates as CDC-ACM with the host's existing class driver, select its port explicitly, then run `info`, `selftest`, `run`, and `benchmark`. Retain full JSON/raw outputs and report the board revision, USB controller/port, OS/driver, firmware SHA, repetitions, invalid/error counts and reconnect result. No driver installation, wiring changes, reset, eFuse action, firmware write or claimed physical success is authorized by this specimen PR.

## State

**IMPLEMENTED / BUILD-QUALIFIED / HOST-QUALIFIED / PHYSICAL NOT-RUN. Draft/HOLD.** This record only advances after its checked artifacts and offline receipts are present. The default descriptor retains Espressif's pinned development identity; the specimen does not assert an allocated USB VID/PID or production identity.
