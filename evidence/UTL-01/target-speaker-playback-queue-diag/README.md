# UTL-01 playback-queue diagnostic ID 3 build

Disposition: target build, compiled descriptor audit, app-only install/readback, Windows UAC enumeration and Feature GET_REPORT PASS; strict full-stream playback FAIL with target-prefix PASS.

This is the diagnostic-only build of the same speaker playback queue profile used for the Sharpie stop-tail campaign. It adds an on-demand HID Feature report ID 3 for firmware queue, FIFO and callback observations. It does not prove USB OUT wire delivery.

## Firmware image

| Artifact | Size | SHA-256 |
|---|---:|---|
| [`utl01_sequence.bin`](utl01_sequence.bin) application | 229,824 bytes | `900d1805e38ea842f01a93d76e0cdd760ca576ff32a0cdea94d43dcf382b2916` |
| `bootloader.bin` provenance only | 20,464 bytes | `bab223470e69b26c6314f4e05221e4701e6f387f320fe5ad4707923abe981ffa` |
| `partition-table.bin` provenance only | 3,072 bytes | `7f00b6c042a89b15b0cac534f82ed988caf29278ff5700b0c511eb1b5bb7c820` |

The physical experiment is app-only: `utl01_sequence.bin` was written to offset `0x10000` on pink-marked Sharpie in ROM download mode. A full readback matched the artifact hash. The included bootloader and partition-table artifacts were not written. Blankie and unrelated COM ports were not part of this install.

## Provenance

- Source revision: `0c6543373789f7bc2f6f23069c380c3689a85d4a`
- Source tree SHA-256: `216e4b280b582999d713f4a41e824c6f592d46d080c1ea488a28d1f838103d41`
- Source file count: 2,217
- Target receipt: [`target-playback-queue-diag-receipt.json`](target-playback-queue-diag-receipt.json)
- Source manifest: [`source-manifest.json`](source-manifest.json)
- Compiled descriptor audit: [`compiled-descriptors.json`](compiled-descriptors.json)
- Resolved component lock: [`dependencies.lock`](dependencies.lock)
- Generated target configuration: [`sdkconfig`](sdkconfig)

The build used ESP-IDF revision `880a203ae603d08a94d06aa01e0d6761958e5e9e` (v5.5.6), `usb_device_uac` 1.3.2 and TinyUSB 0.19.0~3. The receipt records hashes and versions for GCC/G++, CMake, Ninja and Python. The application configuration selects UAC 2.0, 48 kHz, stereo PCM16, an 11-slot bounded queue and 196-byte queue packets.

## Rebuild and qualification

From `firmware/`, export the pinned ESP-IDF environment and run:

```powershell
. 'C:\Espressif\frameworks\esp-idf-v5.5.6\export.ps1'
.\build-speaker-playback-queue-diag.ps1
```

The build script verifies the ESP-IDF Git revision, builds in an isolated temporary directory, audits compiled descriptors, and emits the target receipt and source manifest. The current build passed those gates. Offline verification also passed: 95 specimen Python tests, 22 overlay/tool tests, and 19 native WASAPI playback wrapper tests. These software checks do not establish physical HID report support.

The first target compile failed at the fixed-size HID serializer call. That failure and its correction are retained in [`../target-build-failures/queue-diag-first-compile-failure-20261205.json`](../target-build-failures/queue-diag-first-compile-failure-20261205.json). The successful build is the app image above.

Physical app installation and full readback PASS. Windows restored UAC playback/capture endpoints and the on-demand ID 3 Feature GET_REPORT is AVAILABLE. Three baseline and two extended-tail trials pass their declared prefixes but FAIL strict full-stream acceptance; see the [campaign summary](../physical/queue-diag-id3-guard-20261205/campaign-summary.json) and [extended-tail results](../physical/queue-diag-id3-tail-extension-20261205/README.md). The callback-only evidence supports a stop-boundary-dependent suffix loss but does not prove USB wire delivery or identify the precise cause.
