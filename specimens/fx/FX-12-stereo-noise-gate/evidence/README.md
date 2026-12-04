# FX-12 evidence

Evidence for FX-12 must keep numerical host execution, target compilation,
compiled descriptor admission, and physical USB execution as separate states.
The specimen's GitHub Actions workflow uploads native run logs and receipts,
target application/ELF/bootloader/partition images, descriptor receipts,
linkage receipts, and SHA-256 manifests for 90 days.

The host native suite was executed locally on Windows with Clang 23.1.4 at both
`-O2` and `-O3`, using `-std=c++17 -Wall -Wextra -Wpedantic -Werror
-ffp-contract=off`:

- 25 numerical checks and 15 actual firmware-callback/HAL-double checks passed; 0 failed.
- The tests use deterministic PCM16 inputs and an independent state/time oracle
  for gate timing properties. The callback harness also exercises bypass,
  underflow-zeroing, mute, preset command admission, stream reset, suspend,
  resume and stale-generation rejection. These are host evidence, not S3 timing
  evidence.
- The numerical oracle includes equality at the 0 dBFS and 0.5-amplitude
  opening thresholds, guarding the finite-precision one-pole asymptote.
- The measured stereo linked-gain difference on the constant test vector was
  0 PCM codes at printed precision.
- The runner generates a four-second deterministic source WAV and one output
  per preset, with opening noise RMS reported separately from full-file RMS.
  These are host renders, not USB captures.

The local ESP-IDF 5.5.6 source checkout is pinned to
`880a203ae603d08a94d06aa01e0d6761958e5e9e`, but the matching Xtensa compiler and
other IDF tools are not installed in this Windows environment. Local target
build: **NOT-RUN**.

Hosted workflow run [47434144781](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47434144781)
at source commit `2df7199acb08117fd77defabc1613146fcb18c23` passed all three
native jobs (GCC 14 `-O2`, Clang 18 `-O3`, and Clang ASan/UBSan) and the pinned
ESP32-S3 target job. The linked descriptor audit and all six lifecycle hook
linkage checks passed. The application image in that artifact is 236,608 bytes with
SHA-256
`b6ac8f1bba7059e9a6b3eb609f5482fee6ec544c4f42a921ae572ea04937ffc9`.
The build reports 236,495 bytes total image size and 16,384 / 16,384 bytes of
IRAM used; this leaves flash-partition room but no reported IRAM headroom for
additional code placement. The `fx12-esp32s3-target` workflow artifact contains
the ELF, binary, bootloader, partition table, SDK config, descriptor/linkage
receipts, and hashes. Its ZIP SHA-256 is
`e125196f658d489fb858ecba64fd9f2cb7da12b33a3349d320720f4f2cc68ef4`; GitHub
retains it until 2027-03-04. Build and linked-ELF checks are not physical USB
evidence. Physical USB enumeration and streaming remain **NOT-RUN**.

A local Windows attempt to run Clang's ASan/UBSan binary could not start: the
process exited with Windows status `0xC0000135` (`STATUS_DLL_NOT_FOUND`) and no
test output, so sanitizer coverage on this host is **NOT-RUN**, not a DSP test
failure. The dedicated Ubuntu CI Clang ASan/UBSan job **PASS** on the source
commit above.
