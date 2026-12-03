# TRN-01 Windows UAC utility

This Windows-only CLI selects Windows audio endpoints by their `MMDevice` IDs and captures from the selected UAC recording endpoint. It does not use Windows system loopback capture. The vendor HID diagnostic/control interface is selected by its exact HID path when more than one matching interface is present.

## Pinned host dependencies

- .NET SDK `10.0.402` (`global.json`, roll-forward disabled)
- NAudio `3.3.0`
- HidSharp `2.6.4`

Build from this directory:

```powershell
dotnet restore --locked-mode
dotnet build -c Release --no-restore
dotnet run -c Release --no-build -- self-check
```

`packages.lock.json` records resolved transitive package versions. `self-check` is offline and does not enumerate devices or open HID/audio hardware.

## Commands

```powershell
dotnet run -c Release -- list
dotnet run -c Release -- probe
dotnet run -c Release -- self-check
dotnet run -c Release -- status --hid-id '<exact HID path from private list output>'
dotnet run -c Release -- control --action mode --value identity --hid-id '<exact HID path from private list output>'
dotnet run -c Release -- run --render-id '<render MMDevice ID>' --capture-id '<capture MMDevice ID>' --mode shared --buffer-ms 40 --seconds 8
dotnet run -c Release -- stress --render-id '<render MMDevice ID>' --capture-id '<capture MMDevice ID>' --mode exclusive --buffer-ms 20 --seconds 120
```

`list` is the private selection aid. Its endpoint IDs, names and HID path can identify devices on this PC; do not attach or publish its output. The persisted `probe`, `status`, `control` and `run` results omit endpoint IDs, endpoint names, HID paths, serials and PnP container GUIDs. `list` keeps the exact strings needed for `--render-id`, `--capture-id` and `--hid-id`; `selectionIndex` and flow let you correlate `probe` format records with the private list.

`probe` asks WASAPI about stereo PCM16/48 kHz support in shared and exclusive modes and reports the Windows mix format. `sharedExact` is `IsFormatSupported` returning exact support; a closest-format result is reported separately. Shared exact support does not establish native hardware format or remove Windows Audio Engine mixing and conversion. Exclusive exact support is a stronger endpoint-format check, but still does not prove physical USB transport behavior.

## Outcomes and exit codes

Qualification and control JSON includes an explicit `outcome`:

| Outcome | Meaning | Exit code |
|---|---|---:|
| `PASS` | All applicable checks passed. | 0 |
| `FAIL` | An applicable exactness, continuity, state or acknowledgement check failed. | 3 |
| `INCONCLUSIVE` | The stream ran, but the requested exact comparison or device association could not be established. | 4 |
| `NOT-RUN` | The requested check did not start or complete, including missing fresh control status. | 4 |

Invalid command syntax returns 2. Other setup/runtime errors return 1 and are reported as `NOT-RUN` on stderr with error type/HRESULT, without echoing device IDs or HID paths. The utility does not convert an error or an absent diagnostic acknowledgement into `PASS`.

## HID v2 control and freshness

The tool accepts exactly a 48-byte status payload, optionally preceded by report ID `2`. It requires status version `2` at payload byte 37 and validates the control-state ranges. The layout is playback/capture/generated/underflow/dropped/invalid/stale `u32` counters at offsets 0–27; ring minimum/maximum `u16` at 28/30; mode, route, gain, mute, USB flags and version bytes at 32–37; command/applied/status/lifecycle `u16` sequences at 38/40/42/44; and current ring depth at 46.

The host writes report ID `1` followed by eight payload bytes: command, value, nonzero little-endian sequence, then four reserved zero bytes. A command succeeds only after a status report has a forward-advanced status sequence and both command and applied sequences equal the command sequence. The utility also confirms that mode, route, gain or mute reflects the requested value. `status` waits for a newer status sequence instead of treating a queued report as fresh. Firmware status is expected every 100 ms.

The opt-in `perf --hid-id <path>` command reads HID Feature report `3` from a firmware built with `build.cmd perf`. It reports capture callback count/frames, maximum PCM-processing elapsed cycles, deadline misses, observed core mask, and service-budget histogram. The eight bins are `<=100`, `<=250`, `<=500`, `<=750`, `<=1000`, `<=1500`, `<=2000`, and `>2000` permille of each callback's nominal block deadline. Firmware rounds utilization up to the next whole permille, so any over-deadline measurement is placed above `<=1000` rather than appearing on time due to truncation. P50/P95/P99 values are reported as histogram upper bounds, not exact quantiles. PCM-processing cycles run from callback entry to processing completion and include time preempted by interrupts or higher-priority tasks; they are not CPU cycles attributable exclusively to the callback and are not CPU utilization. A separate callback-to-metrics-lock-entry observation includes lock acquisition delay and preemption but ends before counter/histogram updates. The reported budget is therefore a lower-bound service estimate, not a full measurement of telemetry overhead or callback return. The profile pins the microphone callback task to core 1. Cross-core samples and any saturated cumulative counters or measurement fields make the result `INCONCLUSIVE`; histogram percentiles are omitted if cumulative counters saturated. Metrics are reset by the ordinary HID counter-reset command. This does not measure callback interarrival jitter, host WASAPI servicing, or confirmed on-wire USB delivery. `perf` is NOT-RUN on firmware that does not advertise Feature report 3.

`run` selects `--device-mode identity|waveshaper|delay`, identity channel routing, unity gain and unmuted state, then resets counters. Every command requires its own fresh acknowledgement before streaming starts. Identity compares against the unchanged PCM source; the waveshaper and delay modes compare against independent host-side integer references. It compares the selected render, capture and HID PnP `ContainerId` values. The report stores only `TRUE`, `FALSE` or `UNKNOWN` comparisons. A known mismatch is `NOT-RUN`; missing PnP properties remain `UNKNOWN` and make a completed audio run at best `INCONCLUSIVE`. Container equality is useful association evidence, but does not prove a common USB parent chain or on-wire topology.

The `capture` command selects the UAC recording endpoint and matching HID control, switches the device to its deterministic noise generator or six-note synth, and records event-driven exclusive WASAPI PCM. It retains raw PCM, WAVE, callback positions and a machine-readable receipt with channel levels and, for the synth, per-channel zero-crossing frequency estimates. This diagnostic command uses HID only to select a generator mode; ordinary UAC playback/capture does not depend on it.

Shared capture uses NAudio's event-driven `WasapiRecorder`. Exclusive capture uses the public NAudio `AudioClient` capture API in a small event-driven loop: NAudio 3.3.0's `WasapiRecorder` passes zero periodicity when it requests exclusive event capture, while Windows requires the event stream's periodicity to equal its nonzero buffer duration. The direct path also retries `AUDCLNT_E_BUFFER_SIZE_NOT_ALIGNED` using a fresh client and the aligned frame count. It waits for `IAudioClient::Start` to succeed before playback begins, records that host QPC, drains queued packets after stop is requested, and counts event waits that exceed three buffer periods. See [Microsoft `IAudioClient::Initialize`](https://learn.microsoft.com/windows/win32/api/audioclient/nf-audioclient-initialize) and the pinned [NAudio 3.3.0 recorder source](https://raw.githubusercontent.com/naudio/NAudio/v3.3.0/src/NAudio.Wasapi/WasapiRecorder.cs).

The exclusive direct path is serviced on one dedicated MTA thread: that thread creates and initializes `IAudioClient`, starts the stream, obtains and releases every capture buffer, then stops and disposes the client. It drains with `GetBuffer` until the returned frame count is zero; it does not call `GetNextPacketSize`, which Microsoft documents as shared-mode only. A zero-frame result marks the end of the current drain pass; it is not an empty audio packet, `AUDCLNT_E_BUFFER_ERROR` is counted and waits for the next event, and device/resource invalidation remains a capture failure. The silent-packet buffer, recording buffers and packet metadata list are preallocated; the in-lease handler does bounded in-memory copies and position accounting without taking a cross-thread lock or writing files. The receipt records the requested and negotiated exclusive capture buffer (in frames and milliseconds), buffer-alignment retries, MMCSS registration, event wait and loop-return timing, event timeouts, zero-frame drain-end and recoverable-error counts, host packet service-time and QPC interarrival histograms, maximum observed times and host service deadline misses. Event wait elapsed time includes OS wake/scheduling delay but is not a USB timestamp; event-loop return intervals also include packet-drain work. The optional `--capture-mmcss-priority default|normal|high|critical` sets the MMCSS relative priority for the capture thread only; omission preserves the default. The receipt records whether Windows accepted the requested value. This switch does not change Windows system audio settings. Histogram percentile fields are upper bounds through 320 ms; `-1` means the measurement exceeded the largest bucket. `over10msSamples` sums every bucket strictly above 10 ms instead of counting only histogram overflow. These are host-service metrics, not firmware callback timing or confirmed USB bus delivery. See Microsoft's [`GetNextPacketSize`](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudiocaptureclient-getnextpacketsize), [`GetBuffer`](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudiocaptureclient-getbuffer) and [`ReleaseBuffer`](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudiocaptureclient-releasebuffer) contracts.

For callback-count anomalies, the exclusive receipt also retains a fixed nine-record window for `WaitOne` indices 9,996–10,004. Each record includes the wait duration, interval from the previous wait return, host-thread time from the previous packet-drain end to this wait start, current wait-return-to-drain-end duration, packets serviced during that drain pass, and the last serviced WASAPI device position/frame count. It adds no per-event collection growth. These are host-side scheduling measurements; correlate device positions with capture-block metadata, not with assumed USB frame times.

The diagnostic HID path is optional to ordinary USB Audio Class operation. It is used only by these qualification/control commands.

## Run artifacts and evaluation

`run` saves `playback-source.wav`, bit-identical `playback-source.raw`, `recording-capture.wav` when the negotiated format can be represented honestly as PCM or IEEE float WAVE, `recording-capture.raw` containing every callback byte, `capture-blocks.json`, and `result.json`. If the capture format cannot be represented by this WAV writer, the raw capture is retained and the receipt names the missing WAV. The callback metadata records raw byte and aligned-frame offsets, WASAPI device positions, packet QPC positions, callback lengths, numeric and symbolic `AudioClientBufferFlags`, and unaligned trailing-byte counts. The source WAV, source PCM and raw capture are SHA-256 hashed in the full receipt. Console output is a short run summary; per-report HID samples and full block data remain in the files.

Playback runs for `--seconds` plus a configurable `--render-tail-ms` guard (default 100 ms, range 0–2000 ms). The compared source interval remains exactly the requested duration after its 500 ms zero pre-roll. The guard keeps WASAPI rendering beyond the last compared frame so stopping the player cannot flush that frame from the endpoint queue; both the guard and total host playback duration are recorded in `result.json`.

Cumulative firmware counter deltas are sampled through HID while the stream runs. The receipt separates pre-playback, an interval crossing playback start, startup (first 500 ms), an interval crossing the startup boundary, steady playback, the interval crossing the host's playback-stop call, and post-playback callbacks. HID samples use host receive QPC times, arrive about every 100 ms, and are attribution buckets rather than firmware event timestamps. The split is complete only when status sequence increments are continuous, QPC times increase, no interval exceeds 500 ms, and samples cover steady playback and post-stop. Unattributed cumulative counters make an otherwise clean run `INCONCLUSIVE`; they do not become a `FAIL` solely because setup or stop-edge counts are nonzero. Nonzero steady-state underflow, stale, dropped or malformed-frame deltas fail the run.

Exact comparison is admitted only when both negotiated streams are stereo PCM16 at 48 kHz with four-byte block alignment. Otherwise the run is `INCONCLUSIVE` for exact PCM identity. For valid formats, the tool searches the first ten capture seconds for a deterministic independent-channel PCM pattern, requires absolute correlation of at least 0.7 to establish one initial source-to-device-position anchor, and compares every subsequent sample against that fixed one-to-one mapping with zero tolerance. It never independently re-aligns later callbacks: that could conceal a missing or duplicated source frame. WASAPI device-position gaps remain explicit and are excluded from sample comparison while still preventing `PASS`. A complete comparison requires every active source frame after the 500 ms warm-up; even one missing tail frame fails the requested duration. After playback stops, capture remains active for `max(100 ms, requested WASAPI buffer duration)` to drain queued host/device data. An exclusive event-wait timeout without a packet-position discontinuity or PCM error makes the result `INCONCLUSIVE`, not `FAIL`; the timeout count and exact captures remain available for diagnosis. `Silent` flags are counted and retained; the expected-signal comparison determines whether silence is an integrity failure.

Capture device-position gaps and overlaps are calculated from consecutive callback positions and aligned frame counts. They are reported as Windows capture-position evidence, not asserted to be USB packet-loss counts. `AudioClientBufferFlags` and packet positions are retained per callback so a later review can distinguish callback-level events from sample mismatches.

The relative clock estimate correlates one 512-frame window per second and searches near the preceding offset advanced by 48,000 frames. It measures relative sample-position drift across the Windows render/capture path; it does not identify either oscillator or isolate USB feedback behavior.

The optional latency value is explicitly a **host-side estimate**, computed from a capture packet QPC timestamp and a linear interpolation between host-poll timestamps around WASAPI playback audio-clock positions. Those render timestamps are sampled after `GetPosition` calls, not hardware presentation timestamps. Windows, driver, audio-engine, endpoint and host buffering contribute uncertainty. The value is not USB frame timing, firmware-only latency, or a calibrated analog/electrical roundtrip measurement. Requested WASAPI buffer duration is not itself measured latency.

Run duration is bounded at 300 seconds because the utility retains source and capture data in memory. `stress` defaults to 120 seconds. Shared and exclusive modes are independent trials; Windows may mix, resample, or otherwise process shared-mode audio. Raw shared capture (`--raw-capture true`) requests Windows raw signal-processing mode and is useful for an exact transport comparison; it does not claim the default shared path is unprocessed. No native ASIO driver or ASIO compatibility is claimed.

## Offline negative checks

`self-check` requires the deterministic pattern and exact loopback oracle to pass, then proves that these synthetic cases are rejected: altered PCM, stereo channel swap, capture shorter than the correlation window, insufficient aligned duration, an incomplete active-signal tail, a partial stereo frame, inserted/dropped/duplicated frames after the initial alignment window, silence, stale status sequence, unapplied command sequence, unavailable acknowledgement, selecting a capture endpoint for the render direction, malformed HID status length, and unsupported HID status version. It also verifies device-position alignment with a synthetic capture gap, rejection of a hidden source-frame drop when positions remain continuous, sparse HID samples producing `INCOMPLETE` counter attribution, pre-playback/start-boundary/startup/steady/stop-boundary/post-playback attribution, HID status offsets with and without report ID `2`, acceptance of all firmware mode values 0–4, and rejection of unsupported mode 5. The exclusive WASAPI service check distinguishes a zero-frame drain end, a usable packet, an invalid negative frame count, a retryable `AUDCLNT_E_BUFFER_ERROR`, and fatal device invalidation. These checks exercise evaluator logic only; they do not claim device enumeration or hardware qualification. Control-oracle self-checks cover channel swap, left/right duplication, mono averaging, Q16.16 gain 50 and mute silence.

## Manual endpoint selection

Run `list`, identify the intended TRN-01 render and recording endpoints and the matching HID interface, then pass the exact local selector values to `run`. `list` output is machine-specific and private. Verify the selected capture endpoint is the interface's recording/microphone endpoint; this differs from the host's system loopback API. Retain `result.json`, `capture-blocks.json` and the WAV/raw files with the exact utility build and host configuration, while excluding private `list` output.
# TRN-01 Windows UAC utility addendum

`capture --signal noise` now compares the recorded output bit-for-bit with the firmware's deterministic stereo xorshift generator after a bounded startup alignment search. It records raw PCM, WAVE and every WASAPI callback, verifies that capture and HID functions share a PnP container, and requires a continuously polled HID status sample no older than 500 ms at capture stop. Firmware frame counters are compared with captured frames using a tolerance bounded by the configured endpoint buffer. Zero-frame callbacks remain in metadata but do not affect device-position continuity calculations; a native self-check separately proves that real gaps and overlaps are still detected. Status samples, QPC receive positions, freshness age and counter deltas are retained in the result receipt.

The 2026-11-28 physical capture-only trial returned 240,000 frames from the installed `mic-1ms` image. After 491 startup frames, all 239,509 compared frames (479,018 scalar values) matched the firmware PRNG reference exactly. The initial false-fail records are retained: one exposed zero-length callback position handling, and one exposed stale post-stop HID counter sampling.
