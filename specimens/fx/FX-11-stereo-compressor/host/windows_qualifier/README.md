# FX-11 Windows host qualifier

This small .NET 10 utility plays a deterministic PCM16 stereo/48 kHz signal to an explicitly selected WASAPI render endpoint while recording from an explicitly selected capture endpoint. It retains the source, candidate FX-11 references, unmodified raw capture, per-capture-block position/timestamp metadata, and a JSON receipt. It does not install drivers, change Windows-wide audio settings, or flash firmware.

## Offline build and checks

Use Windows with .NET SDK 10.0.402. Package versions are pinned in `packages.lock.json`. When the pinned packages are already present in the local NuGet cache, restore and run the offline negative checks without a network source:

```powershell
cd specimens/fx/FX-11-stereo-compressor/host/windows_qualifier
dotnet restore Fx11.WindowsQualifier.csproj --locked-mode --source "$env:USERPROFILE\.nuget\packages"
dotnet build Fx11.WindowsQualifier.csproj --no-restore -c Release
dotnet run --project Fx11.WindowsQualifier.csproj --no-build -c Release -- self-check
```

`self-check` uses generated in-memory PCM and status reports plus a temporary directory for the output-safety check. It does not enumerate endpoints or HID devices, open WASAPI, or access hardware. It checks wrong endpoint IDs and flows, required PCM format, shared-mode disposition, exact bypass, the two-code compressor-reference tolerance, truncation, silence, swapped channels, dropped and duplicated frames, sample corruption, bounded capture-packet copies, endpoint-container association, stale or unavailable HID status, and that nonempty/invalid targets and a simulated enumeration error preserve prior files and hashes while empty directories remain usable. The current checked-in offline run is recorded in `../../evidence/windows-host-qualifier-offline-2026-12-04.json`; all physical gates in that receipt are `NOT-RUN`.

The [FX-11 Windows workflow](../../../../../.github/workflows/fx11-windows-qualifier.yml) installs the same pinned SDK, restores the locked dependencies, builds the tool and runs only `self-check`. It stores the JSON result as a workflow artifact. The workflow never calls `list` or `run`.

## Endpoint selection and run

The tool does not select a default device. On the evaluation PC, first inspect the endpoint IDs and friendly labels:

```powershell
dotnet run --project Fx11.WindowsQualifier.csproj --no-build -c Release -- list
```

Copy the exact render ID and capture ID from that output. `list` intentionally prints raw MMDevice IDs, PnP ContainerIds and HID paths to the local console for selection; do not save or share that output. Windows may expose generic endpoint labels such as playback/recording interface names; the evaluator therefore does not treat a friendly-name substring as proof of product identity. `run` verifies each requested MMDevice ID, active state, direction, PCM format and render/capture PnP ContainerId. For a positive FX-11 identity association, pass the exact HID path shown under `fx11Hid`; the utility verifies VID/PID `303A:80FB` and requires the HID, render and capture interfaces to share a PnP ContainerId. If that chain is missing or unresolved, audio capture is still retained, but the overall outcome and physical identity remain `INCONCLUSIVE`.

JSON receipts replace raw MMDevice IDs, PnP ContainerIds and HID paths with stable SHA-256 tokens, preserving whether IDs match and whether the interfaces share a container. Error text is scrubbed for the selected IDs. The receipt identifies the running qualifier assembly by SHA-256. This evaluator does not accept or read a firmware image hash; it records local image identity as `NOT-PROVIDED` and device readback and capture-to-image association as `NOT-VERIFIED`.

At low host and speaker/headphone level, run an exclusive-mode preset example:

```powershell
dotnet run --project Fx11.WindowsQualifier.csproj --no-build -c Release -- run `
  --render-id '<exact render MMDevice ID>' `
  --capture-id '<exact capture MMDevice ID>' `
  --mode exclusive --seconds 5 --buffer-ms 40 --preset 0 --bypass false `
  --hid-path '<exact FX-11 HID path>' --outdir captures/preset-0
```

The deterministic stimulus is noise-like at approximately 20% of full scale. Set the host and downstream output level low before playback. The optional HID check reads a baseline status, sends the requested preset, bypass state and reset commands, and requires each resulting status to match the requested state with an advanced `resets` counter. FX-11 status has no sequence field. HID failure or absence does not suppress audio artifacts; control and identity fields report `INCONCLUSIVE`. Without `--hid-path`, the audio is compared against all shipped presets and hard bypass, but identity cannot become `PASS`.

For exact bypass, set `--preset 0 --bypass true`; bypass requires zero sample mismatches. Compressor presets allow at most two PCM16 codes against the independent double-precision reference. Each candidate expected output is saved under its actual name (for example, `expected-preset-1.pcm16le.raw` or `expected-hard-bypass.pcm16le.raw`) and individually hashed in `result.json`. The capture comparator finds one positive 512-frame initial anchor and then checks the entire requested active interval at that fixed offset. Truncation, silence, format mismatch, channel swap, dropped/duplicated frames, discontinuity flags, position gaps/overlaps, capture errors, incomplete render submission or sample errors above tolerance fail.

The `--outdir` must be empty. Nonempty directories, invalid paths and path-resolution, creation or enumeration errors fail closed before endpoint enumeration or streaming; the tool prints a `NOT-RUN` JSON result to stdout only and does not write into the rejected location. A new or empty directory receives:

- `playback-source.pcm16le.raw`: submitted 500 ms zero pre-roll, active test signal and 500 ms tail.
- one `expected-*.pcm16le.raw` reference per candidate considered.
- `recording-capture.raw`: capture bytes, retained without editing.
- `capture-blocks.json`: block byte offsets, device positions, QPC positions, frame counts and WASAPI flags; the result receipt records its SHA-256.
- `result.json`: overall `PASS`, `FAIL`, `INCONCLUSIVE` or `NOT-RUN`, endpoint association, negotiated formats, oracle/control details and SHA-256 values.

Shared mode is diagnostic and always `INCONCLUSIVE` for strict sample identity. It may mix, resample or otherwise transform samples through the Windows Audio Engine. Shared mode still retains raw data and reports negotiated formats.

The exclusive capture thread registers the Windows `Pro Audio` MMCSS task and reverts it when the thread exits. The receipt records registration and revert results; if either fails, the run cannot be PASS. The host service-time counter reports a host-side estimate: time spent servicing a capture packet is compared with `frames / sampleRate`. It is not a USB service deadline, device callback deadline or target CPU measurement. An observed host stream is one run-specific observation and does not establish reliability, latency, clock drift, reconnect behavior or target performance. Firmware flash and target CPU/deadline gates are always `NOT-RUN`.

## WASAPI mode rules and references

The exclusive event-capture implementation initializes with a nonzero duration equal to periodicity and registers an event. It allocates one bounded scratch buffer from negotiated `BufferSize × BlockAlign`, copies or clears only a packet that fits while the WASAPI lease is held, releases the lease, and only then invokes the sink and records metadata. It drains available leases directly and does not call `GetNextPacketSize`, which Microsoft documents for shared-mode streams. The receipt records negotiated buffer bounds, packet sizes and bound failures. See Microsoft's [IAudioClient::Initialize](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudioclient-initialize), [Exclusive-Mode Streams](https://learn.microsoft.com/en-us/windows/win32/coreaudio/exclusive-mode-streams), [IAudioCaptureClient::GetNextPacketSize](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudiocaptureclient-getnextpacketsize), and [IAudioCaptureClient::GetBuffer](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudiocaptureclient-getbuffer) documentation.
