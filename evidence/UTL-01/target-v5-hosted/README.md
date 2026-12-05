# UTL-01 V5 hosted target artifact

This directory preserves the target bundle produced by the exact-head hosted CI run for PR #75. Use the hosted application image in this directory for physical qualification.

## Identity

- Source: `d5c2c7639aab42f5cd8e17209bbe412d7cf712cd`
- ESP-IDF: `880a203ae603d08a94d06aa01e0d6761958e5e9e` (5.5.6)
- Profile: ESP32-S3, UAC2, 48 kHz, stereo PCM16
- Hosted run: [47485480421](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47485480421)
- Hosted artifact: [15918546827](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47485480421/artifacts/15918546827), `utl01-target-d5c2c7639aab42f5cd8e17209bbe412d7cf712cd`
- Artifact archive digest: `sha256:2ed669b86176036cb9a5a13425c0e977be6167484a6ddec26832e2109b84d25c`
- Artifact retention expiry: 2027-03-05 05:45:55 UTC
- Application: `utl01_sequence.bin`, 226,976 bytes, SHA-256 `15fa9b8d09dbb18837af58873e3f9880553cca364a8eb59960114940810368af`

`PACKAGE-SHA256SUMS` verifies the preserved package files. `SHA256SUMS` is the original CI manifest for the application, bootloader, partition table, sdkconfig, dependency lock and descriptor audit. The CI receipt identifies exact SDK, component and artifact hashes. The native handoff receipt records the passing test against pinned TinyUSB `tusb_fifo.c` SHA-256 `9a0c6aca4d3f8590d9aa63506b5f3b727345057cb5045bb6151af2daa8bcba2e`.

## Local build comparison

The Windows local V5 application built from `fdf595cdd0a0376443fe61f66555527d29f7f926` is also 226,976 bytes, but its SHA-256 is `707a5f88b12e97cd2309ce16c06b8e5b44a4423efe4248616088fbf3eb186157`. A byte comparison found 74 differing bytes: the ESP-IDF app descriptor's `version` is `fdf595c` locally and `d5c2c76` in CI; its compile-time field differs; its embedded `app_elf_sha256` differs; and the one-byte image checksum plus appended 32-byte validation hash change as a result. The other image bytes are equal. The hosted embedded ELF hash was independently matched to the hosted ELF in the Actions artifact. The source delta between the two recorded revisions contains documentation/evidence only. ESP-IDF defines these app descriptor fields in the pinned [`esp_app_desc.h`](https://github.com/espressif/esp-idf/blob/v5.5.6/components/esp_app_format/include/esp_app_desc.h) and documents the segment and integrity layout in [App Image Format](https://github.com/espressif/esp-idf/blob/v5.5.6/docs/en/api-reference/system/app_image_format.rst). This is metadata-stamped output rather than an application-code change, but it is not byte-reproducible. Physical qualification should use the hosted image identified above.

## App-only physical installation

The board is expected to already have an ESP-IDF bootloader and partition table. The qualified operation writes only `utl01_sequence.bin` at application offset `0x10000`; it does not erase flash, rewrite the bootloader or partition table, or touch eFuses. Reidentify the owner-marked Sharpie board in ROM download mode before writing. Do not infer identity from a COM number alone, and leave unrelated ports untouched.

With the ESP-IDF Python environment active, the app-only command for the available esptool 4.x syntax is:

```powershell
python -m esptool --chip esp32s3 --port COMxx --baud 460800 --before no_reset --after no_reset write_flash --verify 0x10000 .\utl01_sequence.bin
python -m esptool --chip esp32s3 --port COMxx --before no_reset --after no_reset read_flash 0x10000 226976 .\readback.bin
Get-FileHash .\readback.bin -Algorithm SHA256
```

`--before no_reset` avoids toggling the board out of the ROM session; `--after no_reset` leaves it there so the readback can be checked before the owner resets into the app. The readback must be 226,976 bytes and hash to `15fa9b8d09dbb18837af58873e3f9880553cca364a8eb59960114940810368af`. Keep the sole write address at `0x10000`; do not erase flash or write other offsets. The installed image hash must be recorded before any physical result is attributed to V5.

## Qualification boundary

The hosted run establishes compilation, static descriptor validation and software tests only. The app-only write and readback against the hosted application SHA-256 above were subsequently reported PASS before the owner reset Sharpie. After reset, the 10 s and 5 min capture-only sequence boundaries passed. A later 30-minute capture had zero internal sequence errors but failed its predeclared nominal-duration boundary by 6,229 frames. Two blocking PortAudio duplex trials failed sequence continuity; a split-client capture with separate playback remained exploratory and its post-run HID snapshot showed playback callback errors. The recorder strict verdict remains `INCONCLUSIVE` when the sequence oracle is run separately. QPC-derived rate estimates are preliminary, not calibrated clock qualification. The in-run app hash was not reread. See the [post-reset qualification record](../physical/sharpie-pr75-after-reset-qualification-20261205.json) and [evidence index](../README.md#post-reset-30-minute-capture-and-duplex-investigation--2026-12-05). Full-duplex, lifecycle/reconnect, suspend, calibrated clock, USB-wire delivery and latency gates remain unqualified; PR #75 stays Draft/HOLD.
