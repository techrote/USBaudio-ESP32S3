# Clean-room recorder source staging — Draft/HOLD

Optional host-only continuation for #38 and #28. No new firmware or native acceptance. This helper stages the exact seven donor inputs from #28 (including both overwritten preimages), three overlay inputs, and eight final project files into a fresh directory outside the supplied Git repository. The project and package lock remain exact donor bytes. It uses Git object reads rather than checkout filters or an active writer's worktree. Pass the root of a full local repository containing both pinned commits; no network fetch is performed by the helper. Use a clean destination parent without inherited Directory.Build.props/targets, Directory.Packages.props or global.json from another project. Do not use a partially written directory without a complete source-stage.json receipt.

From this directory, run `python -m unittest -v test_stage_recorder`. Example on Windows PowerShell (replace paths with your local repository root and new clean directory):

```powershell
python stage_recorder.py C:\work\USBaudio-ESP32S3 C:\qualification\recorder-stage-001
if ($LASTEXITCODE -ne 0) { throw 'Source staging rejected' }
Set-Location C:\qualification\recorder-stage-001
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

These are proposed manual native commands, not executed by this sprint. Preserve SDK version, restore/build output, source-stage.json, self-check.json and hashes of the full build output and runtime dependencies. Inspect the parent toolchain/NuGet configuration; locked restore requires the original packages (NAudio 2.2.1 and transitive pins). No endpoint listing, capture, flashing or deployment is required for this self-check. Do not infer physical acceptance from a passing build or self-check.

Author test: real Git object operations in six synthetic temporary repository scenarios, 6/6 PASS; exact production input identities checked via connector 10/10. Native production staging NOT-RUN (GitHub DNS unavailable locally), .NET compiler unavailable, native self-check NOT-RUN. All earlier receipts retained. Independent review required.
