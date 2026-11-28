# PR #28 consumption of TRN-01

PR #23 is the authoritative implementation of the reusable TRN-01 USB transport. PR #28 keeps its standalone DSP research and musical instrument specimens independent while carrying a pinned submodule at [`integrations/trn01-transport`](trn01-transport). This is an optional reproducible dependency and reference build, not a repository-wide runtime requirement.

The current reviewed transport pin is `5046658cf3d3b2f9a48370bbd60978a2b0b38530`, recorded in `trn01-transport.commit` and in the submodule gitlink. It includes the R1, R2 and R3 renderer profiles, host/native tests, compiled descriptor validation, ESP-IDF reproducible-build mode, the dual-run hosted artifact receipt, and corrected bootloader byte lengths. The firmware source lives under `integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/firmware`; `trn01_instrument.h` defines the renderer interface and its implementations are independently selected at build time.

## Reproduce the integrated profiles

Clone this PR with submodules, use the pinned ESP-IDF v5.5.6 environment (commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`), then run:

```bash
git submodule update --init --depth 1
bash tools/integration/build-trn01-profiles.sh
```

The script verifies both repository pins and the IDF commit, builds `syn-r1`, `syn-r2` and `syn-r3` from the pinned TRN-01 tree, applies the version-checked component patches, validates each ELF's descriptors, and compares application, bootloader and partition-table SHA-256 values and byte lengths against the PR #23 hosted receipt. It writes image hashes and a consumer receipt under `integration-evidence/trn01-consumer/`. Hosted CI runs the same script and retains the output as an artifact. Native instrument rendering and USB physical behavior remain separate gates.

## Hosted consumer build and reproducibility

The first hosted consumer run passed on PR #28 source `d9abe1feaa1a9100e0ff2b0c3e53daa0f70383be`, transport `e68b6fa9e4cd813b5c7cc487f309d6dfd98275db`, and ESP-IDF v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`. [Run 46156380542](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46156380542) passed embedded builds, all three TRN-01 consumer profiles, descriptor validation, native renderer/audio tests, the Windows utility, archive recovery and computational checks. The retained consumer bundle is [artifact 15268155572](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46156380542/artifacts/15268155572). Exact image and descriptor hashes are recorded in [the initial consumer receipt](trn01-consumer-build-20261128.json). The 18-byte device descriptor hash is `156c40c92eecc71039dc09509bc09fcc613087eec5031735f98226d12bce669f`; the common 261-byte configuration descriptor hash is `a9a6ac11b754f84551d1c365d21ad635d52bac771580c327dc59cb5a579b788a`. Evidence is from compiled ELF symbols, not a USB bus capture. The three profiles have not been physically installed or qualified.

The first consumer build differed from a separate PR #23 hosted build in app and bootloader bytes despite matching firmware source, R1 sdkconfig, compiled descriptors and partition image. A detailed R1 comparison found embedded ELF/build identity bytes and a bootloader timestamp. PR #23 enabled `CONFIG_APP_REPRODUCIBLE_BUILD=y`; two independent hosted builds at `fd96a02` then produced byte-identical R1/R2/R3 app, bootloader and partition images. PR #28 consumer run [46158159605](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46158159605), built from PR #28 source `857ebafe997acc022c94d28ce49f0559488ca196` with transport pin `fd96a02313cadba6991a31aa4a82c80654575693`, independently matched all nine app/bootloader/partition files by SHA-256 and byte length against PR #23 run [46157323047](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46157323047). That comparison exposed the old PR #23 manifest's 48-byte bootloader length error; PR #23 corrected the metadata at `5046658cf3d3b2f9a48370bbd60978a2b0b38530`. PR #28 consumer CI then passed the automated source/hash/length checks on final PR #28 source `22fad8ef8c1d5cf996f421dffb1b18e56ddecb6c` with transport pin `5046658cf3d3b2f9a48370bbd60978a2b0b38530` in [run 46161285152](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46161285152); all nine image pairs matched. Its artifact is [15269384957](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46161285152/artifacts/15269384957), summarized in [the automated consumer receipt](trn01-consumer-build-automated-20261128.json). No integrated R1/R2/R3 image has been physically installed or qualified.

## Updating the transport dependency

Update the submodule only to a reviewed PR #23 commit whose hosted firmware, descriptor, native and Windows utility checks pass. Then update `trn01-transport.commit` to the submodule HEAD, run the consumer build script, inspect descriptor and artifact diffs, and record the source/CI result here before changing the pointer again. Keep PR #23 and PR #28 as separate Draft/HOLD candidates; do not rebase either lineage just to move this pin.
