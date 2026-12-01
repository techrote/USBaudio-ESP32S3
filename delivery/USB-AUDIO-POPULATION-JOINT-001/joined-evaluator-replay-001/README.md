# Joined evaluator replay extension — Draft/HOLD

Population #38 evidence-only sibling to the immutable joined package at 14fefd6ddd1480ae2fc80e8e158d47ce35b5b5b7. Speech handoff ffb4b8400d7a4036397e6fb92b6b067605ff41fc (PR #38 comment 7318321356); do not repin firmware. No changes to the original package or Speech files.

## Executed 2026-12-01

Linux Python 3.13.5. GitHub DNS resolution failed and no dotnet was available. Four production Python files from the exact package population/ subtree were reconstructed from connector UTF-8 content in a fresh temporary directory; local Git blob IDs and SHA-256s matched the original package manifest 4/4 (25,490 bytes). This is exact-source subset replay, NOT complete git-archive extraction or Windows execution.

    cd population
    python -B -m unittest -v test_normalize_trace test_recorder_consistency

9/9 methods PASS (3.314 s); actual CLI acceptance and refusal covered. Output in population-replay.txt. New seeded differential: from any stable private extraction of those four exact files run:

    python -B /path/to/packet_counter_oracle.py /path/to/population

The script authenticates all four blobs before and after; reference counters reduce adjacent non-TIMESTAMP_ERROR intervals rather than duplicate the donor scan. 96/96 matched synthetic traces (5,121 packet rows, 496,079 sample frames); 12 all-timestamp-error cases; 96 independently mutated historical counters, 96 forged strict PASS verdicts and 32 independently rehashed nonzero SILENT payloads refused. Relative clock arithmetic checked at four frequencies, acquisition ticks near INT64_MAX and positions near JS safe-integer ceiling. These are deliberately synthetic adverse recorder receipts, not real USB evidence or continuity. Original strict FAIL remains FAIL. See actual receipt. Script blob 1cbe9631badc2f168f96b4db0dc73d57641198d4; receipt blob 705433cdff4db8ad2439c30af43b411f892eb304. Independent review required.

## Speech extension staging (not executed here)

The speech-extension/ directory reuses three immutable Speech blobs verbatim from ffb4b8400d7a4036397e6fb92b6b067605ff41fc. Its seven dependency pins match the base joined manifest 7/7. Speech's 32-control receipt is donor evidence, not a new Population run. Verify the base package's external trust anchors and execute its package verifier before copying to a disposable working tree. Verify the overlay files by Git blob hash before copying full-paired-custody.py into the working copy's TTS-STATUS-SEMANTICS-001/ directory. Do not copy into or re-label the authenticated original package. Then from that directory run:

    python -B full-paired-custody.py ../population/normalize_trace.py

Capture stdout outside the working tree; compare to the donor receipt with environment differences explicit. Allow at least 120 seconds for the outer invocation. The fixture self-checks all seven dependency blobs. Overlay identities: full-paired-custody.py 3e57b6cbe00b2f2ffdc0166951faf8bfa17f1f88; full-paired-custody-receipt.json dafc8afe1ecd57c15651e4e12a24c43e0fa2db05; FULL-PAIRED-CUSTODY.md 35eca7c777174cfa12566b0d5c8b24a2c4fe52e2.

Important scope separation: the Speech fixture explicitly uses recordingDisposition SYNTHETIC and nonzero PCM in a SILENT-flagged row. It tests the narrower normalization/binding/semantic/custody contract and does not run Population's consistency witness; it is NOT a valid strict-recorder PASS fixture. Do not loosen the consistency witness to admit it or treat all stages as a single full physical recorder acceptance. A future joined fixture needs internally consistent synthetic recorder counters and silent bytes; coordinate with Speech rather than modifying its pinned source.

Full joined production extraction and replay, Speech overlay rerun, Windows locked compile, native offline recorder self-check and actual NAudio output remain NOT-RUN. Physical USB and release HOLD; no hardware access, flashing, automatic merge, or CI rerun.
