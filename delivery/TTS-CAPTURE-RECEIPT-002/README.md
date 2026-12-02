# TTS-CAPTURE-RECEIPT-002 — Draft/HOLD

Optional offline intake for the exact conditioned Speech donor (SHA256 83ba31a110740296c90d54cf88a43cb3ef76398afaf88a2ce45d0ed27558d795) used by joint evaluator 003 (#42, 09cd5084288240b6d7f3a1cf3109ccc4c14dec3c). Supersedes 001 only for this population; retain historical 001 unchanged. Schema 2 requires exact per-profile candidate, source, overlay commit, artifact and image hashes. The overlay commit is a build receipt identity, not necessarily a remotely fetchable Git ref. The conditioned 80C3 image replaces the old 80C3, not its PID. POLYGLOT remains the qualified older baseline; no custom profile commands claimed.

After separate owner authorization and actual tests only, generate the template using Python 3 (Windows PowerShell 5.1: use Out-File -Encoding utf8 and remove BOM, or use cmd/PowerShell 7 UTF-8 output):

    py -3 validate.py template TTS-03-neurovox
    py -3 validate.py validate receipt.json
    py -3 -m unittest -v

Save template stdout as UTF-8 without BOM, fill measured board alias, OS, API, endpoint alias, observation and five distinct evidence filenames/hashes. Retain enumeration, actual firmware custody, timestamped CDC transcript, host capture log and unprocessed stereo PCM16 48 kHz WAV. Other profile names: TTS-01-microvox, TTS-02-lpc-speak, TTS-04-polyglot. Do not guess identities or relabel old receipts. Partial/failed physical evidence lacking required files belongs separately at #34. No USB access, flash or deployment from this tool. INTAKE-VALID only checks submitted identity/structure/hashes and WAV format/content metrics, not custody, timing, continuity, intelligibility or physical success. Independent review remains mandatory.

Executed author tests on Linux: five methods PASS (12 profile/observation combinations, five stale same-PID controls, all identity fields and old schema refusal, retained evidence gates, CLI roundtrip). Actual exact donor SHA and all 12 embedded firmware hashes checked against its ledger. Synthetic capture fixtures only. Windows/physical NOT RUN. No hosted campaign commissioned.
