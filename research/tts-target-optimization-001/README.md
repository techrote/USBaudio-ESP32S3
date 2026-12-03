# TTS target optimization 001 — portable kernel comparison

**Status:** research candidate / HOST-ONLY / Draft-HOLD. Target firmware execution, USB streaming, physical audio, and board resource measurements are **NOT-RUN**.

This issue-scoped harness answers one narrow optimization question before any firmware change: can replacing the per-sample `tanhf` calls in MICROVOX and LPC-SPEAK with a small, linearly interpolated Q1.15 table reduce render time while keeping the generated audio close to the exact PR #30 float implementation?

## Exact reference and corpus

The production sources are checked out by commit, not copied into this research directory:

| Reference | Identity |
| --- | --- |
| Repository / PR | `techrote/USBaudio-ESP32S3`, PR #30 |
| Exact commit | `beb2ec2848fc8a38d6114e6a23272c74b08365f1` |
| Source manifest | [`source_manifest.json`](source_manifest.json) |
| Input vectors | `tools/tts/corpus.txt` and `tools/tts/comparative_corpus.json` from that same commit |

The runner rejects a different commit or changed pinned source blobs, hashes the two corpus files, and records both per-file hashes and a combined corpus identity. The float build compiles those reference translation units unchanged. The candidate build uses the same files and redirects unresolved `tanhf` calls at link time with GNU ld `--wrap=tanhf` to the research-only `__wrap_tanhf` function; no preprocessor substitution changes system or production declarations.

## Candidate

`tanh_q15.c` contains a 513-entry signed Q1.15 table spanning `[-8, 8]` at `1/32` spacing, with linear interpolation and explicit saturation outside the table. The table is generated deterministically with Python's standard-library `Decimal` implementation. Its storage is 1,026 bytes, excluding code and alignment.

This is a research substitution for the nonlinear saturation primitive. It does not change or copy either engine, alter the transport, or claim that a desktop speedup predicts S3 performance. No result from this harness is sufficient to promote the candidate into target firmware.

## Method and evidence

- Each render call processes exactly 48 mono frames at 48 kHz, the 1 ms engine packet quantum.
- Each measured pass runs as a one-round block. The runner alternates reference/candidate order AB/BA within each case and engine, and alternates which variant starts across case/engine pairs. Each block performs the configured warmup passes before its measured pass. Seven measured blocks per variant are the default; raw per-packet host timings retain the block index and execution order.
- The report contains p50, p95, p99, and maximum render-call time in nanoseconds for each engine/variant and each input case. Percentiles use nearest-rank (`ceil(p*n)-1`).
- Float PCM is compared sample by sample. The report includes maximum absolute error, RMS error, SNR relative to the reference, reference/candidate RMS and peak, and the count of changed PCM16 output samples after the PR #30 clamp/rounding rule.
- The output artifact includes rendered WAV pairs, compressed per-packet timing records, a JSON report, and a Markdown summary. The order schedule reduces systematic first-versus-second run bias; packet timings within one block remain temporally correlated. Timing is **host-only** and includes the call boundary and host monotonic-clock reads; it excludes USB and target scheduling.
- The candidate test covers a deterministic dense input sweep, monotonicity, odd symmetry, finite range, infinities, NaN, and saturation. The runner also verifies malformed-input rejection by the pinned reference frontend.

## Reproduce

From the repository root, check out the harness branch and create a separate, clean PR #30 reference checkout:

```sh
git clone https://github.com/techrote/USBaudio-ESP32S3.git pr30-reference
git -C pr30-reference checkout --detach beb2ec2848fc8a38d6114e6a23272c74b08365f1
python3 research/tts-target-optimization-001/generate_tanh_q15_table.py --check
python3 -m unittest discover -s research/tts-target-optimization-001/tests -v
CC=gcc python3 research/tts-target-optimization-001/run.py \
  --reference pr30-reference --out build/tts-target-optimization-001 --rounds 7
```

The hosted workflow repeats the deterministic tests and comparison with GCC and Clang. Inspect the report's scope labels before interpreting timings: embedded render time, first-audio latency, USB continuity, heap, stack, and flash execution all remain **NOT-RUN** until separately authorized physical evaluation.
