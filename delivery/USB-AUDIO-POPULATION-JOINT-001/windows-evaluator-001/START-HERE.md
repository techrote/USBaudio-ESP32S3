# USB Audio — Windows offline evaluator 001 (Draft/HOLD)

This is the compact companion to the existing 16-specimen, 22-profile joint audition collection, not a replacement firmware package. It contains the unchanged native Windows recorder output, production evaluator 002 plus 003 overlay, and exact original hosted evidence archives (including the Speech NAudio witness). No device access, installer or flash operation is required for the following offline steps. Physical acquisition, deployment, release and independent promotion remain HOLD.

## 1. Extract and verify

Check the outer ZIP SHA-256 against the independently provided delivery checkpoint before extracting to a fresh directory. In PowerShell, set the working directory to that directory. Verify every listed member before executing anything; compare file count and reject unexpected files. The assembly receipt says whether the original audition ZIP is included. Keep this extraction unchanged. Store new evidence elsewhere.

```powershell
$rows = Get-Content -LiteralPath SHA256SUMS
foreach ($row in $rows) {
  if ($row -notmatch '^([0-9a-f]{64})  (.+)$') { throw 'Invalid manifest' }
  $expected = $Matches[1]; $path = $Matches[2]
  if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw "Hash mismatch: $path" }
}
if ((Get-ChildItem -File -Recurse -Force).Count -ne ($rows.Count + 1)) { throw 'Unexpected file count' }
```

Hashes are integrity anchors, not signatures. Use a private stable extraction; do not use untrusted replacement binaries. The exact Windows application is framework-dependent: it requires the Windows x64 .NET **Desktop Runtime 8**, including `Microsoft.WindowsDesktop.App` (the build used SDK 8.0.428). Python 3.10+ and Node 18+ are required only for the optional source replay. No runtime installation is performed by this package.

## 2. Run the hardware-free native recorder self-check

In PowerShell, from the extraction root, with no device selection:

```powershell
$out = Join-Path $env:TEMP ('USBaudio-self-check-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $out | Out-Null
& dotnet .\recorder\UsbAudioCapture.dll --self-check > "$out\self-check.json" 2> "$out\self-check.stderr"
if ($LASTEXITCODE -ne 0) { throw 'Native self-check failed' }
$r = Get-Content -Raw "$out\self-check.json" | ConvertFrom-Json
if ($r.schema -ne 'usb-audio-capture-self-check-v3' -or $r.outcome -ne 'PASS' -or $r.hardwareAccessed -ne $false -or $r.packetTrace.outcome -ne 'PASS' -or $r.packetTrace.cases -ne 5 -or $r.packetTrace.hardwareAccessed -ne $false) { throw 'Unexpected receipt' }
$r | ConvertTo-Json -Depth 12
Write-Host "New evidence: $out"
```

The original hosted Windows receipt is `evidence/recorder-self-check.json`. The native binary was previously built and executed on Windows; this companion's new extraction was checked on Linux, not launched on Windows. A successful self-check is not endpoint enumeration or streaming.

## 3. Optional production replay

Run from `tools/joined-evaluator-source-002` (do not edit it):

```powershell
python -B verify_package.py .
if ($LASTEXITCODE -ne 0) { throw 'Package verification failed' }
$out = Join-Path $env:TEMP ('USBaudio-replay-' + [guid]::NewGuid())
python -B replay_package.py . $out --manifest-sha256 01e0282cbb9d570dadfa88b1d4aada41ada0306087515077825a03cab38cd9cf --verifier-sha256 8b432d6b58850524a4bc594d1da47ba0f2234fd79f240b38f30ff3e572cb3a96 --timeout 180
if ($LASTEXITCODE -ne 0) { throw 'Replay failed' }
```

For the separate coherent Speech overlay, follow `tools/joined-evaluator-003-overlay/README.md`, using a fresh disposable copy of 002. Keep all 13 suite logs, the overlay result and any failures. Existing successful hosted replay logs are inside `evidence/replay-15536399605.zip`. The actual Windows NAudio writer witness is inside `evidence/speech-15539192475.zip`, including raw and WAV pairs; those tiny synthetic fixtures are not audition material.

## 4. Audition and later physical evaluation

Use the existing `USBaudio-joint-HOLD.zip` (423,395,180 bytes, SHA-256 `536a9952b7c37813bca82861b1429a6a5f44515d47f55b6a3a836b246a964955`). If absent, retrieve the original owner attachment or reconstruct from the [pinned reconstruction instructions](https://github.com/techrote/USBaudio-ESP32S3/blob/59696b1f61d4b6cbe09f21dd434c0b047be05d3e/delivery/USB-AUDIO-POPULATION-JOINT-001/RECONSTRUCTION.md). Extract separately and open its local gallery. Start with reduced-amplitude previews and low playback volume. Do not audibly monitor full-range sequence diagnostics. Firmware profiles are independent; no common graph is implied. No new approval to install firmware, enumerate devices or perform streaming is provided by this package.

For separately approved capture evidence, use the original per-profile evaluation instructions and the `tools/joined-evaluator-source-002/population/NORMALIZATION.md` and `RECORDER-CONSISTENCY.md` documents. Retain original receipt, raw PCM, WAV, packet JSONL and exact firmware identity; never treat a synthetic receipt as physical evidence. #34 remains the physical ledger.

## Exact inputs

- [Population Linux replay](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46739166469/artifacts/15536399605), source `ea93e190af561bb8da392eec797ddfd7b70a2ed4`.
- [Windows native recorder](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46750676244/artifacts/15541714030), workflow `7465ba9b2385052c6ee8477da8e289460b2c1f01`.
- [Speech Windows NAudio witness](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46741855171/artifacts/15539192475), source `86b1051ea1350a701f9db2e8610179b3af1d10cd`, explicit handoff #38 comment 7326622220.
- Frozen [#38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) and [#39](https://github.com/techrote/USBaudio-ESP32S3/pull/39) remain Draft/HOLD.

To reconstruct: obtain the three original wrappers named `github-actions-artifact-<id>.zip`, then run `python assemble_windows_evaluator.py INPUT_DIR OUTPUT.zip` with this document beside the script. Supply `--gallery /path/to/USBaudio-joint-HOLD.zip` to include the exact original gallery archive, without rewriting its members. No network calls or device operations are made by the assembler. This is a private evaluation distribution, not a release.
