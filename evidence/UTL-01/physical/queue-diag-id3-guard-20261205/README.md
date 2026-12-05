# Queue diagnostic ID 3 stop-guard trial

This trial repeats the deterministic, exclusive-WASAPI 482,400-frame playback used in the three earlier stop-guard runs, now with HID Feature report ID 3 enabled. The acceptance rule remains unchanged: assess the 480,000-frame target prefix and the 2,400-frame valid-sequence guard separately.

## Prepared evidence

- [Protocol and acceptance rules](protocol.json)
- [Deterministic 48 kHz stereo PCM16 source](sharpie-id3-guard-source.wav)
- [Source-sequence oracle](source-oracle.json)
- [Source-generation receipt with PCM/WAV hashes](source-generation.json)
- [App-only flash and readback receipt](flash-receipt.json)
- [Installed application readback](installed-app-readback.bin)
- [Trial 1 overall-verdict correction](trial-01-verdict-correction.json)
- [Trial 1 original host receipt, retained unchanged](sharpie-native-wasapi-id3-guard.public.receipt.json)
- [Built diagnostic firmware package](../../target-speaker-playback-queue-diag/README.md)

The generated source contains 482,400 valid indexed frames, from sequence 0 through 482,399. Its source oracle passes with zero sequence errors. The first 480,000 frames are the declared target; the final 2,400 frames form a 50 ms valid guard. The earlier receipts retained the same sequence, frame count, format, peak and RMS but not their source WAV/PCM hash, so exact byte-for-byte historical input identity is not independently established.

Earlier guard receipts report event-count percentiles but not the exact sum of event intervals, so those percentiles cannot establish an exact aggregate playback duration. The current renderer adds first/last event QPC ticks and interval tick-sum/mean fields. Retain those alongside stream-boundary timestamps and avoid interpreting host wake timing as USB or presented-sample timing.

## Hardware state

The 229,824-byte ID 3 app was written to pink-marked Sharpie at `0x10000`; full readback matched SHA-256 `900d1805e38ea842f01a93d76e0cdd760ca576ff32a0cdea94d43dcf382b2916`. No bootloader, partition table or eFuse was written. After reset, Windows restored the UAC playback/capture endpoints and matching HID. Feature GET_REPORT ID 3 returned `AVAILABLE` in all five trials.

## Result

Physical results: target prefix **PASS** in 5/5 trials; strict full stream **FAIL** in 5/5. The three 482,400-frame runs passed their 480,000-frame target prefixes and ended 190/385/385 frames short. Two 487,200-frame runs passed the entire earlier 482,400-frame prefix and ended 353 frames short in the added tail. ID 3 showed queue depth zero, balanced enqueued/dequeued bytes, and zero queue-full, stale, invalid or sampled FIFO-overflow observations. These results support stop-boundary-dependent loss and do not establish the precise cause or USB wire delivery. The [campaign summary](campaign-summary.json), [trial 1 verdict correction](trial-01-verdict-correction.json), and [extended-tail test](../queue-diag-id3-tail-extension-20261205/README.md) preserve the evidence. The native WASAPI wrapper reads ID 3 after a fresh final Report 2 snapshot; missing or malformed reports remain independent `NOT-AVAILABLE` / `INCONCLUSIVE` diagnostics.

The earlier stop-guard trials and their full receipts remain unchanged under `../native-wasapi-queue-stop-guard-20261205/`.
