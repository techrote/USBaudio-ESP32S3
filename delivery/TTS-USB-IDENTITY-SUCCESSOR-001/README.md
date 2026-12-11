# TTS-USB-IDENTITY-SUCCESSOR-001 — Draft/HOLD

Refs #29 #30 #31 #32 #35 #36 #37 #38. Owner authorization 2026-11-30; [collision witness](https://github.com/techrote/USBaudio-ESP32S3/issues/29#issuecomment-7273346133) and [allocation checkpoint](https://github.com/techrote/USBaudio-ESP32S3/issues/29#issuecomment-7277360538).

This is a staged historical source successor, not a universal firmware graph or mainline integration. Each build starts from its own immutable qualified source, materializes a two-file exact-preimage overlay into a deterministic local Git commit, and builds the original independently buildable specimen. The original four firmware artifacts and all original negative evidence remain unchanged. The corrected PR #30 candidate now assigns provisional `80C1`/`80C2` identities in its source defaults and makes a missing PID a compile-time error; this archived overlay and its old pinned artifacts remain reproducibility evidence for the earlier source revisions and are not a substitute for exact-head builds and receipts.

| Specimen | Original PID | New provisional PID | Original artifact |
|---|---|---|---|
| MICROVOX | 80B1 | 80C1 | 15310607513 |
| LPC-SPEAK | 80B2 | 80C2 | 15310722092 |
| NEUROVOX | 80B3 | 80C3 | 15316805976 |
| POLYGLOT | 80B4 | 80C4 | 15316641474 |

VID 303A retained from the existing development firmware. These are repository-local provisional lab reservations only, NOT an external vendor allocation or permission to ship. Known other source allocations: TRN-01 8001, SYN-PHY 8051; retained compiled synth 80A1–A6 and 80B1–B6, FX 80F5–FA. #38 handoff posted. Broader USB ecosystem identity rights and on-wire enumeration remain unqualified.

The current POLYGLOT source in PR #36 defaults to `303A:80C4`; this is also a repository-local provisional identity. Its physical qualification is **NOT-RUN**. The exact-head compiled application receipt, rather than this historical overlay's pinned artifact, is required for any later device selection.

## Reproduction

Use a separate clean checkout at the exact source pin listed in identity.py; never run prepare in a working author branch. Python 3.10+, Git, original pinned ESP-IDF 5.5.6 at 880a203ae603d08a94d06aa01e0d6761958e5e9e. Original dependency locks and build scripts retained. Run identity.py selftest, then identity.py prepare --specimen NAME --root SOURCE --out OUT; execute SOURCE/specimens/tts/NAME/firmware/build.sh in the original pinned IDF environment. Run the original target_receipt.py with --source set to the resulting local overlay commit, then identity.py audit --specimen NAME --out OUT. The workflow provides exact commands and uploads all receipts even on failure. Candidate commit, donor pin, overlay tree and deterministic local commit are distinct identities.

Four targeted builds only; no rerun of accepted native campaigns. Audit requires original 211-byte configuration SHA-256 unchanged, unique corrected device descriptor, original PID absent within the descriptor family, all three authenticated flash members, exact overlay provenance, ESP32-S3 and no-PSRAM receipt. Synthetic controls do not establish compiled or physical behavior. No target PASS until actual jobs and artifacts adjudicated. Current PR #30 defaults were corrected directly in source; its current compiled target receipt, rather than this older overlay artifact set, is the identity evidence needed for a new physical qualification.

Physical owner test (separate permission): on identified board, compare Windows hardware IDs and interface enumeration before/after owner-managed firmware changes, verify Audio capture and CDC independently, disconnect/reconnect and test board reuse without driver alteration; log exact artifact, board and host identities, observed device/instance paths and failures. Do not infer streaming or timing from enumeration. No automatic flashing, driver installation, device mutation, release or promotion. Offline four-engine audition remains valid at its original artifact identities. Independent review required before software disposition; external allocation, physical streaming, custom live profile upload and deployment remain HOLD.
