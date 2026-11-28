# Owner evaluation — USB-FX-POPULATION-001

**Windows 11 · one identified ESP32-S3 SuperMini at a time · Draft/HOLD**

The delivery contains six independent effects, native/offline audition WAVs, source, target images and qualification receipts. **Every physical USB, Windows streaming, target deadline, latency and recovery gate in this mission remains NOT-RUN.** The WAVs are computer renders, not recordings from a board.

Start with the offline collection. Physical installation and tests belong to a later owner-authorized session, after the USB-UAC-001R / [PR #23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) operator releases the intended board and confirms its current state. This guide does not reserve, open, flash or reset either active board. Preserve the population's Draft/HOLD disposition through that evaluation.

## Audition the delivery first

Extract the complete delivery ZIP, then open its `index.html` locally in the browser. Keep the directory structure intact so that its audio players and evidence links resolve. Compare the common dry source with each effect's three presets at unchanged playback volume. Begin with low monitoring volume; preset levels differ by design.

The common source contains eight seconds of stereo plucks, bass, noise and bell-like tones, followed by eight seconds of silence to expose tails. It is original deterministic synthesis. The package also includes left/right impulses, stereo sines, a stereo sweep and silence. Audition source and processed WAVs without connecting a development board.

| Delivery location | Purpose |
|---|---|
| `index.html` | Consolidated dry/preset audition page and specimen links. |
| `delivery.json` | Exact source commit, build identities, per-specimen application hash and gate states. |
| `SHA256SUMS` | Checksums for the extracted delivery files at their delivered relative paths. |
| `audio/` | Dry source, impulses, sine, sweep and silence. |
| `FX-05/` through `FX-10/` | Preset WAVs, numerical/study receipts and host timing evidence for each effect. |
| `specimens/fx/FX-nn-*/` | The independently buildable specimen, controls/presets README and source license, at its original repository path. |
| `FX-nn/firmware/` | Application binary, ELF/map, bootloader/partition images, `flash_args`, `flasher_args.json`, checksums and target/linkage audits. |
| `qualification/` | Native/compiler/sanitizer receipts from the qualified source. |
| `source-manifest.json` | Exact source identity and hashes, verified by reproduction tools even without Git metadata. |
| `tools/fx_population/control.py` | Optional preset/bypass/reset/status tool. Ordinary audio does not require it. |

On Windows, `Get-FileHash -Algorithm SHA256 <path>` can check a chosen file against the delivery manifest/checksum line. Use the top-level `SHA256SUMS` for the complete extracted layout. Keep the archive's separate `.zip.sha256` value with the archive. A matching checksum establishes file identity, not hardware compatibility or audio acceptance.

## Identify the selected board and effect

For a later physical session, record the positively identified board, native USB connector, cable/host port, current firmware/backup and the exact application hash selected from `delivery.json`. Use the transport mission's **current** backup and recovery procedure. Its earlier COM-port numbers are historical observations, not an allowlist for this population.

These are the firmware's development USB identities. The vendor ID is **`0x303A`**; each specimen has a different product ID and product string. Its serial consists of the shown prefix plus twelve uppercase hexadecimal characters derived from that board's MAC. No radio is initialized to obtain the identity.

| Specimen | USB product string | PID | Serial pattern | Normal startup sound |
|---|---|---|---|---|
| FX-05 | `FX-05 Stereo Feedback Delay` | `0x80F5` | `FX05-XXXXXXXXXXXX` | Stereo echo. |
| FX-06 | `FX-06 Orbit Modulation` | `0x80F6` | `FX06-XXXXXXXXXXXX` | Orbit chorus. |
| FX-07 | `FX-07 ADAA Saturator` | `0x80F7` | `FX07-XXXXXXXXXXXX` | Warm oxide saturation. |
| FX-08 | `FX-08 Resonant Filter` | `0x80F8` | `FX08-XXXXXXXXXXXX` | Velvet wah. |
| FX-09 | `FX-09 FDN Reverb` | `0x80F9` | `FX09-XXXXXXXXXXXX` | Short room (`short-room`). |
| FX-10 | `FX-10 Granular Cloud` | `0x80FA` | `FX10-XXXXXXXXXXXX` | Pitch cloud (`pitch-cloud`). |

The `X` characters above are placeholders, never device-selection values. Confirm product, VID/PID and exact serial, not merely the first device called “USB audio.” Windows may decorate or cache endpoint-friendly names, so record its actual render and capture endpoint identifiers as well. Two boards carrying the same effect must still have different serials. The optional controller rejects ambiguous matches and requires a specimen plus exact serial for an open/control operation.

The source identities are defined in `tools/fx_population/specimens.json` and each firmware's `usb_descriptors.c`. Device identity, descriptor compilation and actual Windows enumeration are separate evidence gates. If the observed product/profile differs from the expected image, stop that run and retain the mismatch rather than guessing another device.

## Route ordinary Windows audio through the effect

The intended route is **host playback → USB OUT → S3 DSP → USB IN → host capture**. The board has no analog input/output in this mission. A compatible ordinary audio application, or a player and recorder capable of selecting the respective devices, supplies and receives digital PCM. Monitoring can use an existing PC output; it is not required for recording a result.

Configure a **48,000 Hz, two-channel, signed PCM16** test session. Select the chosen FX specimen's playback endpoint for the source and its recording endpoint for the return. Start capture, then start playback, and allow startup priming before evaluating steady-state audio. Both stream interfaces must be active for this provisional duplex adapter to process queued playback. Record the actual API mode, format, host buffer/period settings and any software format conversions.

The endpoint names “Playback” and “Recording” are from the host perspective: USB **OUT** is computer-to-board; USB **IN** is board-to-computer. The firmware is fixed at 48 kHz stereo PCM16; a host application's different internal format is not evidence that the device itself accepted another USB format.

For listening, begin with preset 0 and restrained PC monitoring volume. Raise monitoring gradually after confirming the route. Keep the capture return out of the route feeding the FX playback endpoint unless deliberately testing an explicitly bounded host feedback setup; the normal evaluation is a one-pass route. Close unrelated applications using the same endpoints if they interfere with admission or capture.

For exact PCM tests, use a format-preserving route at unity gain, with software enhancements, resampling, spatial processing, automatic gain and mixing excluded or explicitly accounted for. Shared-mode output can transform samples before they reach the device. A particular application, WASAPI mode or DAW is qualified only when actually tested. Recognizing a UAC device does not establish ASIO support; no ASIO or specific DAW compatibility is claimed here.

### Optional controls and status

Every image starts with meaningful defaults. The Python utility is optional and carries only control/status; it does not transport or process the audio. Its supported operations are exactly `--preset 0|1|2`, `--bypass on|off`, `--reset`, read-only `--list`, and status when a selected device is opened without a control option.

From the repository root or extracted delivery root, this protocol self-test is safe to run offline. It returns before importing HID, enumerating or opening any device:

```powershell
python tools/fx_population/control.py --self-test
```

For the later authorized physical session, the optional HID tool uses `hidapi==0.14.0.post4`. A separate Python environment keeps this dependency isolated:

```powershell
py -m venv .venv-fx
& .\.venv-fx\Scripts\python.exe -m pip install -r tools/fx_population/control-requirements.txt
$fxPython = ".\.venv-fx\Scripts\python.exe"
& $fxPython tools/fx_population/control.py --list
```

Only after matching the selected board's observed identity, set the exact serial returned by the list operation. The following examples target FX-05; replace the specimen and serial together when evaluating another effect:

```powershell
$fxSerial = "REPLACE_WITH_THE_EXACT_OBSERVED_FX05_SERIAL"
& $fxPython tools/fx_population/control.py --specimen FX-05 --serial $fxSerial
& $fxPython tools/fx_population/control.py --specimen FX-05 --serial $fxSerial --preset 1
& $fxPython tools/fx_population/control.py --specimen FX-05 --serial $fxSerial --bypass on
& $fxPython tools/fx_population/control.py --specimen FX-05 --serial $fxSerial --bypass off
& $fxPython tools/fx_population/control.py --specimen FX-05 --serial $fxSerial --reset
```

`--reset` clears/reprimes the audio queue and resets the selected DSP state; it is a stream/DSP reset command, not a request to enter the ROM bootloader. Preset and bypass changes also clear queued audio and DSP history. Allow fresh priming afterward. They are not promised to be gapless automation or click-free switches; use silence or a host fade around a change. The firmware retains the selected preset in live state, not a claimed persistent user-preset store across power cycles.

Standard UAC **master volume and master mute** control both channels together. The adapter applies gain to returned PCM with a 480-frame gain ramp, nominally 10 ms at 48 kHz. Its unity code is 32768; the component's maximum volume callback value maps to exact unity. For an identity test, request device 0 dB/unity, unmute, let the ramp finish, and verify the actual route. A Windows slider label alone is not proof of bit preservation. Mute suppresses returned PCM while processing may continue; resetting the stream is the operation that clears the effect's tail. The descriptor does not advertise independent channel controls or a separate microphone gain control.

The status report contains `duplex_ready`, `primed`, `preset`, `bypass`, `muted`, queue occupancy/high-water and cumulative frame/error/reset counters. Capture `max_capture_callback_us` and `callback_deadline_misses` are on-device diagnostics when actually read from hardware; no values have been measured in this mission. They are not total CPU utilization, end-to-end latency or a complete USB continuity test. DSP/stream reset does not zero these cumulative counters, so retain before/after snapshots and compare deltas.

## Physical qualification plan

Use a short smoke test before any long run. Save the exact source WAV, captured WAV, endpoint configuration, control/status snapshots and application logs for every gate. Preserve failures and the window affected by startup/reset. Keep the entire physical column NOT-RUN until that test has actually executed.

| Gate | Suggested owner procedure after authorization | Acceptance evidence and boundary | Current state |
|---|---|---|---|
| Device identity and enumeration | Install the selected approved image, enumerate both ordinary UAC endpoints and optional HID, and compare VID/PID/product/serial. | Correct selected board/image; actual Windows endpoint records and admitted format. Compiled descriptors alone do not pass this gate. | NOT-RUN |
| First duplex audio | Capture a stereo-distinct low-level sine/pulse source with preset 0, then a short dry-demo passage. | Both channels present, correct orientation, intended effect audible/measurable, no unexplained noise; retain WAV and counters. | NOT-RUN |
| Exact bypass | Turn bypass on; use unity master gain, unmute and a format-preserving PCM16 route. Send stereo-distinct deterministic codes/markers. Align whole stereo frames once for fixed path delay. | Zero differing PCM samples over the declared steady-state window, no inserted/deleted frames or swaps. Report excluded startup prefix explicitly. A lossy/resampled host route makes this gate inconclusive, not a firmware pass. | NOT-RUN |
| All three presets | Reset before each capture and replay the same source, retaining enough silence for the effect's tail. | Compare to that preset's native reference with the physical capture alignment/route documented. Modulation/granular phase starts require deterministic reset and a known first input sample. No universal bit-exact wet-output claim. | NOT-RUN |
| Gain, mute, preset, bypass and DSP reset | Exercise each operation during silence and then an ordinary passage. | Master control affects both channels; mute suppresses output; reset/preset/bypass changes discard old queued/state audio and recover after reprime. Document any transition discontinuity separately from steady-state defects. | NOT-RUN |
| Continuous duplex soak | Begin with at least 30 continuous minutes at one supported host period, then extend successful candidates to 60 minutes or longer. Keep the stream running, rather than resetting between short clips. | Source/capture continuity analysis, before/after counters, duration and actual period. In a defined steady-state window aim for no unexplained underflow/drop/invalid-byte/deadline deltas; retain every observed failure. | NOT-RUN |
| Latency and variation | In bypass, capture repeated known markers and use an explicit host timestamp/alignment method across at least 100 events. | State the timebase and method; report sample/frame delays and p50/p95/p99/max. Include host buffers in the route measurement. Measure each effect's intentional delay separately. | NOT-RUN |
| Relative drift | Compare known markers near the beginning and end of a long bypass capture and inspect frame counts using matched observation windows. | Save raw marker positions/timestamps. Report relative lag change; any ppm calculation must name its reference/timebase. Shared-mode resampling can hide device-clock behavior, so label that limitation. | NOT-RUN |
| Start/stop and stream lifecycle | Try capture-first, playback-first, stopping either side, and reopening both; use about 20 repetitions per ordering once the initial route is stable. | No old queued audio after restart, no stuck endpoint, and predictable silence/priming. Expected control/reset counter changes are not unexplained transport failures. | NOT-RUN |
| Reconnect and suspend/resume | In the later physical session, perform controlled disconnect/reconnect and Windows sleep/resume cycles on the selected board only; record each event. | Device returns with the correct identity, fresh stream state and usable endpoints. Record host recovery steps; do not infer automatic recovery from a build. | NOT-RUN |
| Overload and buffer margin | After the baseline passes, vary only supported host periods and ordinary host load, then exercise each preset. | Record actual accepted periods, capture discontinuities, queue high-water, dropped/underflow frames and callback tails. Reopen/reset should recover cleanly after an induced overload. No target throughput is inferred from native benchmark nanoseconds. | NOT-RUN |
| Restore/recovery | Reinstall the previously approved image or restore the verified pre-test backup using the selected board's established workflow. | Exact restored image/backup hash, observed boot identity and successful return to its prior use. | NOT-RUN |

The adapter's queue is bounded at 2048 stereo frames. A high-water value at that limit is queue pressure, not additional capacity. Overflow drops newly arriving complete frames; underflow supplies zero input for missing frames, so an effect's existing tail may still be audible. Both conditions must be detected in the counters and captured stream. Queue depth, 48-frame inner processing chunks and a 10 ms component task interval are configuration values, not a measured end-to-end latency.

For a relative-drift calculation, one possible declared method is `1e6 * (lag_end_frames - lag_start_frames) / (48000 * elapsed_seconds)`. This reports drift relative to the chosen host capture/timebase only when the marker pairing and elapsed interval are valid. Do not derive clock ppm from unmatched cumulative playback/capture counters: capture can include startup silence, and counters may have different active observation windows. Record counter deltas with unsigned wrap handling for sufficiently long runs.

The current HID report provides neither total CPU utilization nor live heap/largest-block values. Leave those fields unmeasured unless a later approved instrumentation method actually records them. Such instrumentation must preserve the no-extra-wiring objective; UART logging that would require physical connections is not a prerequisite for this digital USB evaluation.

## Installation, restoration and ROM recovery

The delivery is a reviewable artifact, not an automatic installer. Before the later physical session, preserve the currently installed board image using the transport operator's approved backup procedure and record its SHA-256, flash size and board identity. The two active boards may have changed since PR #23's initial inventory; inspect their **current** state and allocation.

For the selected effect, keep the application binary, bootloader, partition table, `flash_args` and `flasher_args.json` from the **same** source/build together. The package places bootloader and partition images at the relative paths expected by those generated arguments. Inspect the supplied offset/file mapping rather than mixing files or copying offsets from another specimen. An application-only update requires a known compatible existing bootloader and partition layout; blank or incompatible flash needs the complete approved image set. Confirm the intended persistent writes as part of that later installation session.

Use the matching pinned ESP-IDF/esptool environment and the established owner-operated flashing procedure, with a freshly identified port/device and the supplied arguments. The included source projects also expose `firmware/build.cmd` and `firmware/build.sh`; building does not flash. Do not reuse PR #23's old COM allowlists or an unrelated project's installer. Keep the pre-test full-flash backup available until the restored image is verified. No new eFuse/security setting, custom audio driver or physical wiring is needed by these effects.

If an evaluated image prevents normal USB audio enumeration, the recovery path is the chip's existing ROM download mode and the verified prior software image. The exact SuperMini board revision's documentation must confirm its button labels/connections. For a board whose documented **BOOT** button controls GPIO0 and **RESET/EN** resets the chip, Espressif's ESP32-S3 instructions describe holding BOOT across a reset and then releasing BOOT to enter download mode. Identify the resulting USB/serial connection afresh; the running FX product need not remain visible in ROM mode. Restore only the known board backup or previously approved image using its verified layout. If the board's controls are undocumented or differ, retain that recovery gate as blocked; do not improvise pin shorts, wiring or eFuse changes.

Primary recovery references, consulted for this guide on 28 November 2026:

- [ESP-IDF 5.5.6 — Establish Serial Connection with ESP32-S3](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/get-started/establish-serial-connection.html), especially its native-USB download-mode instructions.
- [Espressif esptool — ESP32-S3 boot-mode selection](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html), including GPIO0 and board-specific manual boot requirements.

These are chip/SDK instructions, not a claim that every board sold as “S3 SuperMini” has the same buttons, flash, PSRAM or recovery layout. The mission did not execute any of these physical operations.

## Fill-in physical receipt

Save a fresh JSON receipt per board/image/run. This template is deliberately **not** a measurement. Populate exact image/source values from the delivery, then replace only gates that were actually executed. Leave missing timing or capture data as `null`, not zero.

```json
{
  "schema": "usb-fx-owner-physical-evaluation-v1",
  "record_type": "TEMPLATE_NOT_MEASUREMENT",
  "disposition": "DRAFT/HOLD",
  "specimen": "FX-05",
  "source_commit": "COPY_FROM_DELIVERY_JSON",
  "application_sha256": "COPY_FROM_DELIVERY_JSON",
  "owner_authorized_session": null,
  "operator": null,
  "started_at": null,
  "board_revision": null,
  "observed_usb_product": null,
  "observed_vid_pid": null,
  "observed_serial": null,
  "backup_sha256": null,
  "windows_version": null,
  "host_audio_application_and_version": null,
  "host_api_mode": null,
  "render_endpoint_id": null,
  "capture_endpoint_id": null,
  "requested_format": {"rate_hz": 48000, "channels": 2, "pcm_bits": 16},
  "actual_admitted_format": null,
  "actual_render_period_frames": null,
  "actual_capture_period_frames": null,
  "preset": 0,
  "master_gain_setting": null,
  "host_processing_or_resampling": null,
  "steady_state_window": null,
  "status_before": null,
  "status_after": null,
  "counter_deltas": null,
  "physical_gates": {
    "identity_and_enumeration": "NOT-RUN",
    "duplex_streaming": "NOT-RUN",
    "exact_bypass": "NOT-RUN",
    "preset_audition_and_capture": "NOT-RUN",
    "gain_mute_controls": "NOT-RUN",
    "continuity_soak": "NOT-RUN",
    "latency": "NOT-RUN",
    "relative_drift": "NOT-RUN",
    "start_stop_restart": "NOT-RUN",
    "reconnect_suspend_resume": "NOT-RUN",
    "overload_recovery": "NOT-RUN",
    "restore_and_rom_recovery": "NOT-RUN"
  },
  "duration_seconds": null,
  "bypass_mismatched_samples": null,
  "inserted_or_deleted_frames": null,
  "latency_ms": {"p50": null, "p95": null, "p99": null, "maximum": null},
  "relative_drift_ppm": null,
  "target_cpu_utilization_percent": null,
  "free_heap_bytes": null,
  "largest_free_block_bytes": null,
  "source_wav_sha256": null,
  "capture_wav_sha256": null,
  "evidence_files": [],
  "failures_or_limitations": []
}
```

A passed physical gate applies to the recorded board, binary, host route, workload and duration. It does not silently qualify the other five effects, another host format or a different firmware revision. Return the receipts and captures for review while retaining Draft/HOLD.
