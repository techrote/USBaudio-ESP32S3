---
id: USB-AUDIO-TRANSPORT-CONVERGENCE-001
version: 0.1.0
as_of: 2026-11-28
status: DRAFT-HOLD
---

# USB audio continuity discriminator — host implementation and pending physical test

## Claim USB-CONT-001 — Exclusive WASAPI recorder service contract

**HOST-REPRODUCED; physical retest NOT-RUN.** The direct Windows exclusive capture path was changed to create, initialize, start, service, stop and dispose its NAudio `AudioClient` on one dedicated MTA thread. It obtains capture leases using `GetBuffer`, releases each nonempty lease on the same thread, drains until a zero-frame result, and handles `AUDCLNT_E_BUFFER_ERROR` as a retry on a subsequent event pass. Other COM/device/resource errors remain failures. Capture storage is preallocated and bounded at 512 MiB; audio is copied during the lease, then the file and receipt are written after capture. MMCSS registration, event waits/timeouts, empty/error returns, packet count, device-position gaps/overlaps and host service/QPC-interarrival histograms are retained in the receipt. These host metrics do not confirm USB bus delivery.

`dotnet build tools/usb_audio_capture/UsbAudioCapture.csproj --no-restore -c Release` succeeded with zero warnings and errors, and `dotnet run --project tools/usb_audio_capture/UsbAudioCapture.csproj --no-build -c Release -- --self-check` passed. The self-check crosses the 24-bit modulo boundary and rejects one-frame, 480-frame and 2,880-frame losses, duplicates, adjacent reordering, CRC corruption, channel swaps, truncation and a reset-to-zero event. The analyzer uses a 64-frame pending window so a local reorder is not also reported as missing audio. Endpoint selection tests reject missing IDs, mismatched name/ID pairs, playback and inactive endpoints, and ambiguous duplicate friendly names. A fake endpoint invocation returned `NOT-RUN` with process exit 3 and created no capture file. These host tests do not exercise a device or WASAPI endpoint.

## Claim USB-CONT-002 — R3 sequence profile and historical gaps

**BUILD-PENDING; PHYSICAL NOT-RUN.** The R3 source now has a default-off diagnostic profile that encodes a 24-bit modulo sample-frame index and CRC-8 in each stereo PCM16 frame. The C firmware and C# analyzer use the same polynomial and byte order. Musical R3 remains the default. The full-range diagnostic should never be monitored audibly. The earlier callback-inactivity musical restart remains only in the historical standalone R3 comparison path; it is not accepted as a lifecycle signal. The integrated R1/R2/R3 TRN-01 profiles reset from the transport's explicit lifecycle generation.

The historical R3 capture-only evidence reported four sustained exclusive device-position gaps across the referenced trials: 480 + 480 frames, 2,880 frames, and a further 480-frame gap after reconnect. Those runs used the prior recorder and contained no independent sample-index signal. Their observations remain unchanged. The new profile has not yet been compiled or installed, and no sequence-oracle physical result exists.

After the pinned diagnostic image builds, compare direct exclusive captures from this source against the instrument's historical host-position findings. Retain the raw PCM even on failure. If sample sequence is continuous across a reported device-position gap, the old position observation did not correspond to missing captured PCM. If the sequence reports gaps/corruption/reordering, the capture is discontinuous; firmware callback accounting and host servicing must then be correlated before assigning the cause. This discriminator alone cannot prove which side lost samples.

Reproduction and safety notes are in [the Windows capture tool guide](../../tools/usb_audio_capture/README.md) and [the SYN-PHY-001 profile record](../../specimens/synth/SYN-PHY-001-pm-uac/README.md). Source commit, pinned IDF build, image hash and physical trial receipt must be appended after CI/physical execution; do not infer any of them from this design note.
