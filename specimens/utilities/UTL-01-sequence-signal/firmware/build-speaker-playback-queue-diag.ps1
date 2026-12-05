$ErrorActionPreference = "Stop"

if (-not $env:IDF_PATH) {
    throw "Activate the pinned ESP-IDF 5.5.6 PowerShell environment first."
}
$expectedIdf = "880a203ae603d08a94d06aa01e0d6761958e5e9e"
$actualIdf = (git -C $env:IDF_PATH rev-parse HEAD).Trim()
if ($actualIdf -ne $expectedIdf) {
    throw "Expected ESP-IDF $expectedIdf, found $actualIdf"
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
$specimenRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$profileRoot = Join-Path $env:TEMP ("u1qd-" + [guid]::NewGuid().ToString("N"))
$profileProject = Join-Path $profileRoot "firmware"
$null = New-Item -ItemType Directory -Path $profileProject -Force
Copy-Item -LiteralPath (Join-Path $specimenRoot "sequence.hpp") -Destination (Join-Path $profileRoot "sequence.hpp")
Copy-Item -LiteralPath (Join-Path $specimenRoot "hid_status.hpp") -Destination (Join-Path $profileRoot "hid_status.hpp")
Copy-Item -LiteralPath (Join-Path $specimenRoot "hid_queue_diagnostics.hpp") -Destination (Join-Path $profileRoot "hid_queue_diagnostics.hpp")
$excluded = @(
    (Join-Path $PSScriptRoot "build"),
    (Join-Path $PSScriptRoot "build-speaker-core1"),
    (Join-Path $PSScriptRoot "build-speaker-playback-queue"),
    (Join-Path $PSScriptRoot "build-speaker-playback-queue-diag")
)
& robocopy.exe $PSScriptRoot $profileProject /E /COPY:DAT /R:1 /W:1 /XD $excluded /NFL /NDL /NJH /NJS
if ($LASTEXITCODE -ge 8) {
    throw "Could not stage the isolated queue diagnostics project (robocopy exit $LASTEXITCODE)"
}

Set-Location $profileProject
$buildDir = Join-Path $profileProject "build-speaker-playback-queue-diag"
$sdkconfig = Join-Path $buildDir "sdkconfig"
$defaults = "sdkconfig.defaults;sdkconfig.utl01-speaker-core1.defaults;sdkconfig.utl01-queue-diag.defaults"
$idfArgs = @("-B", $buildDir, "-D", "SDKCONFIG=$sdkconfig", "-D", "SDKCONFIG_DEFAULTS=$defaults")
if (-not (Test-Path -LiteralPath $sdkconfig)) {
    idf.py @idfArgs set-target esp32s3
    if ($LASTEXITCODE -ne 0) { throw "idf.py set-target failed with exit code $LASTEXITCODE" }
}
idf.py @idfArgs reconfigure
if ($LASTEXITCODE -ne 0) { throw "idf.py reconfigure failed with exit code $LASTEXITCODE" }

$component = Join-Path $profileProject "managed_components\espressif__usb_device_uac"
python (Join-Path $repoRoot "tools\utl01\apply_uac_lifecycle_patch.py") --component-dir $component
if ($LASTEXITCODE -ne 0) { throw "Pinned V5 lifecycle overlay failed with exit code $LASTEXITCODE" }
python (Join-Path $repoRoot "tools\utl01\check_lifecycle_overlay.py") --component-dir $component
if ($LASTEXITCODE -ne 0) { throw "V5 lifecycle overlay check failed with exit code $LASTEXITCODE" }
python (Join-Path $repoRoot "tools\utl01\apply_uac_playback_queue_patch.py") --component-dir $component
if ($LASTEXITCODE -ne 0) { throw "Playback queue overlay failed with exit code $LASTEXITCODE" }
python (Join-Path $repoRoot "tools\utl01\check_playback_queue_overlay.py") --component-dir $component
if ($LASTEXITCODE -ne 0) { throw "Playback queue overlay check failed with exit code $LASTEXITCODE" }
python (Join-Path $repoRoot "tools\utl01\apply_uac_playback_queue_diag_patch.py") --component-dir $component
if ($LASTEXITCODE -ne 0) { throw "Playback queue diagnostics overlay failed with exit code $LASTEXITCODE" }
python (Join-Path $repoRoot "tools\utl01\check_playback_queue_diag_overlay.py") --component-dir $component
if ($LASTEXITCODE -ne 0) { throw "Playback queue diagnostics overlay check failed with exit code $LASTEXITCODE" }

idf.py @idfArgs build
if ($LASTEXITCODE -ne 0) { throw "idf.py build failed with exit code $LASTEXITCODE" }

$descriptorAudit = Join-Path $buildDir "compiled-descriptors.json"
python (Join-Path $repoRoot "tools\utl01\audit_compiled_descriptors.py") `
    --elf (Join-Path $buildDir "utl01_sequence.elf") --output $descriptorAudit
if ($LASTEXITCODE -ne 0) { throw "Compiled descriptor audit failed with exit code $LASTEXITCODE" }

$sourceRevision = (git -C $repoRoot rev-parse HEAD).Trim()
$receiptPath = Join-Path $buildDir "target-playback-queue-diag-receipt.json"
python (Join-Path $repoRoot "tools\utl01\make_target_playback_queue_diag_receipt.py") `
    --project-dir $profileProject --build-dir $buildDir --source-revision $sourceRevision `
    --idf-revision $actualIdf --repository-root $repoRoot --sdkconfig $sdkconfig `
    --descriptor-audit $descriptorAudit --output $receiptPath
if ($LASTEXITCODE -ne 0) { throw "Playback queue diagnostics build receipt failed with exit code $LASTEXITCODE" }

$sourceManifest = Join-Path $buildDir "source-manifest.json"
python (Join-Path $repoRoot "tools\utl01\make_source_manifest.py") `
    --project-dir $PSScriptRoot --repository-root $repoRoot `
    --profile "speaker-playback-queue-diag" --build-receipt $receiptPath `
    --output $sourceManifest `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/firmware/build-speaker-playback-queue-diag.ps1" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/firmware/sdkconfig.utl01-speaker-core1.defaults" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/firmware/sdkconfig.utl01-queue-diag.defaults" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/firmware/main/Kconfig.projbuild" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/firmware/main/CMakeLists.txt" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/sequence.hpp" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/hid_status.hpp" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/hid_queue_diagnostics.hpp" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/firmware/main/utl01_spk_queue.h" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/firmware/main/utl01_spk_queue_diag.h" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/host/playback_probe.py" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/host/utl01.py" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/host/native_wasapi_playback.py" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/host/native_wasapi_renderer/NativeWasapiRenderer.csproj" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/host/native_wasapi_renderer/Program.cs" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/tests/test_playback_probe.py" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/tests/test_native_wasapi_playback.py" `
    --profile-input "specimens/utilities/UTL-01-sequence-signal/tests/hid_queue_diagnostics_test.cpp" `
    --profile-input "tools/utl01/apply_uac_playback_queue_patch.py" `
    --profile-input "tools/utl01/check_playback_queue_overlay.py" `
    --profile-input "tools/utl01/check_lifecycle_overlay.py" `
    --profile-input "tools/utl01/apply_uac_playback_queue_diag_patch.py" `
    --profile-input "tools/utl01/check_playback_queue_diag_overlay.py" `
    --profile-input "tools/utl01/make_target_playback_queue_diag_receipt.py" `
    --profile-input "tools/utl01/make_source_manifest.py" `
    --profile-input "tools/utl01/audit_compiled_descriptors.py" `
    --profile-input "tools/utl01/test_descriptor_audit.py" `
    --profile-input "tools/utl01/test_playback_queue_diag_overlay.py"
if ($LASTEXITCODE -ne 0) { throw "Queue diagnostics source manifest failed with exit code $LASTEXITCODE" }

Write-Host "Queue diagnostics staged specimen: $profileRoot"
Write-Host "Queue diagnostics build project: $profileProject"
Write-Host "Queue diagnostics build receipt: $receiptPath"
Write-Host "Queue diagnostics source manifest: $sourceManifest"
