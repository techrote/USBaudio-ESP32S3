---
id: RAG-COMPUTE-EMPIRICAL
version: 1.0.0
status: DRAFT-HOLD
source_commit: 771064d419c4391f8252a31107606f4a801e8186
---
# Independent archive and summary arithmetic audit

This amendment preserves EMP-* baseline claims. No board was flashed or rerun. HOST-REPRODUCED refers only to independent computations on previously recorded data.

## RCE-001 — Recovered raw archives and integrity

Original connector recovery limitation retained for provenance. Convergence hosted CI has since recovered the baseline, supplement, fan, SDR and metal-fast archives and verified complete archive SHA-256, byte counts and ZIP CRC; independent kernel and wireless reconstruction is a separate executable gate, and raw IQ re-demodulation remains NOT-RUN.

HOST-REPRODUCED: three binary ZIPs were retrieved at the pinned [Diviner publication](https://github.com/techrote/cyd-diviner/tree/771064d419c4391f8252a31107606f4a801e8186/evidence). Independently decoded DEFLATE members, verified full archive SHA-256 against upstream receipts, member CRC and byte sizes. PHYSICAL-CAPTURES-PCM-S3.zip: 332632 bytes, 24 member CRCs; PHYSICAL-CAPTURES-PCM-CYD.zip: 573779 bytes, 51 member CRCs; PHYSICAL-CAPTURES-COLOR.zip: 733095 bytes, 17 member CRCs. No per-member cryptographic manifest re-verification or independent telemetry-to-results parser yet. Exact audit script and JSON are in ../../research/rag-compute-001/. ZIP decoder accepts only local-header stored/deflate members without descriptors; use trusted pinned archives, not arbitrary uploads.

During RAG-COMPUTE-001 the large baseline (22,071,088 B), supplement (15,812,579 B), and fan RF (1,146,393 B) returned empty content with blob identifiers via the connector. The original mission therefore left kernel samples, wireless raw messages and raw IQ re-demodulation NOT-RUN. Convergence subsequently executed kernel and histogram replay and fan IQ re-demodulation (CONV-005/006); this distinction preserves the original evidence boundary. Direct Git clone unavailable in this environment. No reference repositories modified.

## RCE-002 — PCM admission and quality

Digital PCM buffer and packet counters cannot prove analog audio continuity. Concealed/rendered is an observed fraction, not the same denominator as source coverage; a modeled PLC percentage cannot be compared as measured improvement over Diviner without matching workload and denominator.

HOST-REPRODUCED: from raw capture ZIP results.json target-exported TX/RX counters and energy sums (not captured per-sample waveform), not derived fields. audio-s3-pair-01: 0 run records, 0 MEASURED, FAILED; audio-s3-pair-02: 48 run records, 22 MEASURED, FAILED; audio-s3-pair-deferred-01: 48 run records, 25 MEASURED, FAILED; audio-bidirectional-01: 48 run records, 0 MEASURED, FAILED; audio-bidirectional-deferred-01: 48 run records, 2 MEASURED, FAILED; audio-deferred-fresh-01: 1 run records, 1 MEASURED, CAPTURE COMPLETE; audio-deferred-single-01: 1 run records, 0 MEASURED, FAILED; audio-fresh-single-01: 1 run records, 0 MEASURED, FAILED. Eight closed attempt directories plus setup-only diagnostic; 195 attempted run records / 50 measured, 145 failed, one zero-run startup record plus one setup-only diagnostic listed in the archive receipt, without a results.json. Preserve terminal status. Nonconcealed source coverage = (rendered - concealed)/source blocks; observed concealment = concealed/rendered, different denominator; SNR = 10 log10(reference energy/error energy), conditional on rendered observations. See per-run JSON for nonconcealed coverage, samples, SNR, future rejects. Unsynchronized clocks and aggregate energy sums preclude end-to-end latency and sample-level correlation. This audit does not reimplement the target reference generator. No admission deficit may be interpreted as isolated RF loss.

## RCE-003 — Graphics and heap

HOST-REPRODUCED: 36 measured windows, 12 workloads, 3 each. From end records (actual elapsed_us, completed frames), pooled presentation histogram counts and sampled largest heap blocks. color/fullscreen/gate/off/layers1: 25.000 fps, sampled largest minimum 47092 B; color/fullscreen/gate/off/layers2: 22.333 fps, sampled largest minimum 47092 B; color/fullscreen/gate/rgb111/layers1: 7.889 fps, sampled largest minimum 47092 B; color/fullscreen/gate/rgb111/layers2: 3.667 fps, sampled largest minimum 47092 B; color/fullscreen/gate/rgb444/layers1: 7.000 fps, sampled largest minimum 47092 B; color/fullscreen/gate/rgb444/layers2: 3.000 fps, sampled largest minimum 47092 B; color/fullscreen/gate/rgba5551/layers1: 7.000 fps, sampled largest minimum 47092 B; color/fullscreen/gate/rgba5551/layers2: 3.000 fps, sampled largest minimum 47092 B. Histogram p99 is an upper bound, withheld for n<100. Heap observations are sampled rather than allocation proofs. RGB565 backing and wire remain unchanged; these are conversion-path measurements. SPI full-frame 153600 B/32281 us = 4.758 MB/s (DERIVED from published summary, n=384). No raw baseline timing reconstruction.

## RCE-004 — Kernel and wireless table arithmetic

Kernel p99 and nearest-rank distributions require raw samples for independent reconstruction; the numbers in this original claim are summary-table arithmetic. Convergence raw_replay.py independently checks target-exported sample arrays against the published table and reports any mismatch. Wireless p95/p99 are histogram upper bounds, not exact individual RTT percentiles.

DERIVED from pinned [S3 comparison CSV](https://github.com/techrote/cyd-diviner/blob/771064d419c4391f8252a31107606f4a801e8186/evidence/S3-COMPARISON.csv) and [wireless CSV](https://github.com/techrote/cyd-diviner/blob/771064d419c4391f8252a31107606f4a801e8186/evidence/WIRELESS-OVERVIEW.csv). Internal matched cells 22, PSRAM 22; CYD unique n=16896 (do not count duplicated CYD comparison rows twice), S3 n=33792. Median speedup 1.0407–1.2329x; saving 3–912 us, PSRAM equal medians 21/22. Wire table 22 selected cells, 64/66 represented run records; not the full failed campaign population. Min reply 4980 us, max 568765 us. RTT conditioned on replies; no latency distribution can be synthesized from p99 upper bounds alone. No measured matched RPC or optimized S3 kernel result.

## RCE-005 — SDR conditional denominators

DERIVED from [fan comparison CSV](https://github.com/techrote/cyd-diviner/blob/771064d419c4391f8252a31107606f4a801e8186/evidence/FAN-FRAMED-REPEAT.csv) and [fast findings CSV](https://github.com/techrote/cyd-diviner/blob/771064d419c4391f8252a31107606f4a801e8186/evidence/METAL-FAST-FINDINGS.csv). 192 receiver records, not independent TX trials. Group by cohort, receiver, requested rate; sum errors/bits, never average percentages or count a missing header as zero BER. prior/rx/4416000: headers 3/3, 53/3072 compared bits, BER 1.725%; prior/rx/8832000: headers 0/3, 0/0 compared bits, BER undefined; prior/rx2/4416000: headers 3/3, 41/2816 compared bits, BER 1.456%; prior/rx2/8832000: headers 0/3, 0/0 compared bits, BER undefined; fan/rx/4416000: headers 3/3, 56/2560 compared bits, BER 2.188%; fan/rx/8832000: headers 0/3, 0/0 compared bits, BER undefined; fan/rx2/4416000: headers 3/3, 64/2816 compared bits, BER 2.273%; fan/rx2/8832000: headers 3/3, 196/768 compared bits, BER 25.521%. Neither finite header success nor conditional BER establishes sustained decoded audio. No independent IQ demodulation. Airflow, geometry and initialization co-varied; no thermal causality.

## Reproduce

Node 18+; clone the reference repository read-only at 771064d419c4391f8252a31107606f4a801e8186, then from this repository run `node research/rag-compute-001/audit.mjs /path/to/cyd-diviner/evidence /tmp/empirical.json`. `node research/rag-compute-001/audit.mjs --test` runs five small self-tests. Original execution used the same pure JS functions in the connector runtime; full archive SHA and counter invariants passed. Compare against empirical.json; no host execution speed inferred. Source CSV blob IDs are provenance, not independently verified hashes. Source files read from exact revision. No new physical observation.
