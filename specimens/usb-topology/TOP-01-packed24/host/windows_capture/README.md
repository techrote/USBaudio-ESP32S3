# TOP-01 Windows capture utility

This Windows-only CLI supports capture endpoint listing and selection by exact MMDevice endpoint ID, WASAPI format probing, shared-mode diagnostics, and direct event-driven exclusive capture. The direct client saves both WAV and byte-for-byte raw PCM plus a structured receipt. It is a capture/evidence tool; it does not drive the render endpoint and cannot by itself qualify host playback or full-duplex loopback.

The utility is an additive TOP-01 host tool. Its initial NAudio/WASAPI recorder core is copied from PR #28 source commit `12741dfa614b7adc75fc99dfcdf9fa002698ad8e`; TOP-01 adds packed PCM24 and extensible PCM24-in-32 profiles and a format serialization self-check. NAudio is pinned to 2.2.1 in `UsbAudioCapture.csproj` and `packages.lock.json`; the .NET SDK is pinned to 8.0.426 in `global.json`.

## Build and offline check

From this directory in PowerShell:

```powershell
dotnet --version # 8.0.426
dotnet restore UsbAudioCapture.csproj --locked-mode
dotnet build UsbAudioCapture.csproj --configuration Release --no-restore
dotnet publish UsbAudioCapture.csproj --configuration Release --no-restore --output publish
dotnet run --project UsbAudioCapture.csproj --configuration Release --no-build -- --self-check
```

The self-check exercises the existing continuity, endpoint-selection and capture-verdict oracles, plus the two PCM24 WAVEFORMAT profiles. For packed stereo PCM24, it checks the 24-bit PCM tag, 6-byte frame alignment and 288,000 bytes/s. For padded PCM24-in-32, it checks the 40-byte WAVEFORMATEXTENSIBLE structure, PCM subformat GUID, 24 valid bits, 32-bit containers, stereo mask `0x3`, 8-byte frame alignment and exact serialize/parse round-trip. It accesses no audio endpoint.

## Enumerate and probe an endpoint

`--list` enumerates active capture endpoints and prints their exact IDs. Treat IDs as local machine data: do not publish them in a repository receipt. Confirm the endpoint's USB parent/container in Windows PnP before selecting it.

```powershell
dotnet run --project UsbAudioCapture.csproj --configuration Release --no-build -- --list
dotnet run --project UsbAudioCapture.csproj --configuration Release --no-build -- --probe --device-id "<exact capture MMDevice endpoint ID>"
```

The probe asks the Windows audio client whether the selected capture endpoint supports shared and exclusive operation for its mix format, PCM16, extensible PCM16, packed PCM24 and padded PCM24-in-32. A positive API support result does not prove the endpoint's firmware advertises the format or can sustain it. The probe covers capture only; render support must be probed independently.

## Deterministic PCM24 capture

Use the TOP-01 `packed24-sequence` or `padded24-sequence` firmware profile, explicitly select the corresponding capture endpoint, and disable host monitoring. The direct exclusive path captures raw sample bytes and writes a sibling `.raw` file beside the requested WAV. For these PCM24 profiles keep both strict continuity and the built-in sequence-oracle option false; that C# sequence analyzer is PCM16-only. Check the raw capture with the TOP-01 Python oracle from the repository root:

```powershell
$capture = "C:\path\to\capture-packed24.wav"
dotnet run --project specimens/usb-topology/TOP-01-packed24/host/windows_capture/UsbAudioCapture.csproj `
  --configuration Release --no-build -- `
  --device-id "<exact capture MMDevice endpoint ID>" `
  --mode exclusive --implementation direct-client --format pcm24-packed `
  --seconds 10 --buffer-ms 10 --strict-continuity false --sequence-oracle false `
  --output $capture
python specimens/usb-topology/TOP-01-packed24/host/packed24_oracle.py `
  verify-sequence ([System.IO.Path]::ChangeExtension($capture, ".raw")) `
  --start-index 0 --frames 480000 --slot-bytes 3
```

For `padded24-sequence`, use `--format pcm24-in-32`, a distinct WAV name, and `--slot-bytes 4`. Preserve the WAV, raw file, capture receipt and oracle JSON together. The strict C# receipt still reports WASAPI position/flag, buffer, silence and event-service observations; PCM24 sequence integrity is a separate Python oracle result. A recorder exit code of zero alone is not a sequence qualification.

For exploratory Windows shared-mode capture, use `--mode shared --implementation naudio --format pcm24-packed` or `pcm24-in-32`. Shared mode can invoke Windows audio-engine conversion and does not use the direct raw evidence path; do not interpret its WAV bytes as direct exclusive PCM24 or use it for byte-exact qualification.

## Evidence boundary and recovery

This utility build and its self-check are software-only. It does not flash, reset or configure hardware, install a Windows driver, write eFuses or change system audio settings. No TOP-01 physical Windows enumeration, format admission, channel-map, playback, duplex, latency or reconnect result is established until a specific board/image and host capture are run and the raw evidence passes the matching oracle. Keep endpoint IDs and machine-specific PnP identifiers private when publishing receipts.
