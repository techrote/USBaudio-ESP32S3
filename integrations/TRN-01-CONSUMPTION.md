# PR #28 consumption of TRN-01

PR #23 is the authoritative implementation of the reusable TRN-01 USB transport. PR #28 keeps its standalone DSP research and musical instrument specimens independent while carrying a pinned submodule at [`integrations/trn01-transport`](trn01-transport). This is an optional reproducible dependency and reference build, not a repository-wide runtime requirement.

The current reviewed transport pin is `e68b6fa9e4cd813b5c7cc487f309d6dfd98275db`, recorded in `trn01-transport.commit` and in the submodule gitlink. It includes the R1, R2 and R3 renderer profiles, host/native tests, compiled descriptor validation, and their exact hosted app hashes. The firmware source lives under `integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/firmware`; `trn01_instrument.h` defines the renderer interface and its implementations are independently selected at build time.

## Reproduce the integrated profiles

Clone this PR with submodules, use the pinned ESP-IDF v5.5.6 environment (commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`), then run:

```bash
git submodule update --init --depth 1
bash tools/integration/build-trn01-profiles.sh
```

The script verifies both repository pins and the IDF commit, builds `syn-r1`, `syn-r2` and `syn-r3` from the pinned TRN-01 tree, applies the version-checked component patches, validates each ELF's descriptors, and writes exact image hashes under `integration-evidence/trn01-consumer/`. Hosted CI runs the same script and retains the output as an artifact. Native instrument rendering and USB physical behavior remain separate gates.

## Updating the transport dependency

Update the submodule only to a reviewed PR #23 commit whose hosted firmware, descriptor, native and Windows utility checks pass. Then update `trn01-transport.commit` to the submodule HEAD, run the consumer build script, inspect descriptor and artifact diffs, and record the source/CI result here before changing the pointer again. Keep PR #23 and PR #28 as separate Draft/HOLD candidates; do not rebase either lineage just to move this pin.
