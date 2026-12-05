---
id: UTL-01-SEQUENCE-SIGNAL
version: 0.1.0
as_of: 2026-12-05
status: draft-hold
---

# UTL-01 — indexed USB audio sequence signal

## Scope and evidence classes

UTL-01 is the issue #7 utility specimen in [`specimens/utilities/UTL-01-sequence-signal/`](../../specimens/utilities/UTL-01-sequence-signal/README.md). It is an independent 48 kHz stereo PCM16 UAC2 sequence source/sink and host WAV continuity analyzer. It is not WiDAC and does not use Wi-Fi, SDR, analog conversion, a proprietary driver, or host plugin.

| Claim | Evidence class | Boundary |
|---|---|---|
| The source encodes a 28-bit modulo frame index into signed stereo PCM16 and reserves exact zero for startup silence. | Source-derived | Codec is deterministic. It proves no USB transport behavior. |
| The analyzer rejects noncanonical signed PCM lanes, partial stereo frames, gaps, duplicates, reordering, post-sync silence, and overlong zero prefill. | Host test | Unit tests use synthetic buffers/WAVs, not a USB capture. |
| The Windows recorder selects explicit PortAudio WASAPI device indices, retains the source and capture WAVs, checks PortAudio status flags, and emits a JSON receipt. | Source-derived / host build | It uses PortAudio blocking I/O. It does not report WASAPI device positions or native discontinuity flags. |
| The firmware callback reports generated/accepted frame counts, sequence oracle counters, callback execution time, callback-budget overrun, and playback/capture alternate-setting generations. It passes the microphone task's captured generation lease to the application; stale leases are rejected before consuming a new stream's reset or advancing sequence state. The component drops a block when a valid callback crosses a stream-generation transition. | Source-derived / target build | Callback accounting does not prove on-wire delivery; the overrun metric compares callback execution time to nominal frame duration and is not a USB scheduling deadline. A native regression forces the old-lease-after-restart interleaving. |
| Compiled UAC2 descriptor has UAC2 protocol on every audio interface, active AS General and Type I PCM descriptors for stereo 16-bit PCM, exact terminal links, OUT `0x01`, explicit feedback IN `0x81`, recording IN `0x82`, endpoint ownership/counts, 196-byte data endpoint maxima, and clock ID 4 internal programmable. | Compiled ELF descriptor extraction plus negative mutation tests | This is not a physical USB protocol-analyzer capture or proof of Windows acceptance. |
| A host playback trial has no fresh playback-sink acknowledgment from firmware. | Implementation limitation | Duplex disposition remains INCONCLUSIVE even when the capture sequence passes. |
| Physical enumeration, transfer, endpoint acceptance, streaming continuity, recovery, clock drift and latency. | NOT-RUN until exact hardware trial | Do not infer these from source or CI. |

## Signal semantics

For sequence `n` modulo `2^28`, the left code is `n & 0x3fff`; the right code is `(n >> 14) & 0x3fff`. The left PCM value is `left_code - 8192`. Right codes map to `[-8192,-1] ∪ [1,8192]` by adding one to nonnegative centered values. This is bijective and has zero mean over a complete right-lane alphabet. `(0,0)` therefore cannot be a valid encoded frame. At 48 kHz the counter wraps after 93 minutes 12.405 seconds; half-range modular ordering becomes ambiguous after 46 minutes 36.203 seconds.

Only exact `(0,0)` may precede the first indexed frame, bounded to 48,000 frames and reported as startup prefill. A noncanonical nonzero prefix is a failure; silence after synchronization is a failure. An all-silence capture is a failure, including when the requested minimum is short. The first valid sample is a relative anchor; this analyzer does not know an independently armed absolute expected index. Forward sequence gaps are reported separately from unresolved `missing_frames`; a bounded 256-frame map lets a later recovery classify a late arrival and reduce the unresolved count. Older arrivals outside that window remain conservative reorder/missing errors and cannot evict recent sequence history.

## Recorder limits

The host recorder uses PortAudio's WASAPI backend and blocking `RawInputStream` or `RawStream`. Duplex `RawStream` device order follows input then output as specified by the [python-sounddevice stream API](https://python-sounddevice.readthedocs.io/en/latest/api/streams.html). Receipt fields for WASAPI device-position gaps and discontinuity flags are explicitly `null`, because this layer does not expose them. `PortAudio_stream_latency_seconds` is the stream latency PortAudio reports, not an end-to-end loopback measurement. Host loop service percentiles use a bounded reservoir; maximum service time is tracked exactly across every block. Samples include blocking write/read calls and bounded evidence-queue handoff; they are not USB or roundtrip latency.

Capture-only PASS means an indexed capture met minimum decoded-frame count, had no oracle errors or PortAudio input overflow, and had the exact requested host read count. Duplex capture-side PASS is not sufficient to pass the duplex run: without a fresh firmware receive acknowledgment, the overall result is INCONCLUSIVE. Shared-mode conversion may explain invalid codewords but cannot erase observed missing, duplicated, reordered or excessive-prefill errors.

## Repository and build boundary

Firmware pins ESP-IDF 5.5.6 source commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, `espressif/usb_device_uac` 1.3.2 and `espressif/tinyusb` `0.19.0~3`. The firmware exposes UAC2 playback and capture callbacks with lab VID/PID `303A:80FD`. The reproducible overlay advances each component generation exactly once per AudioStreaming alternate-setting change before activation and passes the microphone task's captured lease into the application. The app advances its generation once for the same callback. A callback carrying an obsolete lease is rejected before it can consume the new stream reset or advance the sample index; the component also discards a block if stop/restart occurs while a valid application callback is running. The overlay checker asserts app/component increment counts, lease forwarding and ordering, exact normalized source/header hashes, idempotence and tamper rejection. It changes no descriptors, packet scheduling, feedback policy or clocking. This is not the TRN-01 patched transport. The stock component's broader FIFO behavior is not qualified by this specimen. Reuse TRN-01 for transport reliability investigations rather than attributing its physical results to UTL-01.

The [local evidence index](../../evidence/UTL-01/README.md) links exact-revision Python, native and descriptor receipts plus the target image, bootloader, partition table, SDK configuration and dependency lock. Hosted exact-head CI is pending PR publication. Until a physical trial is recorded against those exact hashes, the specimen remains Draft/HOLD and physical status remains NOT-RUN.
