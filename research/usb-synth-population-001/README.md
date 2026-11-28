# USB-SYNTH-POPULATION-001 evidence

This campaign supplies six independent synthesis implementations and separately
buildable capture-only USB firmware profiles for
[issue #25](https://github.com/techrote/USBaudio-ESP32S3/issues/25), in
[Draft/HOLD PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26).
All physical USB, target timing and subjective listening results are NOT-RUN.

The [qualification report](../../docs/synth/QUALIFICATION.md) explains algorithms,
oracles, numerical findings, memory/workload boundaries, negative results and
remaining gates. The [collection guide](../../docs/synth/README.md) is the owner
entry point. Large WAVs and compiled images belong in checked CI artifacts,
not the retrieval corpus or source tree.

## Reproduce native evidence

From the repository root, with a C11 compiler and Python 3:

```sh
python3 -m pip install -r tools/synth/requirements.txt
python3 tools/synth/run_native.py --compiler gcc --flags=-O2 --out out/native --audio --benchmark
python3 tools/synth/audio_analysis.py --input out/native
python3 tools/synth/make_audition.py --input out/native --out out/audition --zip out/USB-SYNTH-POPULATION-001-audition.zip
python3 specimens/synth/SYN-02A-phase-garden/tests/compare.py --output out/comparative/phase-garden.json
python3 specimens/synth/SYN-03A-modal-glass/tests/compare.py --output out/comparative/modal-glass.json
```

Extract the audition ZIP before opening `index.html`; WAVs also work directly in
an ordinary player. Presets and MIDI controls are documented separately by each
instrument. Native test outputs, raw timing CSVs, source hashes, clock observer
distributions and original float statistics are in `out/native`. The independent
PCM audit has its own decoder and spectral method. Run timing comparisons
sequentially on an otherwise quiet machine; record ambient load, not an invented
target-cycle estimate. Repeated host times remain noisy observations.

To reproduce hosted numerical configurations without rendering another copy of
the WAV collection:

```sh
python3 tools/synth/run_native.py --compiler gcc --flags=-O3 --out out/gcc-O3
python3 tools/synth/run_native.py --compiler clang --flags=-O3 --out out/clang-O3
python3 tools/synth/run_native.py --compiler gcc --flags='-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer' --out out/sanitizers
```

LeakSanitizer is unavailable in the local ptrace-based executor; that failure is
retained in specialist receipts. Hosted sanitizer jobs use the normal leak
checker. Do not silently turn a failing sanitizer gate into an unqualified PASS.

## Reproduce firmware evidence

Use the pinned SDK described in the collection guide. Each specimen's
`firmware/build.sh uac` or `firmware/build.sh midi` builds only that specimen;
Windows `build.ps1` equivalents are supplied. No build script flashes hardware.
After an actual target build, from repository root:

```sh
python3 tools/synth/target_receipt.py --specimen SYN-01A-subtractive --profile uac --out out/firmware
```

This command requires the exported ESP-IDF/Xtensa tools and checks the actual
linked ELF, sdkconfig and dependency lock. Its artifact contains descriptors,
negative mutations, images, maps, sizes, source/SDK/compiler identities and
SHA256SUMS. The other five directories and MIDI profile use the same packaging
procedure without sharing synthesis code. Descriptor-only validation can also
run on a downloaded target ELF without an installed SDK:

```sh
python3 tools/synth/descriptor_check.py --elf path/to/syn_01a.elf --profile uac --source EXPECTED_SOURCE_COMMIT --out descriptor.json
python3 tests/synth/test_descriptors.py --uac-elf path/to/syn_01a.elf --out negative-descriptors.json
```

For a MIDI ELF, supply `--profile midi` to the descriptor checker and `--midi-elf` to the
negative suite. Native descriptor objects require the checker's explicit `--host`
flag and are never target build evidence.

## Evidence lineage

Final application source **`7da4c083b1c7027466520576e4293f1cbc12585b`** passed
[17/17 synthesis jobs](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46107857630)
and [2/2 corpus jobs](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46107857534).
[closure.json](closure.json) records job/artifact identities, exact source/tree,
pins, twelve image hashes, target memory symbols, and all remaining NOT-RUN gates.
All twenty downloaded CI archives matched their GitHub digests. The target
payload and actual ELF audit is [target-review.json](target-review.json), the
canonical audio/asset audit is [audition-review.json](audition-review.json), and
raw-native workload interpretation is [native-summary.json](native-summary.json).
Native per-voice/object allocation observations are in [voice-memory.json](voice-memory.json).

The final archival commit changes only reports/catalogue/receipts and uses
`[skip ci]`; application, test, tool and workflow bytes remain at the qualified
source above. This preserves exact build identity without a self-referential
claim that a commit contains receipts for its own future CI execution.

Initial source `5b8b597a80c16201a75323435fab31574140ca9d` built successfully in all
12 target configurations in
[run 46105796823](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46105796823).
Independent review then repaired concrete engine/adapter defects. The final
closure receipt identifies the later application source and successful hosted
jobs; the initial run is retained as historical evidence only.

The specialist reviews in this directory document failed controls and repaired
regressions. Each local test receipt includes content hashes because local work
preceded the final application commit. The final hosted source commit and target
ELF hashes establish immutable build identity. The final archival receipt
preserves GitHub artifact IDs, digests and expiration separately from internal
file SHA-256 lists. An uploaded artifact is not proof that every included gate
passed: read the conclusion and per-file receipts.
