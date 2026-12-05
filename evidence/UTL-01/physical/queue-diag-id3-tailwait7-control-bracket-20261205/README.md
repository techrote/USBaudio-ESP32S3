# Two drain wakes plus a bounded tail wait

These two predeclared trials reused Sharpie's installed `speaker-playback-queue-diag` profile and the exact 487,200-frame deterministic source from the earlier tail-extension campaign. No firmware write occurred. The playback endpoint was selected through the saved private HID identity and verified by Windows PnP container binding; the private serial is not included here. Capture and host monitoring were off.

## Procedure

Each run submitted the exact stereo PCM16/48 kHz source through exclusive event-driven WASAPI, requested the 100,000 × 100 ns period (10 ms), waited for two required post-source event wakes, then called `WaitOne(7 ms)` once without submitting more audio. The wrapper read control Report 2, Feature Report 3, then control Report 2 again on the same serialized HID handle. A target-prefix PASS requires that bracket to be stable and match the stopped generation.

The source is [the existing 487,200-frame sequence WAV](../queue-diag-id3-tail-extension-20261205/sharpie-id3-extended-guard-source.wav), SHA-256 `d3c4ef0f36752613596761c78d2b0fd856280126accaab40d0a04e905adb9c31`; its PCM SHA-256 is `b7976898118b0ce2218e5030dd5c153cfbd5cbf7f1d1dee0071a141b58888d4a`. The first 482,400 frames are the target prefix and 4,800 valid indexed frames form the tail.

## Results

| Trial | WASAPI source | Requested tail wait | Measured wait | Optional event | Target prefix | Full source |
|---|---|---:|---:|---:|---|---|
| First | PASS, 487,200 frames | 7 ms | 10.077 ms | 1 | FAIL | FAIL |
| Repeat | PASS, 487,200 frames | 7 ms | 9.971 ms | 1 | PASS | FAIL |
| Short-timeout probe | PASS, 487,200 frames | 1 ms | 9.979 ms | 1 | PASS | FAIL |

All three optional waits observed an additional event at about 10 ms after the second required drain. Neither the 7 ms requests nor the 1 ms probe produced a timeout before that event in these runs. This is consistent with late host resumption or timer scheduling around the 10 ms period; these trials do not isolate which Windows mechanism caused it. Interpret the measured QPC duration and event count as host-side WASAPI observations, not a precise USB transfer or sample-presentation interval.

The first run had a genuine target-region failure. ID 3 field first_discontinuity records the first valid sequence mismatch after synchronization: expected 960 / received 0, callback 29, frame offset 0. Separately, the run counted 960 invalid codeword frames, but did not retain their positions. The receipt therefore does not show whether invalid frames preceded that mismatch, and does not prove that the source or host reset/replayed exactly 960 frames. Total sequence mismatches were 2,998 and reorders 2,038. Keep the 960 invalid-frame count distinct from the queue 960-byte prefill/high-water (240 stereo PCM16 frames). The 7 ms repeat and 1 ms probe had no target-prefix invalid codewords; their first valid mismatches occurred after the target at expected 487,200 / received 486,240, with 135 and 136 reordered frames respectively. The direct Report 2 → ID 3 → Report 2 bracket was stable in all three runs. The two clean runs therefore qualify the 482,400-frame application-callback prefix, while their full 487,200-frame streams still fail.

Both post-run ID 3 reports showed queue depth zero, equal enqueued/dequeued packet and byte counts, and zero queue-full, stale, invalid-packet, or sampled FIFO-overflow observations. This does not prove USB OUT wire delivery. The two results also show run-to-run startup/sequence variation; neither the two-wake nor effective third-wake profile is qualified as reliable.

## Receipts and protocol

- [First declared protocol](protocol.json)
- [Repeat declared protocol](repeat-protocol.json)
- [1 ms probe protocol](tailwait1-protocol.json)
- [First physical receipt](sharpie-native-wasapi-drain2-tailwait7.public.receipt.json)
- [Independent repeat receipt](sharpie-native-wasapi-drain2-tailwait7-repeat.public.receipt.json)
- [1 ms probe receipt](sharpie-native-wasapi-drain2-tailwait1.public.receipt.json)
- [Machine-readable summary](results.json)
- [Current Report 2 bracket and prefix rule](../../../../specimens/utilities/UTL-01-sequence-signal/host/native_wasapi_playback.py)

The receipts retain the host renderer assembly hash, exact source hash, QPC boundaries, callback counters, generation association, direct control-read bracket, and sanitized endpoint binding. They do not include private device serials or endpoint paths.

## Diagnostic field limits and next discriminator

The source audit confirms that first_discontinuity means first valid decoded sequence mismatch after synchronization; it does not locate invalid codewords. Existing queue/high-water diagnostics are byte counts, while the sequence oracle invalid-codeword counter is in frames. The source-level reasoning, derived 384-frame startup-silence estimate, queue-path review and proposed bounded ingress/callback trace are recorded in [startup-anomaly-source-review.json](../queue-diag-id3-postreset-tailwait7-20261205/startup-anomaly-source-review.json).

The first valid-mismatch field does not locate the separately counted invalid frames. The source review explains the distinction, queue units, the conditional 384-frame startup-silence inference, and the next trace needed to separate ingress from queue/callback behavior: [startup-anomaly-source-review.json](../queue-diag-id3-postreset-tailwait7-20261205/startup-anomaly-source-review.json).
