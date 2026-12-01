# Native paired and recorder interoperability witness — Draft/HOLD

Executed 2026-12-01, Linux Python 3.13.5 / Node v22.16.0. Exact source files recovered through the repository connector and verified by Git blob SHA-1 (not a full local checkout; direct Git DNS unavailable). No device access.

From this directory: run `node paired-fixture.cjs` (16 cases); run `python3 recorder-interop-fixture.py /path/to/normalize_trace.py` (20 cases). Obtain the adapter read-only from Population commit 759e8ce0204342494f00178772d65e3ea818c8a3 at delivery/USB-AUDIO-POPULATION-JOINT-001/recorder-trace-overlay/normalize_trace.py, blob c1cfe9e16560753de7a64ff8bdbff3d34d50cb48. The new runner verifies all six input blobs before invoking real CLIs. The four synthetic identities are the frozen #39 allocation, not a new build.

For every identity: 48 delivered frames; whole-segment position union 43 unique / 5 repeated; arrival gap 19 vs final internal gap 9. 34 frames position-eligible, 14 excluded by timestamp error/unknown mask; original recorder FAIL retained. Near-Int64 clock origin, tied quantized timestamps, SILENT flag and unknown mask preservation checked. Rehashed negative and unsafe positions and incomplete traces refused without output. These quantities do not establish physical continuity, actual loss, clock alignment, or firmware custody.

**Known cross-evidence limitation:** replacing WAV audio with different equal-length PCM and correctly rehashing its independent evidence is admitted as TRACE-BINDING-ONLY, physical HOLD. The raw PCM hash and separately authenticated WAV do not yet prove payload equality. Preserve this negative witness, and add a separately scoped optional payload-equality check with Population coordination before asserting recorder-to-WAV custody. Also account for combined normalized JSON envelope and STATUS size overhead, not just JSONL size. No recorder edits, no firmware changes, no target rebuild, no Windows compile, no physical test, no promotion.

The two JSON receipts reproduce the native CLI outputs; source pins are embedded in the fixture. Prior synthetic evidence remains immutable.
