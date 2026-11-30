# TTS-CAPTURE-RECEIPT-001 — Draft/HOLD

Optional offline receipt intake for #39 corrected USB identities, #34 physical acceptance ledger. No firmware modification, USB access, flashing or owner authorization. Original #30/#35/#36 physical handovers remain immutable; their older PID references must not be used for corrected firmware. Corrected candidate 749df2948312c275be0d911df18d62a3a3a61b3e, run 46411881956, exact pins in validate.py.

After separately authorized owner tests, use Python 3 on Windows or Linux. Generate a template (PowerShell 7 or cmd; avoid UTF-16 redirection in Windows PowerShell 5.1):

    py -3 validate.py template TTS-01-microvox

Save stdout as UTF-8 receipt.json. Other names: TTS-02-lpc-speak, TTS-03-neurovox, TTS-04-polyglot. Fill in actual board alias (no serial/MAC), OS, capture API, endpoint alias, observation and five distinct evidence filenames and SHA-256 hashes. Put raw evidence next to receipt. Retain enumeration, actual flashed image/command/custody record, timestamped CDC transcript, host capture log (endpoint identity, sample position, continuity and API flags), unprocessed stereo PCM16 48 kHz WAV. Use Get-FileHash -Algorithm SHA256 in PowerShell (lowercase hash for JSON). Do not fill fields with guesses. Template identity is expected, not measured; compare real custody and enumeration before submission.

    py -3 validate.py validate receipt.json
    py -3 -m unittest -v

INTAKE-VALID means structurally valid and internally hash-consistent submission only. No proof that attached files were obtained from physical USB; no parsed telemetry or continuity, latency or intelligibility adjudication. Full-scale sample counts are content observations, not target clipping telemetry. Adverse and inconclusive observations remain distinct. Failed cases lacking a WAV or any required file should still be submitted separately to #34 as partial evidence, never fabricated to pass intake. Review original evidence independently. Keep private files private. No physical or release gate closed by this optional tool.

Executed author evidence on Linux: 5 unittest methods PASS, including 12 positive/adverse intake permutations and 22 rejection cases (18 receipt mutations, 2 invalid WAV, duplicate JSON key, symlink). All inputs synthetic; Windows execution NOT-RUN. Source SHA256 d700c83df537d2026a05d9f07f4fae8bd8fb1ec1744042e4eaa2cf6549b2dbab; test SHA256 2867d57708ea8a525b469533f5e180cf76784a48c461efc69f13b2edf52a6266. No new hosted CI.
