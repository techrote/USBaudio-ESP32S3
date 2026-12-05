# UTL-01 physical capture policy v2

Recorded after exploratory native-WASAPI trials A and B and before the next
qualification run. V1 remains preserved as
`qualification-policy.md`; trial A remains **FAIL** under every policy because
its measured interval contains one 480-frame WASAPI position gap and one
matching 480-frame PCM sequence gap. Trial B is exploratory and is not promoted
retroactively to a qualified PASS.

V2 changes only how native-recorder drain data is separated from the requested
measurement window. Trial B retained 950 contiguous sequence frames after the
nominal end while the native recorder drained queued packets. This tail is
observable data outside the requested window; it is reported and bounded rather
than treated as part of the 300-second source interval.

## Fixed profile

- Device: pink-marked Sharpie, UTL-01 composite capture endpoint associated
  with its diagnostic HID through the Windows PnP container.
- Firmware: PR #75 exact-head app SHA-256
  `efcd2297b6f5c366ab0e11607cb6a40fb2913f33c1d0133bb98c52d32fbe7338` at
  `0x10000`, verified by readback.
- Host capture: the pinned native WASAPI tool in v1, exclusive PCM16 stereo,
  48,000 Hz, 10 ms requested period, capture-only, 300 seconds, event-driven,
  MMCSS Pro Audio.
- Capture sequence starts at zero on stream activation. The scored source
  window is exactly sequence `[0, 14,400,000)`.

## PASS rule

- Leading exact-zero prefill is at most 528 frames: one 480-frame UAC callback
  block plus one 48-frame full-speed USB interval. The first indexed sequence
  frame is zero.
- Every indexed frame in the scored 300-second window is in order. No internal
  missing, duplicate, reordered, corrupted, channel-misaligned, or
  post-synchronization silent frames are allowed.
- A terminal shortfall of at most 48 frames (one USB interval) is reported
  separately. The post-window recorder-drain tail is at most 960 frames (two
  10 ms UAC blocks), remains sequential, and is reported separately. These
  limits do not mask any interior error.
- WASAPI device-position gaps/overlaps, discontinuity or timestamp flags,
  buffer errors, silent packets after startup prefill, event timeouts, and host
  service deadline misses are all zero across the entire capture, including the
  drain tail.
- The native recorder's frame-count lower bound remains one 10 ms buffer below
  the requested count. The source sequence bounds above remain independently
  enforced.
- WAVE PCM bytes, raw PCM hash, and receipt counts agree; recording and evidence
  writing complete without error.

This establishes continuity at the Windows capture endpoint for the tested
window. It does not identify a specific USB bus transaction or prove the
absence of every internal firmware queue event.

## Recorded trial after policy freeze — C

Trial C, captured on 2026-12-05, satisfies the individual five-minute v2
capture criteria when its native WASAPI receipt and separate
`sharpie-native-wasapi-exclusive-10ms-5min-C.sequence-v2.json` assessment are
considered together. The native recorder receipt remains
`strictOutcome: INCONCLUSIVE` because sequence-oracle execution is separate;
this record does not rewrite that receipt or change the policy. Trial A remains
a **FAIL** under v2, and Trial B remains exploratory. C used the same
pre-fix application SHA-256
`efcd2297b6f5c366ab0e11607cb6a40fb2913f33c1d0133bb98c52d32fbe7338` as the
fixed profile above. One clean five-minute trial does not qualify the pending-
slot fix or satisfy the repeated-trial and endurance objectives.
