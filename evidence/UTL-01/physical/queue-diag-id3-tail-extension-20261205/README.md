# ID 3 valid-tail extension trial

This declared follow-up adds 100 ms of valid indexed audio after the earlier 482,400-frame source. The acceptance prefix is the full earlier source. If that prefix passes and any shortfall moves into the newly appended 4,800 frames, the loss follows the stream stop boundary. If callbacks still stop near the same absolute sequence number, a fixed-duration or lifecycle boundary is more likely.

## Prepared evidence

- [Declared protocol and verdict rules](protocol.json)
- [487,200-frame deterministic PCM16/48 kHz source](sharpie-id3-extended-guard-source.wav)
- [Source-sequence oracle](source-oracle.json)
- [PCM SHA-256](pcm-sha256.txt)
- [Source-generation parameters and format](source-generation.json)
- [Installed ID 3 application package](../../target-speaker-playback-queue-diag/README.md)
- [Earlier three-trial ID 3 campaign](../queue-diag-id3-guard-20261205/README.md)

The input oracle passes for sequence 0 through 487,199 with zero errors. The 482,400-frame prefix is the earlier full source; the appended 4,800 frames provide an additional 100 ms of valid samples while the host stream remains active.

## Physical result

Two physical trials completed. Both submitted all 487,200 frames through WASAPI, passed the 482,400-frame target prefix, and failed strict full-stream acceptance with exactly 353 trailing frames absent. Feature report ID 3 was available; queue depth returned to zero, with zero queue-full, stale, invalid or sampled FIFO-overflow observations. This playback-only result supports stop-boundary-dependent loss; it is not USB wire proof and does not establish the precise host/transport cause. No recording endpoint, analog monitoring or host loopback was used. The [two public receipts](sharpie-native-wasapi-id3-tail-extension.public.receipt.json) and [repeat](sharpie-native-wasapi-id3-tail-extension-trial-02.public.receipt.json) retain the runs.

Follow-up drain-count experiments used this same 487,200-frame source. A 12-wake run reached the source end but produced 4,431 post-source sequence mismatches; its earlier ID 3-only target-prefix PASS is now **INCONCLUSIVE** because it lacks an ordered control Report 2 / ID 3 / control Report 2 bracket. The first three-wake run had errors early in the target; the repeat recorded 135 reordered frames after the source, but its earlier target-prefix PASS is also **INCONCLUSIVE** for the same reason. Two-wake repeats retained the 353-frame tail shortfall and pass the prefix based on error-free Report 2 spans. The full-stream verdict remains **FAIL** in every drain-sweep trial, and no drain count is yet qualified as reliable. See the [drain-sweep protocol and results](../queue-diag-id3-drain-sweep-20261205/README.md), the [current prefix reassessment](../queue-diag-id3-drain-sweep-20261205/prefix-reassessment-after-control-bracket-review.json), and the preserved [historical 12-wake adjudication](../queue-diag-id3-drain-sweep-20261205/drain12-target-prefix-adjudication.json).

The subsequent [7 ms tail-wait/control-bracket experiment](../queue-diag-id3-tailwait7-control-bracket-20261205/README.md) observed one additional WASAPI event after about 10 ms in both trials. One run failed inside the target; the other qualified the target prefix with the direct control bracket and then failed full-source continuity with 135 post-prefix reorders.
