# TTS-FOUNDRY-002 physical qualification handover

This handover applies to PR #30 after the corrective hosted qualification passes. It does **not** authorize flashing. The physical gate remains Draft/HOLD until the owner names a specific ESP32-S3 board/port for this mission and explicitly authorizes the write.

## Current USB identity collision

The exact PR #30 source build currently advertises MICROVOX 303A:80B1 and LPC-SPEAK 303A:80B2. These IDs collide with integrated synth profiles SYN-01A and SYN-01B. Do not use these unmodified TTS images alongside those synth devices on the same Windows host. The separate overlay tooling from merged PR #39 proposes repository-local TTS test IDs 80C1 and 80C2, but its retained artifacts were built from an older pinned source commit. Rebuild and validate an overlay against the exact current PR #30 head before using an overlay image for physical qualification; never substitute the older artifact or infer identity from its PID alone. These provisional values are not external VID/PID allocations.

## 1. Freeze the exact candidate

1. Record `git rev-parse HEAD`; it must match the successful PR workflow head.
2. Download the two `tts-target-*` artifacts from that exact run.
3. For each engine, retain the schema-2 target receipt, `source.txt`, `idf-commit.txt`, compiler receipt, size report and copied `flash/` tuple.
4. Verify every flash image SHA-256 against the target receipt before any write. Do not use arbitrary `build/**/*.bin` files; the receipt is derived from ESP-IDF `flasher_args.json`.
5. Keep MICROVOX and LPC-SPEAK as separate installations/evaluations. Do not overwrite an unrelated device to save time.

## 2. Identify and authorize the board on Windows

Before flashing, inventory present devices and record only the non-sensitive identity needed to maintain custody:

```powershell
Get-PnpDevice -PresentOnly | Sort-Object Class,FriendlyName | Format-Table -AutoSize Class,FriendlyName,InstanceId,Status
Get-CimInstance Win32_SerialPort | Format-Table -AutoSize DeviceID,Name,PNPDeviceID
```

If ROM-loader identification is required, place only the candidate board into BOOT/RESET mode after owner approval, then use read-only esptool probes such as `chip_id` and `flash_id`. Record board alias, chip revision, flash capacity, detected PSRAM if independently available, ROM COM port, normal application COM port, VID/PID/product/interface strings, and the recovery sequence. Do not publish a raw MAC-derived serial unless needed; a stable board alias is sufficient for public evidence.

**Stop before writing until the owner explicitly confirms that this exact board/port is allocated to TTS-FOUNDRY-002. Authorization from PR #23, #28, or another mission does not transfer.**

## 3. Flash and verify one engine at a time

Use the exact flash tuple and settings in the schema-2 target receipt. Preserve the pre-existing application when practical and authorized. Do not write eFuses, security state, or unrelated partitions.

After flashing, verify Windows enumerates the expected composite device:

- Unmodified MICROVOX source: VID 303A, PID 80B1, product TTS-01 MICROVOX; collides with SYN-01A. A rebuilt overlay candidate uses provisional PID 80C1 only when its exact-source receipt confirms it.
- Unmodified LPC-SPEAK source: VID 303A, PID 80B2, product TTS-02 LPC-SPEAK; collides with SYN-01B. A rebuilt overlay candidate uses provisional PID 80C2 only when its exact-source receipt confirms it.
- UAC2 capture: stereo PCM16, 48 kHz.
- CDC control interface present and mapped to the newly identified candidate board.

Record the actual command, offsets, image hashes, port and post-flash enumeration. If the board does not re-enumerate as expected, stop and recover through the recorded ROM procedure rather than trying unrelated ports.

## 4. Control/lifecycle qualification

Use `tools/tts/tts_serial.py --timestamps --port COMx ...`. Protocol v2 emits an `ACK id=N ADMITTED` when a command enters the bounded command queue, followed by a matching terminal `OK id=N ...` or `ERR id=N ...` when processing completes.

Exercise at minimum:

- `SAY`, `PHON`, `RATE`, `PITCH`, `STRESS`, `VOICE`, `STATUS`, `HELP`.
- malformed/range-rejected commands and overlong input.
- five-command pressure against the four-entry command queue; preserve ordered `BUSY` evidence.
- repeated `SAY`/`CANCEL`/restart sequences under audio queue pressure.
- CDC close/reopen during an active utterance and with a partial command line.
- physical disconnect/reconnect while active.
- UAC alternate setting stop/start.
- suspend/resume where Windows/hardware permits it.

Lifecycle contract to verify:

- mount/unmount and CDC client replacement terminate the old control session, invalidate queued commands/responses/PCM and cancel the old utterance;
- suspend/resume and UAC alternate-setting stop/start pause/resume the utterance but invalidate pre-transition application PCM through a stream epoch;
- stale responses must never appear in a replacement CDC session;
- a delayed old-session cancel request must never cancel a newer utterance.

## 5. Cancellation timing and layer attribution

A successful `CANCEL` terminal response means the synthesis engine has been cancelled and old **application-queue** PCM has been invalidated. It does not claim that bytes already admitted to TinyUSB/the USB peripheral or already delivered to Windows were recalled.

Capture synchronized host timestamps and the UAC waveform. Report separately:

1. command send -> admission ACK;
2. command send -> terminal `OK ... CANCEL`;
3. terminal cancel acknowledgement -> last non-silent sample attributable to the cancelled utterance;
4. application-side `cancel_app_max_packets` from `STATUS`;
5. any host/driver buffer contribution inferred from repeated trials.

The current TinyUSB software IN FIFO is four 1 ms packets deep, but that is an architectural bound on software FIFO capacity, **not** a measured physical cancellation-to-silence result. The physical result must come from the captured endpoint.

## 6. Audio, telemetry and endurance

Capture original, unprocessed WAV from the actual UAC2 endpoint. The Windows capture tooling from PR #28 may be used from an isolated worktree as a measurement utility; do not merge or overwrite that branch merely to run the tool.

For each engine retain:

- first-audio latency from command/admission/completion timestamps to captured onset;
- packet continuity/discontinuity evidence;
- `underflows`, `fifo_short`, `stale_audio`, `audio_push_fail`;
- render call count, total/max microseconds, histogram buckets and `render_over_1ms`;
- heap free/largest block and both task stack high-water marks;
- clipping count;
- repeated phrase/cancel/restart results;
- disconnect/reconnect and suspend/resume results;
- at least 30 minutes of sustained corpus cycling where conditions permit.

Do not call a recording a continuity pass merely because a WAV file exists. Preserve failed/inconclusive runs and distinguish firmware counters, host API flags, sample-position evidence and content-level silence.

## 7. Comparative phonetic campaign

Use `tools/tts/comparative_corpus.json` for both engines. Hosted qualification also emits planner JSON independently of waveform synthesis. Preserve those plans and compare them to the physical listening corpus.

Retain original UAC-captured WAVs for ordinary sentences, consonant/vowel/diphthong contrasts, numbers, punctuation/question intonation, explicit phoneme sequences, long phrases and musical vocalisations. Record pronunciation defects against the planner output before attributing them to either waveform engine.

Any automated transcription score is only an automated proxy. Human intelligibility/naturalness/preference observations must be reported separately and must identify the listener/test conditions.

## 8. Closure

Publish exact-head CI links, firmware provenance, flash receipts, original WAVs/hashes, latency/continuity/telemetry tables, listening notes, remaining limitations and the final installed firmware on the authorized board. Keep PR #30 Draft/HOLD. Do not merge or mark Ready solely because hosted CI passes.
