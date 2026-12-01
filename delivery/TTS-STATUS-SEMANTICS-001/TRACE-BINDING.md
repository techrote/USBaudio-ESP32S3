# Strict trace binding and interval coverage — Draft/HOLD

Additive offline tool for the frozen #39 corrected identities. No firmware, recorder, device or deployment changes. The prior semantics.cjs and validate.py are unchanged. This does not replace intake or prove that a submitted trace is physically genuine.

Run from this directory with Python 3 and Node.js 18+:

    python bind_receipt.py selftest
    node semantics.cjs selftest
    python bind_receipt.py /path/to/receipt.json /path/to/normalized.json
    node semantics.cjs /path/to/normalized.json

The binding tool checks the exact original intake implementation SHA-256, executes its five-file receipt validation, checks exact specimen identity and trace hashes, and compares every selected STATUS row and every packet row to the original submitted exports. The semantic tool separately checks the actual STATUS field contract and flags. Run both on the same unchanged normalized file; preserve its SHA-256 and outputs.

**Narrow supported export profile only:** UTF-8 JSON Lines, one complete object per line, no blanks. The receipt cdc-transcript file must contain actual timestamped records of the form {"t_us":1,"line":"..."}, including non-STATUS records; STATUS rows must start exactly with OK id=... STATUS. The host-capture-log must contain actual host observations of the form {"t_us":1,"segment":0,"position":0,"frames":48,"flags":[]}. Values are integer microseconds and host-reported frame positions, not inferred from WAV or nominal cadence. New segments require an actual epoch/position-domain restart; preserve all flags and original capture files. Normalized status and packets must match these exports exactly, in their observed order. Other existing recorder formats are unsupported here; keep their original bytes and use prior intake/manual review instead. Do not manufacture missing rows or overwrite original logs. Inputs are local, immutable during examination, bounded to 32 MiB per trace or normalized JSON; receipt 64 KiB.

The earlier high-water gap and overlap counters are arrival-order diagnostics, not final unique coverage. A late row can fill a previously observed hole. The new interval-union calculation reports delivered frame sum, unique positions, repeated positions (including multiplicity), final internal uncovered positions, forward gaps and below-high-water rows separately per segment. It does not infer coverage before the first or after the last observed position. Packet-frame sum versus WAV-frame count is reported, not declared loss (capture API, silence and trimming policy require independent examination). No latency, physical continuity, acoustic intelligibility or provenance claim; physical/release HOLD.

## Executed author evidence

Linux Python 3.13.5: 272/272 synthetic controls (four corrected identities, eight normalized mutations, one altered raw export, three malformed JSON controls, 256 seeded independent frame-set comparisons). Binding fixtures use placeholder STATUS fields intentionally; full semantic validation is separate. Node.js 22.16.0: existing exact semantics.cjs blob 4ccfd427cb895c15389fce5ceed55d803fc52d3e CLI selftest 31/31 PASS. Exact intake blob 504aec4ce95e0042c8ac395eb108415a75f984c9 used in binding execution. No new hosted jobs. Windows, real recorder export, actual physical capture NOT RUN. No change to #39 artifacts or qualification.
