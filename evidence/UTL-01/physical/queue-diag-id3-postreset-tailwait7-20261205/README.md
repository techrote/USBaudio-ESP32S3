# Post-reset two-wake replay campaign

Three deterministic replays followed the user reset of Sharpie. The installed `speaker-playback-queue-diag` profile remained unchanged. Each host run selected stereo WASAPI output index 17 only after the runtime PnP ContainerId check matched the selected HID interface. Capture and host monitoring were off. The source and settings were held constant across all trials.

## Results

| Trial | Native renderer | Optional 7 ms wait | Target prefix | Callback-indexed | Reordered frames | Full source |
|---:|---|---|---|---:|---:|---|
| 1 | PASS | 5.575 ms / 0 | PASS | 487,140 | 0 | FAIL |
| 2 | PASS | 9.960 ms / 0 | PASS | 487,335 | 135 | FAIL |
| 3 | PASS | 9.937 ms / 1 | PASS | 487,335 | 135 | FAIL |

All three renderers submitted the exact 487,200-frame PCM16/48 kHz source, negotiated a 10 ms period and 480-frame buffer, and completed two required drain wakes. Every Report 2 → ID 3 → Report 2 generation bracket was stable. The 482,400-frame target prefix passed in all trials; the full source passed in none. Trial 1 had zero callback sequence errors and stopped 60 frames short. Trials 2 and 3 each recorded 135 post-target reorders, first expected at sequence 487,200 / received 486,240. Queue depth returned to zero, enqueued/dequeued counts matched, and cumulative queue-full, stale, invalid-packet and sampled FIFO-overflow counters were zero.

The nominal 7 ms optional event wait did not produce a stable timing result: 5.575 ms with no event, 9.960 ms with no event, and 9.937 ms with one event. The first duration is shorter than the requested timeout and is under investigation; these observations do not identify the Windows or USB scheduling mechanism. Do not use the optional wait as a production drain or flush rule.

These are application callback and host event measurements. They do not prove USB OUT wire delivery, exact packet presentation, or roundtrip latency. Three trials do not qualify reliability. Firmware SHA-256 provenance comes from a prior app-only readback; no immediate pre-trial flash readback was performed.

## Evidence

- [Initial declared protocol](protocol.json)
- [Repeat 2 declared protocol](repeat-02-protocol.json)
- [Repeat 3 declared protocol](repeat-03-protocol.json)
- [Machine-readable campaign results](results.json)
- [Trial 1 receipt](sharpie-postreset-tailwait7.public.receipt.json)
- [Trial 2 receipt](sharpie-postreset-tailwait7-repeat02.public.receipt.json)
- [Trial 3 receipt](sharpie-postreset-tailwait7-repeat03.public.receipt.json)
- [Read-only final device status](final-device-state.public.json)
- [Startup-anomaly source review](startup-anomaly-source-review.json)
- [Offline verification summary](offline-verification.json)
