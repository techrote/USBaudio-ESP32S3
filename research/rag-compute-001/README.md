# RAG-COMPUTE-001 reproduction guide

Draft/HOLD; additive research, not firmware or new physical results. Node.js 18+; no third-party packages.

- `node research/rag-compute-001/audit.mjs --test`: five self-tests.
- `node research/rag-compute-001/models.mjs --test`: 24 invariant checks.
- `node research/rag-compute-001/models.mjs /tmp/model-output`: regenerate all seven CSVs and models.json.
- For raw audit, acquire Diviner evidence read-only at 771064d419c4391f8252a31107606f4a801e8186: clone repository, checkout that SHA, then `node research/rag-compute-001/audit.mjs /path/to/cyd-diviner/evidence /tmp/empirical.json`. The audit requires the three exact ZIPs plus five CSVs. ZIP archive SHA-256/size and every local member CRC and size checked. Unavailable larger archives are not silently skipped as if reconstructed. Use only trusted pinned archives.

Both sets of functions and frozen evidence/model invariants were executed in the connector JS runtime; Node CLI packaging has not yet been separately run. Use `node research/rag-compute-001/verify.mjs /path/to/cyd-diviner/evidence` to run both CLIs, compare regenerated output semantically, and check claim/index coverage. Without evidence argument the empirical replay is explicitly skipped; models and index still verify. Results JSON/CSV are not physical qualification.

Research artifacts: empirical.json (per-run PCM metrics and colour, summary arithmetic), models.json and seven CSVs, claims.json, retrieval-questions.json. The question file is a regression rubric, not a claim that an external retrieval agent has passed the questions. Preserve raw archives upstream rather than duplicating device metadata. No new hardware or reference modifications.
