# Exact-blob recorder source snapshot — Draft/HOLD

This optional source-only staging snapshot closes the donor checkout dependency for the #28 recorder overlay. All eight project files reuse exact existing Git blobs, not regenerated or edited copies. The source-stage.json receipt authenticates all ten donor/overlay inputs (including the two overwritten donor preimages) and the eight final outputs. No firmware, device or native build claim.

Extract just this directory from the exact delivery commit using Git archive (preserves raw blob bytes), or retrieve each file from the immutable commit and verify its SHA-256 against source-stage.json. Put the files in a fresh directory outside any repository or directory with inherited MSBuild or NuGet configuration. Do not use ordinary CRLF-transformed checkout bytes unless all hashes agree. No hardware or device access is needed.

PowerShell, from the fresh directory, with .NET 8 SDK and the original locked NuGet dependencies:

```powershell
$m = Get-Content -Raw source-stage.json | ConvertFrom-Json
foreach ($f in $m.outputs.PSObject.Properties) {
  if ((Get-FileHash -Algorithm SHA256 -LiteralPath $f.Name).Hash.ToLowerInvariant() -ne $f.Value.sha256) { throw "Source mismatch: $($f.Name)" }
}
dotnet --version
dotnet restore UsbAudioCapture.csproj --locked-mode
if ($LASTEXITCODE -ne 0) { throw 'Restore failed' }
dotnet build UsbAudioCapture.csproj --no-restore -c Release
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
$check = dotnet .\bin\Release\net8.0-windows\UsbAudioCapture.dll --self-check
if ($LASTEXITCODE -ne 0) { throw 'Self-check failed' }
$check | Set-Content -Encoding utf8 self-check.json
$r = ($check -join [Environment]::NewLine) | ConvertFrom-Json
if ($r.schema -ne 'usb-audio-capture-self-check-v3' -or $r.outcome -ne 'PASS' -or $r.hardwareAccessed -ne $false -or $r.packetTrace.outcome -ne 'PASS' -or $r.packetTrace.cases -ne 5 -or $r.packetTrace.hardwareAccessed -ne $false) { throw 'Unexpected self-check receipt' }
Get-FileHash -Algorithm SHA256 .\bin\Release\net8.0-windows\UsbAudioCapture.dll
```

Retain SDK identity, locked restore/build output, receipt, self-check and full output hashes. Native Windows compilation and offline self-check remain NOT-RUN. No endpoint listing, physical streaming, flashing, deployment or release. Existing clean-room staging helper remains the alternative from a full Git checkout. Independent review required.
