# Subsequent owner physical evaluation

**NOT-RUN in USB-SYNTH-POPULATION-001.** This is a future procedure, not authority to use either board currently allocated to USB-UAC-001R. The implementation session did not flash, reset, enumerate, inspect or otherwise access those boards.

## Freeze and identify

Use an exact application source and its matching `receipt.json`, firmware hashes and dependency lock from [QUALIFICATION.md](QUALIFICATION.md). First evaluate one selected SuperMini after its current transport mission releases it. Record the board revision, native USB connector, flash size, available RAM/PSRAM, Windows build, USB controller/hub and chosen USB identity. Preserve the current firmware and its existing recovery procedure. Do not substitute a different specimen or a MIDI binary when documenting UAC-only results.

The packaged files use a normal 4 MiB ESP32-S3 layout: bootloader at `0x0`, partition table at `0x8000`, application at `0x10000`; verify the exact package's `flasher_args.json`. Writing a bootloader or partition table is a firmware installation operation and is not performed automatically. Choose the board explicitly; no broad COM-port scan/automatic selection is included. No eFuse, security, driver or wiring change is needed by the design. Installation and recovery must remain owner-controlled.

## First capture

Begin with a UAC-only binary. In Windows, inspect the new device's actual descriptors and driver, then its recording endpoint. Expected profile: two channels, 48,000 Hz, 16 bits, one recording stream. The current specimens intentionally expose no playback audio endpoint. The experimental vendor/product identities are listed in `tools/synth/population.json`; do not mistake the stock Serial/JTAG recovery identity for the UAC application.

Use an ordinary audio recording application in a mode that preserves stereo and fixed 48 kHz PCM16. Disable enhancement/automatic gain and document any shared-mode conversion. Start with monitor volume low. Start capture; the default demo cycles through its patches at 24-second intervals. Record at least one complete cycle, save the original WAV without normalization and retain application/format settings. Distinguish host resampling or format conversion from device PCM. Capture startup silence separately from steady-state continuity.

The pinned stack can schedule initial **zero-length IN transfers (ZLPs)** before
the sole audio ISR writer has supplied its first full 192-byte packet. ZLPs are
not full packets of zero PCM. Record host admission and startup behavior; where
an approved USB trace is available, retain the initial transfer lengths and
time to the first full packet. Acceptance of this startup sequence is NOT-RUN
until actually observed; steady-state packet-size arithmetic does not prove it.

For a reproducible UAC-only single-preset comparison, set
`CONFIG_SYNTH_DEFAULT_PRESET` to the desired zero-based patch index in that
specimen's `firmware/sdkconfig.defaults`, then run its build script. The scripts
run `set-target` before building, so make the override in the defaults input
rather than relying on a previous generated `build/uac/sdkconfig` edit. Record
the changed configuration, source identity and new binary hashes. The resulting
firmware starts with that preset and still cycles after 24 seconds; capture the
first patch window after aligning startup. Alternatively, after the MIDI profile
is separately admitted, send Program Change then CC119=0 for a repeating
single-preset demo. Send expression controls after CC119, because demo reset
restores the engine's default controls.

Native renders and target libm/FPU output may differ in rounding. The USB adapter
also adds startup silence, master-gain smoothing and four-millisecond transition
fades that are absent from the raw engine WAVs. Bit equality across architectures
or across these different signal paths is not assumed. Compare tuning, levels,
envelopes, musical event ordering and continuity under stated tolerance and
alignment.

## Stream lifecycle and controls

Exercise repeated open/close, USB unplug/replug, suspend/resume, master mute/volume, and beginning capture after the device has been idle. Run at least twenty repetitions per selected lifecycle case. Check that restart does not replay stale PCM, leave stuck voices or leak old events into the new epoch. A silent fault is a failure, even if the device remains enumerated.

Expected policy: every capture start/reopen and resume of an active stream
restarts the selected preset's demo and 24-second cycling. The previous live,
single-preset or panic state does not persist across that lifecycle boundary.
The first new Note On hands over to live mode again. During an unchanged stream,
panic must not spontaneously restart the demo; CC119 or the next lifecycle
restart can enable it. Fresh Note On events after panic remain playable in live
mode. Include these distinctions when deciding whether a restart is correct.

The MIDI profile is a separate gate: verify both the recording endpoint and the
host MIDI output port that sends events to this board, without replacing the
standard driver. Use cable 0/channel 1. The descriptor has both MIDI directions,
but this firmware receives note/control events and does not emit a MIDI
performance. Test velocity-zero Note Off, sustain, rapid retriggers, dense
chords, Program Change followed immediately by Note On, demo/live handovers,
panic during a fade, malformed/excess messages where tooling permits, and
disconnect during held notes. On this transport, CC120 and CC123 both request
panic; this takes precedence over an engine's standalone CC123 release behavior.
Check audible/captured transition steps and response timing. MIDI is asynchronous
to the capture sample clock; no sample-exact host timing is promised.

## Capacity and continuity

First run the default demos through UAC-only capture. Manual chords, note bursts
and controller sweeps below require the independently admitted MIDI profile;
UAC-only firmware has no live note/control input. A separately built fixed
workload would be another explicitly identified configuration, not an existing
UAC control mechanism.

For each playable engine, run the most demanding patch, dense held notes and a
burst of simultaneous note creation. Explore 1, 2, 4 and the configured maximum
voices; record actual active counts rather than submitted note count. For Modal
Glass, CC70 values 0, 43 and 127 request 4, 8 and 16 modes on subsequent
excitations. High-frequency modes are omitted above the engine's 18 kHz guard,
so retain pitch/material and actual admitted mode count. PM tests should include
feedback; the libm/table alternatives require separately rebuilt and identified
firmware. String tests should include its lowest supported MIDI note 24 and
repeated six-note excitation. Seed Choir should include CC17=127 density and
long held grains; send its density control after restarting the demo.

At the configured 240 MHz and 48 kHz, a 48-frame producer block represents 1 ms or 240,000 nominal cycles. That arithmetic does not reserve a measured budget. Measure full producer work including note setup, conversion, queue operations, USB interference and scheduling. Retain raw distributions, maximum excursions, render/event/producer counters, heap/largest free block and stack watermarks when a separately approved observation path is available. Current counters are memory-resident; UART logs are not an assumed accessible control or telemetry interface on a bare single-port SuperMini.

Capture at least 30 minutes of the worst selected workload and report every attempted run. Measure missing/repeated sample patterns, startup/restart behavior, drift relative to the chosen host clock, audio interruptions and underflow/invalid-sample counters where available. A finite clean waveform or low average CPU alone does not certify sustained real-time operation. Do not fill missing physical measurements from native benchmarks.

## Evidence and disposition

Retain: exact source, application/bootloader/partition hashes, board/host/USB identities, raw descriptor dump, original WAVs, control/event sequence, test duration, observed counters, relevant traces, failure logs and the original recovery image kept private. Separate UAC-only and composite MIDI results; separate Windows shared/exclusive capture. Mark PASS, FAIL, INCONCLUSIVE or NOT-RUN per gate. Keep the previous owner-approved image available and use its documented recovery procedure if evaluation requires rollback.

Bring the evidence back to PR #26. Physical acceptance and mainline promotion are subsequent owner decisions; this mission ends at a computationally qualified Draft/HOLD candidate.
