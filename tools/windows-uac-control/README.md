# TRN-01 Windows UAC utility

This Windows-only CLI explicitly selects Windows audio endpoints by their `MMDevice` IDs. It uses the selected UAC recording endpoint for capture; it does not use system loopback capture. It also selects the TRN-01 vendor HID interface by its exact device path when more than one is present.

## Pinned host dependencies

- .NET SDK `10.0.402` (`global.json`, roll-forward disabled)
- NAudio `3.3.0`
- HidSharp `2.6.4`

Build with `dotnet restore --locked-mode` and `dotnet build -c Release` from this directory. The committed `packages.lock.json` records resolved transitive versions.

## Commands

```powershell
dotnet run -c Release -- list
dotnet run -c Release -- probe
dotnet run -c Release -- self-check
dotnet run -c Release -- status --hid-id '<exact HID path from list>'
dotnet run -c Release -- control --action mode --value identity --hid-id '<exact HID path from list>'
dotnet run -c Release -- run --render-id '<render MMDevice ID>' --capture-id '<capture MMDevice ID>' --mode shared --buffer-ms 40 --seconds 8
dotnet run -c Release -- stress --render-id '<render MMDevice ID>' --capture-id '<capture MMDevice ID>' --mode exclusive --buffer-ms 20 --seconds 120
```

`list` reports active render/capture endpoints and the TRN-01 HID path. `probe` asks WASAPI about stereo PCM16/48 kHz in shared and exclusive modes and records the Windows mix format. It distinguishes an exact shared-mode `IsFormatSupported` result from a closest-format response. An exact shared client format still does not establish native hardware format or absence of Windows Audio Engine mixing and processing. `self-check` validates the deterministic signal, PCM provider, coarse-to-fine alignment search, exact sample comparator and zero-drift oracle without opening hardware.

`run` saves the source pattern, device-return capture and JSON receipt. It arms digital identity mode, unity gain and unmuted routing, starts capture before playback, records WASAPI device/QPC positions, and aligns by a 512-frame stereo PCM correlation search over the first ten capture seconds. It accepts an alignment only at an absolute correlation of at least 0.7. It reports exact sample mismatch counts, Windows capture position gaps/overlaps and relative clock drift from one correlation window per second; each drift window searches up to 128 frames from the offset predicted by the prior window. The reported roundtrip estimate uses the WASAPI playback clock and capture packet QPC positions. It includes the Windows render and capture paths and firmware buffering; it is not USB frame time alone. It is not a substitute for inspecting the raw WAV files when Windows conversion, stream format mismatch or low correlation is present.

Run duration is bounded at 300 seconds because this initial implementation retains the source and capture in memory. `stress` defaults to 120 seconds. Repeat with explicit `--buffer-ms` and `--mode` values to find stable settings; requested WASAPI buffer duration is not itself a measured end-to-end latency.

The HID payload exposes mode (`generated`/`identity`), channel route, gain, mute, and counters. This vendor control path is independent from USB Audio Class. No ASIO driver or ASIO compatibility is claimed.

## Manual endpoint selection

Use `list`, then pass the exact render and capture IDs to `run`. Confirm the selected capture endpoint is the device's recording/microphone endpoint; this is separate from the host's system loopback API. Probe and run results should be retained with the exact host build, driver, mode and buffer setting. Shared and exclusive modes are independent trials; Windows may apply mixing or conversion in shared mode.
