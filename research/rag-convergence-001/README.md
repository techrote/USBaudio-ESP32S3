# RAG-CONVERGENCE-001 — Draft/HOLD
Independent optional research tools; no common runtime or firmware dependency. Original compute and DSP-03 specimens remain standalone.
- Node 18+: `node research/rag-compute-001/verify.mjs` (add pinned Diviner evidence path for archive replay).
- Python 3: `python research/rag-convergence-001/independent.py`; `python research/rag-convergence-001/retrieval.py /tmp/rag-receipts`; `python research/rag-convergence-001/cluster.py /tmp/cluster.csv`.
- Archive recovery: clone Diviner read-only at 771064d419c4391f8252a31107606f4a801e8186, `python research/rag-convergence-001/archive_recovery.py <evidence-dir>`. Verifies five archive receipts/CRCs and reports terminal statuses, does not demodulate or reconstruct all measurements. No private data uploaded.
- Trace replay: `python research/rag-convergence-001/trace_verify.py <DSP-03 stdout.csv>`. Host rows are HOST; future target capture requires separate firmware/board receipts. Serial output occurs after each timed set, observer measured, not automatically subtracted.
- Hosted CI checks exact head (not synthetic merge ref). Inspect every job, artifact and source hash. Pending/failure not pass.
- Retrieval outputs are lexical ranking and structural results; no independent answer-generating model. Expected-answer rubrics never enter scoring. Human review semantic evidence and caveats. The original claim index stays versioned.
- See [physical protocol and UAC advisory](../../docs/rag/CONVERGENCE-QUALIFICATION.md) and [USB clusters](../../docs/rag/CONVERGENCE-USB-CLUSTER.md). No physical work; no flash, reference mutation, USB-UAC modifications or merge.

For raw archived kernels and wireless counter reconstruction (after pinned archive integrity checks): `python3 research/rag-convergence-001/raw_replay.py /path/to/diviner/evidence /tmp/replay`. The kernel result includes per-repetition statistics, matched metadata and fingerprints; wireless results use exact recorded counters and histogram bounds, not inferred individual RTTs. Re-demodulation of retained SDR buffers is NOT-RUN.

Optional fan cohort offline replay: `python3 research/rag-convergence-001/fan_sdr_replay.py /path/to/diviner/evidence /tmp/fan-replay`. Requires g++17, no hardware or reference modifications. Independently converts raw native samples, checks conversion bytes, and computes conditional known-sequence errors; it rebuilds the pinned upstream decoder rather than claiming an independently designed demodulator. Full fast/initial cohorts and independent decoder remain NOT-RUN.
