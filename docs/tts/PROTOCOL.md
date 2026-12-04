# TTS CDC control protocol

Protocol version 2 is a bounded ASCII line protocol. A command line is at most 383 bytes excluding CR/LF. Commands are admitted to a fixed four-entry SPSC queue; responses are retained across partial TinyUSB CDC writes rather than being discarded after a short write.

## Command lifecycle

Every non-empty completed input line receives a monotonically increasing command ID.

- `ACK id=N ADMITTED` means command `N` has been admitted to the DSP/control task queue. It has **not** necessarily executed yet.
- `OK id=N ...` means admitted command `N` completed successfully.
- `ERR id=N ...` means the line was rejected or the admitted command completed with an error.
- `ERR id=N BUSY` is emitted when the four-entry command queue is full. It has no preceding `ACK`.
- `ERR id=N LINE_TOO_LONG` is emitted for an overlong line. It has no preceding `ACK`.

The USB task is the sole producer of the CDC transmit queue. The synth/control task is the sole producer of a separate completion queue. The USB task serializes admission/rejection notices and completed-command responses, retaining unsent bytes until TinyUSB accepts them. Command IDs make admission and completion unambiguous even when several commands are in flight.

The frozen TTS-FOUNDRY-001 firmware used protocol v1, where responses began directly with `OK` or `ERR`. `tools/tts/tts_serial.py` accepts both forms.

## Commands

- `SAY <text>` — bounded ASCII English-oriented normalization/G2P then synthesis.
- `PHON <symbols>` — explicit space-separated symbols such as `HH EH1 L OW`. Stress suffixes `0..2` are accepted.
- `RATE <50..200>` — duration scale in percent; 100 is nominal.
- `PITCH <-1200..1200>` — global pitch offset in cents.
- `STRESS <50..200>` — stress emphasis amount.
- `VOICE <0..3>` — engine-specific base voice register.
- `CANCEL` — cancel the active engine and invalidate all application-queue PCM belonging to the preceding utterance generation.
- `STATUS` — engine identity, settings, lifecycle generations, bounded transport counters, render timing buckets, heap/stack telemetry and state size.
- `HELP` — command synopsis.

Starting a successful `SAY` or `PHON` command advances the utterance generation. This prevents queued PCM from a replaced utterance from preceding the new one.

## Cancellation semantics

`CANCEL` deliberately distinguishes four layers:

1. **Engine state:** cancellation is executed by the synth/control task, which is the only task allowed to mutate synthesis-engine state.
2. **Application audio queue:** immediately after engine cancellation, the utterance generation advances. Old-generation packets remain physically in the SPSC ring only until the USB consumer encounters them, but they are ineligible for delivery and are discarded.
3. **TinyUSB/USB FIFO:** data already admitted below the application ring is not retroactively recalled by `CANCEL`.
4. **Host-delivered audio:** data already transferred to Windows is necessarily outside device cancellation control.

The final `OK id=N CANCEL ... app_queue_invalidated=1 usb_fifo_recall=0` response is therefore an acknowledgement of engine cancellation plus application-queue invalidation, **not** a claim of instantaneous host silence. `STATUS cancel_app_max_packets` records the largest observed application-side packet interval from cancellation to the first packet serviced under the cancellation generation; the physical campaign must measure cancellation-to-silence at the captured host endpoint separately.

## Session and stream lifecycle

Control-session ownership and audio-stream lifetime are separate:

- USB mount/unmount and CDC DTR open/close transitions terminate the current control session. They invalidate partial input lines, pending old-session commands/completions and the active utterance. TinyUSB CDC software FIFOs are cleared on DTR transitions.
- USB suspend/resume deliberately pauses and resumes the current utterance. It does not create a new control session.
- UAC alternate-setting 1→0→1 deliberately pauses and resumes the current utterance. Each transition advances the **stream epoch**, so pre-transition PCM cannot leak after restart.
- `RATE`, `PITCH`, `STRESS` and `VOICE` settings persist across control-session transitions until changed or rebooted. Pending commands, partial lines, acknowledgements and active utterances do not.

A session transition may request engine cancellation while a newer session is already submitting work. The cancellation request carries the utterance generation it applies to; if a newer utterance has already replaced it, the delayed request is discarded rather than cancelling the newer engine state.

## Status interpretation

Important transport fields include:

- `session`, `generation` — current control-session and utterance generations.
- `stale_audio` — application packets discarded because their stream epoch or utterance generation was obsolete.
- `busy`, `line_long` — bounded command admission rejections.
- `stale_cmd`, `stale_resp`, `stale_tx` — old-session work rejected at successive transport stages.
- `tx_partial`, `tx_block` — partial/temporarily blocked CDC transmission observations.
- `completion_fail`, `audio_push_fail` — invariant-violation counters; these should remain zero in qualification.
- `render_calls`, `render_total_us`, `render_max_us`, `render_over_1ms`, `r100`..`r1000` — target rendering timing evidence. The bucket fields are mutually exclusive upper-bound buckets.
- `status_version=2` retains all version 1 fields and adds target-local queue and packet-pipeline telemetry. `app_queue_depth_approx` is a best-effort snapshot clamped to the eight-packet queue capacity. `app_queue_high_water_bound` is a producer-side upper bound; it may overstate the actual peak if the consumer drains packets while the producer is constructing one. Treat both as queue diagnostics, not proof of USB endpoint delivery.
- `packet_build_calls`, `packet_build_total_us`, `packet_build_max_us`, and `packet_build_over_1ms` measure the synth task from immediately before the render call through PCM conversion and application-queue insertion. This scope includes rendering, gain/clipping, PCM packing, queue insertion, and the measurement boundary calls. The `packet_build_over_1ms` counter uses a strict `> 1000 us` threshold. It is separate from the existing render-only interval.
- `say_phon_cmd_deq_to_first_app_packet_enq_calls`, `say_phon_cmd_deq_to_first_app_packet_enq_total_us`, and `say_phon_cmd_deq_to_first_app_packet_enq_max_us` measure command dequeue to the first matching PCM packet successfully enqueued in the application queue. `say_phon_first_packet_pending=1` means the current event has not completed. Events are discarded across cancel or stream/session/generation transitions. These values are firmware application milestones; they do not measure USB transmission, host receipt, or audible output.
- New cumulative microsecond totals are uint32 and wrap after 71.6 minutes of accumulated measured time. Keep comparison intervals short enough to disambiguate counter wrap, or mark them inconclusive.
- `heap_free`, `heap_largest`, `stack_synth`, `stack_usb` — live target memory telemetry.
- `fifo_short` — short TinyUSB audio FIFO writes.
- `cancel_app_max_packets` — application-side cancellation marker only; it is not host cancellation-to-silence evidence.

Increasing response storage for STATUS v2 adds 3,072 bytes of static space across the completion and TX slots, plus 256 bytes to the synth task's local response buffer. This cost is calculated from the configured slot counts; target RAM and stack headroom remain unqualified until an ESP32-S3 build/map and physical runtime observation are captured.

Protocol v2 remains specific to this TTS lane and is not a repository-wide ABI.
