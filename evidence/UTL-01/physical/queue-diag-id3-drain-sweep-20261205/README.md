# ID 3 WASAPI stop/drain sweep

This campaign varied only the number of post-source WASAPI event wakes. Every run used the same installed ID 3 firmware and the same validated 487,200-frame deterministic source, with the first 482,400 frames declared as the independently assessed target prefix.

## Results

| Drain wakes | Host render | Target prefix | Full source | Callback result |
|---:|---|---|---|---|
| 2, original trial 1 | PASS, 487,200 submitted | PASS | FAIL, 353 tail frames short | No callback sequence errors before the short tail |
| 2, original trial 2 | PASS, 487,200 submitted | PASS | FAIL, 353 tail frames short | Same 353-frame shortfall |
| 12 | PASS, 487,200 submitted | INCONCLUSIVE on current reassessment | FAIL | First mismatch at expected 487,200 / received 486,240; 4,431 post-source mismatches (1,020 duplicates, 3,411 reordered); no ordered control-read bracket |
| 3, first run | PASS, 487,200 submitted | FAIL | FAIL | Early mismatch at expected 960 / received 0, 960 invalid codewords, 2,559 sequence mismatches and 1,599 reorders |
| 2, repeat after sweep | PASS, 487,200 submitted | PASS | FAIL, 353 tail frames short | Reproduced the earlier two-wake result |
| 3, repeat | PASS, 487,200 submitted | INCONCLUSIVE on current reassessment | FAIL | First mismatch at expected 487,200 / received 486,240; 135 post-source reordered frames, zero missing frames; no ordered control-read bracket |

The original receipts and [earlier separate adjudication](drain12-target-prefix-adjudication.json) are preserved unchanged. A later source review found that ID 3 has no generation identifier and that interrupt Report 2 traffic received after ID 3 might have been buffered before the control read. Under the current rule, an ID 3-dependent prefix PASS requires ordered control GET_REPORT(Input, 2) → GET_REPORT(Feature, 3) → GET_REPORT(Input, 2) reads on one serialized handle. The historical 12-wake PASS and clean three-wake-repeat PASS therefore reassess as **INCONCLUSIVE**, not PASS. The three two-wake prefixes still PASS because their final Report 2 callback counters contain no sequence errors and their reported contiguous indexed span reaches the prefix without requiring ID 3 localization. The [reassessment](prefix-reassessment-after-control-bracket-review.json) preserves this correction without rewriting the original receipts or earlier adjudication.

The repeat three-wake run is a candidate target-prefix result only: the callback reached the final source index, then recorded 135 reordered frames. It did not meet strict full-source acceptance, and the target verdict is now INCONCLUSIVE until re-run with the direct control-read bracket. The first three-wake run demonstrates variability: it had errors inside the target region, while the following three-wake repeat and a two-wake repeat did not. Current reassessment: 3 target-prefix PASS, 1 FAIL, 2 INCONCLUSIVE; all six full-source trials FAIL. Therefore no drain count is qualified as reliable.

Across all six host runs, WASAPI submitted the exact WAV and completed the requested drain wakes. ID 3 was available, playback queue depth was zero after each run, and cumulative queue-full, stale, invalid-packet, and sampled TinyUSB FIFO-overflow observations remained zero. These are firmware callback observations, not USB bus captures or proof of on-wire delivery. No capture endpoint, analog monitor, or host loopback was used.

## Evidence

- [Drain sweep protocol](protocol.json)
- [Default two-wake repeat protocol](repeat-default-two-wakes-protocol.json)
- [Three-wake repeat protocol](repeat-three-wakes-protocol.json)
- [Machine-readable campaign summary](campaign-summary.json)
- [12-wake target-prefix adjudication](drain12-target-prefix-adjudication.json)
- [Current target-prefix reassessment](prefix-reassessment-after-control-bracket-review.json)
- [Three-wake first trial](sharpie-native-wasapi-drain3.public.receipt.json)
- [Two-wake repeat](sharpie-native-wasapi-drain2-after-sweep.public.receipt.json)
- [Three-wake repeat](sharpie-native-wasapi-drain3-repeat.public.receipt.json)
- [Earlier 12-wake receipt](../queue-diag-id3-tail-extension-20261205/sharpie-native-wasapi-id3-tail-extension-drain12.public.receipt.json)
- [Earlier two-wake tail-extension trials](../queue-diag-id3-tail-extension-20261205/README.md)

The firmware was not changed during this campaign. Sharpie remains on the ID 3 diagnostic application; Blankie was left untouched. USB suspend/resume recovery, wire-level sample confirmation, audible output, capture continuity, and latency are outside this experiment.

## Diagnostic field interpretation addendum

The first 3-wake receipt's first valid mismatch is expected 960 / received 0 at callback 29, offset 0; that run separately reports 960 invalid frames, 2,559 total sequence mismatches and 1,599 reorders. The later, directly bracketed first 7-ms failure has the same first-valid-mismatch tuple and invalid-frame count, but 2,998 mismatches and 2,038 reorders. Do not copy the totals from one run to the other. In both, 960 invalid codewords are counted in frames without locations. The field named first_discontinuity records the first valid mismatch, not the earliest bad sample, so it cannot show whether invalids preceded the backward mismatch or prove an exact 960-frame reset/replay. Queue prefill/high-water 960 is bytes (240 stereo PCM16 frames). The [per-trial source review](../queue-diag-id3-postreset-tailwait7-20261205/startup-anomaly-source-review.json) retains the distinction, per-receipt residual estimates (384 or 432 frames, conditional and noncausal), and the next trace recommendation; historical receipts and verdict reassessment are unchanged.
