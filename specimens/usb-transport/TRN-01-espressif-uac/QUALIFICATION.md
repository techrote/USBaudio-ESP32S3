# TRN-01 qualification record

**Record date:** 2026-11-28
**Disposition:** Draft/HOLD — pinned build PASS; physical USB audio NOT-RUN
**Issue:** [USB-TRANSPORT-001 (#1)](https://github.com/techrote/USBaudio-ESP32S3/issues/1)
**Candidate PR:** [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23)
**Firmware source commit:** `ad7c26e7a21f8096bbcadaf35429a76238a30ce4`

This record separates build evidence, host software checks and physical USB evidence. The current evidence proves that the pinned target firmware builds and that the compiled descriptor bytes match the intended fixed profile. It does not yet prove that the device boots, enumerates as UAC, streams or meets integrity/latency targets.

## Correction to the prior qualification snapshot

The earlier snapshot described both boards as erased and treated standard bootloader/partition-table writes as unauthorized. Fresh pre-write inspection found that Board A / COM22 contains a prior ESP-IDF 4.4.7 `arduino-lib-builder` application. The full 4 MiB flash was privately backed up and size/hash verified. The owner has explicitly authorized the ordinary ESP-IDF bootloader, partition-table and application writes required for Board A. That authorization removes the previous install-approval blocker; no write has occurred yet. The private flash image, hash receipt and machine-specific device identifiers remain outside this repository. Board B / COM23 remains reserved and unprogrammed by this mission.

## Firmware build and artifacts

Reproduce on Windows with the pinned environment:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
cmd /d /c build.cmd
```

`build.cmd` rejects an ESP-IDF folder or source commit mismatch, then reconfigures the locked dependencies, applies three version-checked `usb_device_uac` 1.3.2 patches and builds for ESP32-S3. A stale ignored `sdkconfig` initially overrode the committed playback restart interval with 10 ms instead of the profile's 100 ms and produced a superseded local image. After aligning that local setting to `sdkconfig.defaults`, a full 1,071-step target rebuild and repeat build produced identical Windows app images. The normalized local `sdkconfig` SHA-256 is `81d45ade93850d1601225eced7e7cfd098d7343d3ed5da510f68d6f99fcec7bb`.

The successful Linux hosted build on source `add7ba26392c126066b6ceaf320619f68603a4cb` used the same ESP-IDF commit, Xtensa toolchain release `esp-14.2.0_20260121`, and normalized `sdkconfig` content, but emitted different application and bootloader hashes. The Windows build hashes below are the exact images the guarded installer will write. The cause of cross-host binary variance has not been isolated, so only same-Windows-environment repeatability is claimed. Hosted hashes and run links are retained in `evidence/qualification.json`.

| Artifact | Offset | Size | SHA-256 |
| --- | ---: | ---: | --- |
| [Application image](evidence/artifacts/trn01-uac2-48k-stereo-pcm16.bin) | `0x10000` | 241,936 B | `d1a162aff130f487f2b4e3137efa8c428b604c35306bd9d1c8b9307ff812e055` |
| [ESP-IDF bootloader](evidence/artifacts/trn01-esp-idf-v5.5.6-bootloader.bin) | `0x0000` | 20,464 B | `0b689a66228d127d4c8b10956410e8cff273d30360b5867bd13fa753cdeec569` |
| [Partition table](evidence/artifacts/trn01-esp-idf-v5.5.6-partition-table.bin) | `0x8000` | 3,072 B | `7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820` |
| Local generated ELF | — | 4,280,580 B | `09813751b877c976294f4e2a194f054dac8490e7b32363aeb797f802350d7499` |

The app partition is 1,048,576 bytes, leaving 806,640 bytes free. The local build receipt also records ESP-IDF commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, compiler `xtensa-esp-elf-gcc 14.2.0_20260121`, Python `3.12.10`, esptool `4.14.0` and the SHA-256 of `firmware/dependencies.lock`.

## Compiled descriptor evidence

[descriptor-evidence.json](evidence/descriptor-evidence.json) extracts the exact arrays from the built ELF. Its parser passed checks for the 261-byte configuration, four interfaces and streaming alternates, 93-byte AudioControl collection, endpoint counts/types/intervals/max packet sizes, fixed 48 kHz clock controls, and stereo PCM16 Type-I format descriptors.

| Address | Direction from host | Function | Max packet |
| --- | --- | --- | ---: |
| `0x01` | OUT | Host playback to device | 196 B |
| `0x81` | IN | Explicit playback feedback | 4 B |
| `0x82` | IN | Device capture to host | 196 B |
| `0x83` | IN | HID status | 64 B |

The two PCM directions use 2 channels, 16-bit samples in 2-byte subslots at 48 kHz. The descriptor permits one extra four-byte stereo frame per full-speed frame. `onWireCapture` remains `null`; the evidence is build-reproduced ELF data, not hardware enumeration.

## Host utility

The Windows utility uses .NET SDK `10.0.402`, NAudio `3.3.0` and HidSharp `2.6.4`, pinned by its package lock. `dotnet restore --locked-mode` passed; the Release build passed with 0 warnings and 0 errors. `self-check` passed without hardware access, including deterministic PCM generation, exact sample alignment/correlation and negative rejection of incorrect samples, channel swaps, silence, truncation, incomplete frames, inserted/dropped/duplicated samples, wrong endpoint selection and stale/unapplied/unavailable HID acknowledgements.

The self-check is HOST-QUALIFIED software evidence only. A local attempt to run the native C core test could not compile because this Windows host does not provide `pthread.h`. Hosted run [46110178915](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46110178915) exposed three qualification defects, all corrected: the ring test expected frames 4–11 instead of the admitted 5–12; descriptor extraction lacked a locked `pyelftools` dependency; and the Windows workflow checked `selfCheck` although the utility emits `outcome`. On retry [46110759991](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46110759991), native CTest and the Windows utility passed, and the target firmware compiled. Descriptor extraction then failed because its new shell step used system Python without `pip`. The workflow now reactivates the pinned ESP-IDF environment in that step (source commit `ad7c26e7a21f8096bbcadaf35429a76238a30ce4`); the next hosted retry is pending. The board evaluator has not yet opened a target WASAPI or HID endpoint.

## Board preflight and install procedure

Current Windows PnP inspection identifies COM22 and COM23 as ESP32-S3 USB Serial/JTAG (`VID:PID 303A:1001`), not USB-UART bridges. Board A / COM22 is ESP32-S3 QFN56 revision 0.2 with XMC 4 MiB flash; the private pre-write backup and security summary were revalidated. Secure boot and flash encryption are disabled; native USB/ROM download recovery remains enabled. eFuses were read only. No board has been written during this mission yet.

The owner authorized Board A installation. After the source, artifact and receipt commits are present and the hosted checks complete, run the allowlisted script with a private backup directory outside the repository:

```powershell
cd specimens/usb-transport/TRN-01-espressif-uac/firmware
$backup = Join-Path $env:LOCALAPPDATA 'USB-UAC-001R\private\2026-11-28'
.\flash.ps1 -Port COM22 -BackupDirectory $backup
```

Before any write, `flash.ps1` verifies the current COM22 PnP interface, exact source/build receipts, application/bootloader/partition artifact hashes, ESP32-S3 revision, XMC flash ID and capacity, read-only security state and absence of another esptool/ESP-IDF flash process. It then takes and verifies a fresh private 4 MiB backup. It writes only Board A, reads back the written regions and publishes a hash-only readback receipt. It does not touch COM23, eFuses, Windows drivers or wiring.

To restore the pre-write full-flash image if needed, use the pinned ESP-IDF esptool and the corresponding private backup at offset `0x0`, then read back 4 MiB and compare its SHA-256 with the private receipt. The ordinary ROM downloader remains the recovery path if the application does not boot. The firmware uses the shared native USB PHY for OTG; the USB Serial/JTAG interface is expected to disappear while UAC owns the PHY and return after reset. Physical connector routing is confirmed only if UAC enumerates on the connected port.

## Mandatory acceptance gates

| Gate | State | Current evidence / next action |
| --- | --- | --- |
| Pinned firmware build | PASS local and hosted target compile | Hosted build completed; descriptor evidence step is pending a corrected Python environment retry. |
| Numerical identity and buffering tests | PASS hosted CTest | Exhaustive identity, gain/routing, frame alignment, ring edge/wraparound, randomized, concurrent and lifecycle cases passed on run 46110759991. |
| Descriptor validation | PASS locally; hosted retry pending | ELF extraction passed locally; hosted extraction still pending; on-wire capture remains NOT-RUN. |
| Windows utility build and offline tests | PASS local and hosted | Locked Release build and offline positive/negative self-check passed; no hardware was accessed by these checks. |
| Physical Windows UAC enumeration | NOT-RUN | Install Board A; inspect host class binding/endpoints and capture descriptors. |
| Stereo playback | NOT-RUN | Use an explicit Windows render endpoint and known deterministic signal. |
| Stereo capture | NOT-RUN | Capture internally generated deterministic PCM. |
| Simultaneous duplex operation | NOT-RUN | Run playback and capture concurrently. |
| Exact identity qualification | NOT-RUN | Exclusive-mode or validated bit-exact path; zero unexplained sample mismatches. |
| Sustained streaming | NOT-RUN | Run several-minute trial, retain PCM and counters. |
| Stream lifecycle and recovery | NOT-RUN | Stop/restart, reconnect, suspend/resume and stale-state checks. |
| Useful onboard DSP | NOT-RUN | Start only after physical transport and identity gates pass. |
| Internally generated instrument | NOT-RUN | Outstanding; depends on qualified capture output path. |
| Wireless expansion | NOT-RUN / OPTIONAL | Do not begin before single-board acceptance. |
| DAW routing / ASIO | NOT-RUN | A standard endpoint routing trial remains outstanding; no native ASIO claim. |

All raw physical audio, timing and recovery measurements remain outstanding. Keep the PR Draft/HOLD and do not merge automatically.
