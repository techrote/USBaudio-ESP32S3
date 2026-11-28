# TRN-01 qualification record

**Record date:** 2026-11-28

**Status:** Draft / HOLD — implementation and build pass; physical qualification NOT-RUN

**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)

**Firmware source commit:** `8bf823d8479631e30f43f8282ef289e06f68f7cf`

This record separates compiled evidence and host inventory from physical USB Audio Class operation. No on-wire UAC descriptor, Windows UAC endpoint, audio capture, latency result or physical integrity result is claimed.

## Build and artifacts

Reproduce from the pinned Windows ESP-IDF 5.5.6 environment:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
cmd /d /c build.cmd
```

The source commit builds successfully for ESP32-S3. Toolchain: ESP-IDF `v5.5.6` source `880a203ae603d08a94d06aa01e0d6761958e5e9`, `xtensa-esp-elf-gcc 14.2.0_20260121`, Python `3.12.10`, esptool `4.14.0`. Exact component versions and content hashes are in `firmware/dependencies.lock`.

| Artifact | Size | SHA-256 | Status |
| --- | ---: | --- | --- |
| [Application image](evidence/artifacts/trn01-uac2-48k-stereo-pcm16.bin) | 240,480 bytes | `45b4aec0539f646fdb192a438eb353e2a54ea526f93a6e9df1e97d24964b81c1` | Committed build artifact; not flashed |
| ELF, generated at `firmware/build/trn01_uac.elf` | 4,273,828 bytes | `7252919461571bdfb0e6e7caf1bb72c003e4e95e394ce711e7e7e3e15541ad1e` | Local build output; descriptor extraction source |
| ESP-IDF bootloader, generated at `firmware/build/bootloader/bootloader.bin` | 20,464 bytes | `068b7c36179d4527e257e50fdb80143a406aeb1a5a3702bc20d91408885de283` | Generated, not flashed |
| Partition table, generated at `firmware/build/partition_table/partition-table.bin` | 3,072 bytes | `7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820` | Generated, not flashed |

The app occupies 240,480 bytes of the 1 MiB app partition; 808,096 bytes remain. The exact ELF USB descriptor arrays and validation results are in [descriptor-evidence.json](evidence/descriptor-evidence.json). The ELF extraction validates device/configuration lengths, interface alternates, endpoint sizes and counts, the AudioControl total length, and both Type-I PCM16 format descriptors. It is compile-time evidence only. `onWireCapture` is `null`.

## Host utility

The Windows utility is pinned to .NET SDK `10.0.402`, NAudio `3.3.0` and HidSharp `2.6.4`. `dotnet restore --locked-mode` passed. Release build passed with 0 warnings and 0 errors. `self-check` passed without hardware access: deterministic pattern repeat, PCM provider byte match, correlation offset 12,345 frames, exact synthetic sample comparison (0 mismatches), and synthetic relative clock drift 0 ppm.

[The pre-install host record](evidence/windows-preinstall-baseline.json) is Windows 11 Pro build `26300`. It contains two active Realtek render endpoints, no active capture endpoint, no TRN-01 UAC endpoint and no TRN-01 HID interface. WASAPI returned an exact shared-mode format result (`S_OK`, no closest format) and exclusive exact support for PCM16 stereo/48 kHz on those Realtek render endpoints. This does not establish native hardware format because Windows can still process shared-mode client streams. These results do not describe TRN-01. No target Windows endpoint format, channel mapping, shared/exclusive operation or DAW behavior has been verified.

## Board identification and flash boundary

Windows identifies COM22 and COM23 as ESP32-S3 USB Serial/JTAG interfaces (`VID 303A`, `PID 1001`), not USB-UART bridge interfaces. Their flash reads were each 4 MiB and contained only `0xFF`. COM22's private read has SHA-256 `0dc8e79f4bbd9837d8f17e9e6050eed696530921d1fd215ab24a59458215decc`. Backup files are kept outside the repository; only size, hash and erased-state evidence are recorded here.

The board model, connector silkscreen and physical D+/D− trace have not been identified. The candidate uses the ESP32-S3 native USB pair, GPIO19/20. ESP-IDF's USB Serial/JTAG and USB-OTG device use the shared internal PHY, so Serial/JTAG logging is unavailable while UAC owns it. The selected cable/connector must be confirmed by actual UAC enumeration.

On a blank flash, the standard ESP-IDF bootloader at `0x0000`, partition table at `0x8000`, and app at `0x10000` must all be written for persistent startup. The owner authorized new firmware writes, and separately prohibited boot-configuration changes. The install script is therefore gated and no write was made. [flash.ps1](firmware/flash.ps1) allowlists COM22/COM23, requires `-AllowBootloaderAndPartitionWrite`, takes a fresh 4 MiB private backup and hash receipt, then invokes the pinned `idf.py flash`. It does not write eFuses.

### Install and recovery procedure — awaiting the boot-configuration gate

After explicit authorization for the standard bootloader and partition-table writes, use one selected board, initially COM22:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
.\flash.ps1 -Port COM22 -BackupDirectory <private-directory-outside-repository> -AllowBootloaderAndPartitionWrite
```

The script's private pre-write image and `.receipt.txt` are the rollback record. If an app image fails to boot, reset into the ESP32-S3 ROM USB Serial/JTAG downloader and reconnect to the same allowlisted COM port; the ROM downloader does not depend on the app image. To restore the exact pre-write state, use the pinned ESP-IDF/esptool environment to write the corresponding private full-flash backup at address `0x0`, then read back 4 MiB and compare SHA-256 with the receipt. For these currently blank boards, that restore image is all `0xFF` and returns the part to its erased ROM-download state. No recovery operation has been run.

## Physical qualification gates

| Gate | State | Required evidence |
| --- | --- | --- |
| Native USB Audio Class enumeration | NOT-RUN | Host USB capture, Windows device/interface IDs and observed descriptors |
| Windows playback/recording endpoints | NOT-RUN | Exact endpoint names, format/channel probes and driver results |
| WASAPI shared and exclusive streaming | NOT-RUN | Per-mode raw source/capture WAV and JSON host/device counters |
| Digital identity and sample integrity | NOT-RUN | Sample-index alignment, exact mismatch count, max/RMS error and discontinuity receipts |
| Roundtrip latency | NOT-RUN | WASAPI playback/capture QPC and device positions with selected buffering settings |
| Clock drift | NOT-RUN | Repeated time-separated correlation windows and relative-rate estimate |
| Buffer occupancy / startup / processing | NOT-RUN | Firmware ring watermarks, host/device positions and controlled buffer sweep |
| Sustained operation and reconnect | NOT-RUN | Stress capture, errors/counters, suspend/resume and reconnect evidence |
| DAW and ASIO | NOT-RUN | Host DAW routing trial; no ASIO support is implied by UAC enumeration |

The Windows utility's `run` and `stress` commands implement the capture and receipt path but have not been run against TRN-01. User authorization to flash firmware did not authorize the separately prohibited bootloader/partition-table changes, so physical USB audio remains blocked pending that specific approval.
