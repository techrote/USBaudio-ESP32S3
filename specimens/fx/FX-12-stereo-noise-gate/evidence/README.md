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
build: **NOT-RUN**. The hosted pinned target build is the authoritative build
gate. Physical USB enumeration and streaming: **NOT-RUN**.

A local Windows attempt to run Clang's ASan/UBSan binary could not start: the
process exited with Windows status `0xC0000135` (`STATUS_DLL_NOT_FOUND`) and no
test output, so sanitizer coverage on this host is **NOT-RUN**, not a DSP test
failure. The dedicated Ubuntu CI matrix runs the same sanitizer configuration
with its Linux runtime and remains the sanitizer acceptance gate.
