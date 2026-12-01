# Joined evaluator 002 receipt consistency check — Draft/HOLD

Additive optional verifier for exact package 002 at e5ed3d623d8451b7dbf4ae9f543f2a61f20c195d. The prior package is immutable. No device, firmware, or Speech changes.

After authenticating and executing the exact replay runner as described in package 002 and PR #38, run from this directory:

    python -B verify_replay.py /path/to/replay-output

Use a quiescent private output directory. This checks the exact 16-step order, status and integer exit codes, fixed 002 manifest/verifier anchors, all log hashes, file inventory, and HOLD boundaries; malformed or incomplete outputs are refused (exit 2). Preserve incomplete outputs separately as adverse evidence, never delete them to obtain a green result. Success means RECEIPT-CONSISTENT-ONLY, not proof of authentic execution, runner identity, log semantics, native build, physical continuity or independent acceptance. An adversary able to rewrite both receipt and logs can construct a consistent synthetic receipt. Authenticate the runner externally and independently inspect the actual logs and denominators. No hostile concurrent file mutation guarantee.

Author controls: `python -B -m unittest -v test_verify_replay`, Linux Python 3.13.5, 12/12 methods (1.567s), no skips. See executed.log. The tests deliberately create synthetic logs, exercise positive and negative CLI paths and reject wrong anchors, missing/reordered/duplicated steps, false result types, modified log, extra/missing members, symlink, duplicate JSON, oversize and unauthorized physical/native claims. Windows execution NOT-RUN. Production replay NOT-RUN. Local git DNS resolution fails; .NET unavailable.

Executed file Git blob pins:
- verify_replay.py: aac8c6163206ccfccb136cbc0cf2f93388170329
- test_verify_replay.py: 9c20976fc160876aded3a9230efc5889880b8946
- executed.log: 83f3b9559766c019afdd8861ae5bd63636b62a4d

Independent review required; physical, deployment and release HOLD.
