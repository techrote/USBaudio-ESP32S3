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

`run` sets identity mode, identity channel routing, unity gain and unmuted state, then resets counters. Each command requires its own fresh acknowledgement before streaming starts. It compares the selected render, capture and HID PnP `ContainerId` values. The report stores only `TRUE`, `FALSE` or `UNKNOWN` comparisons. A known mismatch is `NOT-RUN`; missing PnP properties remain `UNKNOWN` and make a completed audio run at best `INCONCLUSIVE`. Container equality is useful association evidence, but does not prove a common USB parent chain or on-wire topology.

The diagnostic HID path is optional to ordinary USB Audio Class operation. It is used only by these qualification/control commands.

## Run artifacts and evaluation

`run` saves `playback-source.wav`, bit-identical `playback-source.raw`, `recording-capture.wav` when the negotiated format can be represented honestly as PCM or IEEE float WAVE, `recording-capture.raw` containing every callback byte, `capture-blocks.json`, and `result.json`. If the capture format cannot be represented by this WAV writer, the raw capture is retained and the receipt names the missing WAV. The callback metadata records raw byte and aligned-frame offsets, WASAPI device positions, packet QPC positions, callback lengths, numeric and symbolic `AudioClientBufferFlags`, and unaligned trailing-byte counts. The source WAV, source PCM and raw capture are SHA-256 hashed in the receipt.

Cumulative firmware counter deltas are sampled through HID while the stream runs. The receipt separates the first 500 ms after the host's `Play` call, a boundary bucket for any 100 ms HID polling interval that crosses 500 ms, and the remaining steady-state interval. Each status sample carries a host receive time; these are diagnostic buckets with at most the polling interval's attribution uncertainty, not firmware event timestamps. Overall integrity still fails on any nonzero counter, so startup events remain visible and cannot be hidden by the steady-state split.

Exact comparison is admitted only when both negotiated streams are stereo PCM16 at 48 kHz with four-byte block alignment. Otherwise the run is `INCONCLUSIVE` for exact PCM identity. For valid formats, the tool searches the first ten capture seconds for a deterministic independent-channel PCM pattern, requires absolute correlation of at least 0.7 to align, and compares every aligned sample with zero tolerance. It also requires enough aligned frames for the requested duration. Truncated/short captures, any PCM mismatch, non-frame-aligned callback bytes, packet `DataDiscontinuity`/`TimestampError`, capture device-position gaps/overlaps, or nonzero firmware underflow/drop/invalid/stale counters prevent `PASS`. `Silent` flags are counted and retained; the expected-signal comparison determines whether silence is an integrity failure.

Capture device-position gaps and overlaps are calculated from consecutive callback positions and aligned frame counts. They are reported as Windows capture-position evidence, not asserted to be USB packet-loss counts. `AudioClientBufferFlags` and packet positions are retained per callback so a later review can distinguish callback-level events from sample mismatches.

The relative clock estimate correlates one 512-frame window per second and searches near the preceding offset advanced by 48,000 frames. It measures relative sample-position drift across the Windows render/capture path; it does not identify either oscillator or isolate USB feedback behavior.

The optional latency value is explicitly a **host-side estimate**, computed from a capture packet QPC timestamp and a linear interpolation between host-poll timestamps around WASAPI playback audio-clock positions. Those render timestamps are sampled after `GetPosition` calls, not hardware presentation timestamps. Windows, driver, audio-engine, endpoint and host buffering contribute uncertainty. The value is not USB frame timing, firmware-only latency, or a calibrated analog/electrical roundtrip measurement. Requested WASAPI buffer duration is not itself measured latency.

Run duration is bounded at 300 seconds because the utility retains source and capture data in memory. `stress` defaults to 120 seconds. Shared and exclusive modes are independent trials; Windows may mix, resample, or otherwise process shared-mode audio. No native ASIO driver or ASIO compatibility is claimed.

## Offline negative checks

`self-check` requires the deterministic pattern and exact loopback oracle to pass, then proves that these synthetic cases are rejected: altered PCM, stereo channel swap, capture shorter than the correlation window, insufficient aligned duration, a partial stereo frame, inserted/dropped/duplicated frames after the initial alignment window, silence, stale status sequence, unapplied command sequence, unavailable acknowledgement, selecting a capture endpoint for the render direction, malformed HID status length, and unsupported HID status version. It also verifies startup/boundary/steady counter-delta bucketing and HID status offsets with and without report ID `2`. These checks exercise evaluator logic only; they do not claim device enumeration or hardware qualification.

## Manual endpoint selection

Run `list`, identify the intended TRN-01 render and recording endpoints and the matching HID interface, then pass the exact local selector values to `run`. `list` output is machine-specific and private. Verify the selected capture endpoint is the interface's recording/microphone endpoint; this differs from the host's system loopback API. Retain `result.json`, `capture-blocks.json` and the WAV/raw files with the exact utility build and host configuration, while excluding private `list` output.
