# UTL-01 physical capture policy

Policy recorded before the next sustained capture trial on 2026-12-05. Earlier
PortAudio and native WASAPI captures remain exploratory evidence and are not
retroactively qualified by this policy.

## Fixed profile

- Device: the pink-marked Sharpie board, identified from its UTL-01 composite
  endpoint and matching diagnostic HID PnP container.
- Application image: PR #75 exact-head `utl01_sequence.bin`, 226,560 bytes,
  SHA-256 `efcd2297b6f5c366ab0e11607cb6a40fb2913f33c1d0133bb98c52d32fbe7338`,
  installed at `0x10000` with readback verification.
- Capture: exclusive native event-driven WASAPI, stereo PCM16 at 48,000 Hz,
  10 ms requested device period, 300 seconds, capture-only, with MMCSS Pro
  Audio status recorded.
- Capture host implementation: `tools/usb_audio_capture` at source revision
  `f41c01f99d222a64e9f796e941a689893aad07e1`, built with .NET SDK 10.0.402;
  executable SHA-256
  `ec4fa59418febd5df52d4b7a0299e09e0acc0d869c0c92905aae4695c22b7607`.
- Signal: UTL-01 28-bit frame index. The firmware resets the capture sequence
  to zero on stream activation.

## Declared boundaries and PASS rule

- Leading exact-zero prefill may not exceed 528 frames: one configured 10 ms
  UAC microphone callback block (480 frames) plus one 1 ms full-speed USB
  interval (48 frames). The first indexed frame after prefill must be sequence
  zero. Any sequence discontinuity after synchronization fails.
- A terminal sequence shortfall of at most 48 frames (one 1 ms USB interval)
  is recorded separately and accepted as the declared stop boundary. A larger
  shortfall, sequence overrun, or nonzero unexpected suffix fails.
- Internal missing, duplicate, reordered, invalid, channel-misaligned, or
  post-synchronization silent frames must be zero.
- WASAPI device-position gaps/overlaps, discontinuity or timestamp flags,
  buffer errors, silent packets after startup prefill, event timeouts, and host
  service deadline misses must each be zero.
- Captured host frames must meet the native recorder's explicit frame-count
  tolerance (one 10 ms buffer, 480 frames); this does not override the sequence
  checks above.
- The WAVE's closed-file frame count and PCM hash must agree with the native
  recorder's raw capture and receipt. Evidence writing and recorder failures
  fail the trial.

The native recorder's own strict disposition remains `INCONCLUSIVE` when its
CRC sequence oracle is disabled. A combined physical disposition must pair its
WASAPI packet receipt with the independent UTL-01 PCM sequence analysis above.
This proves continuity at the Windows capture endpoint for this workload; it
does not prove a particular USB wire transaction or identify every device-side
internal queue operation.
