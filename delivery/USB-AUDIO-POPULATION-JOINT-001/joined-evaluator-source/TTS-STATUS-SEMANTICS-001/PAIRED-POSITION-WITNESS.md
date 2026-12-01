# Paired synthetic fixtures and position-confidence witness — Draft/HOLD

Additive to TRACE-BINDING.md. The prior intake, normalized semantics, binder, receipts, and frozen #39 firmware artifacts are unchanged. All tests here are synthetic and cannot be submitted as owner observations.

## Reproduce

From this directory with Node.js 18+ and Python 3 (set PYTHON if python3/python is not the desired executable):

    node position-trust-test.cjs
    node paired-fixture.cjs

The first exercises the exact semantic core and supplemental position-confidence core using deliberately synthetic hash placeholders; 32 cases across four identities. The second creates disposable full-schema receipt fixtures, real SHA-256s and silent 48 kHz stereo PCM16 WAVs; it invokes the pinned intake template, binder and semantic CLI, testing 16 cases across four identities. It verifies exact Git blob pins and deletes its temporary inputs. Use byte-identical checkout files (no CRLF rewriting of pinned inputs). The paired native CLI is **NOT RUN for this new script**; the earlier paired campaign is historical evidence, not a substitute. Windows is NOT RUN. The JSON receipt records the executed JavaScript core tests in V8 only.

For an actual submitted normalized export, run both original validators on the same unchanged file first, then:

    node position-trust.cjs normalized.json

This third view neither verifies evidence bytes on its own nor admits physical continuity. It retains the raw arrival-order summary, excludes position intervals for TIMESTAMP_ERROR or unclassified flags, and partitions at such rows and declared segment changes. It retains the excluded frame count, reported position, original flags and boundaries. It does not join runs or sum their unique counts into a global coverage claim. DATA_DISCONTINUITY remains an adverse flag; SILENT does not invalidate the position by itself. No inference of missing frames across a confidence boundary.

## Why

Pinned #28 recorder source 12741dfa614b7adc75fc99dfcdf9fa002698ad8e, tools/usb_audio_capture/DirectWasapiCapture.cs lines 194–217, explicitly excludes TimestampError packets from its existing device-position discontinuity accounting. The earlier offline binder instead computes union across all reported positions, even when flags say the observation may be unreliable. Preserve that raw view as a descriptive witness; do not treat it as valid continuity evidence.

The new full-schema fixture includes same acquisition timestamps, a session change, generation advance, negative pitch, inconsistent resource/histogram snapshots, an underflow delta, late fill, overlap, DATA_DISCONTINUITY and TIMESTAMP_ERROR. Its 48 delivered frames include 4 position-untrusted frames; the remaining 44 delivered frames belong to two separately reported runs. No claim of four lost frames follows from the raw union. An independently valid gap control replaces TIMESTAMP_ERROR with SILENT. Unknown flags conservatively break runs; all-invalid captures produce no trusted runs. A bound but semantically malformed STATUS line is intentionally refused by the semantic stage, and a 47-frame WAV with 48 packet frames is preserved as a discrepancy.

## Recorder handoff boundary

Population Convergence owns the optional recorder export. Retain full acquisition order, original device and QPC positions (including invalid values), raw bitmask/flag names, frame count, actual packet sequence, trace capacity and overflow/truncation indicators. Do not derive missing rows from aggregates or silently discard TimestampError observations. Use a separately observed monotonic acquisition timestamp for strict t_us if the packet QPC value is invalid; never relabel a substituted timestamp as the original QPC. Segment identifiers must reflect actual position-domain/session restarts, not a guessed gap. Unknown flags and out-of-range or unrepresentable integer values require explicit review, not coercion. A normalized strict JSONL export is a derived witness; retain the richer original export and conversion provenance separately. Overflow, partial exports, unavailable positions, and timestamp invalidity preclude complete-trace qualification. The historical recorder cannot supply all rows retroactively.

#34 remains the only physical ledger. No firmware, hardware, recorder source, deployment or release changes.
