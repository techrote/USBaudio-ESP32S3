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
$profileRoot = Join-Path $env:TEMP ("utl01-playback-queue-worktree-" + [guid]::NewGuid().ToString("N"))
$profileProject = Join-Path $profileRoot "firmware"
$null = New-Item -ItemType Directory -Path $profileProject -Force
Copy-Item -LiteralPath (Join-Path $specimenRoot "sequence.hpp") -Destination (Join-Path $profileRoot "sequence.hpp")
Copy-Item -LiteralPath (Join-Path $specimenRoot "hid_status.hpp") -Destination (Join-Path $profileRoot "hid_status.hpp")
$excluded = @(
    (Join-Path $PSScriptRoot "build"),
    (Join-Path $PSScriptRoot "build-speaker-core1"),
    (Join-Path $PSScriptRoot "build-speaker-playback-queue")
)
& robocopy.exe $PSScriptRoot $profileProject /E /COPY:DAT /R:1 /W:1 /XD $excluded /NFL /NDL /NJH /NJS
if ($LASTEXITCODE -ge 8) {
    throw "Could not stage the isolated playback-queue project (robocopy exit $LASTEXITCODE)"
}

Set-Location $profileProject
$buildDir = Join-Path $profileProject "build-speaker-playback-queue"
$sdkconfig = Join-Path $buildDir "sdkconfig"
$defaults = "sdkconfig.defaults;sdkconfig.utl01-speaker-core1.defaults"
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

idf.py @idfArgs build
if ($LASTEXITCODE -ne 0) { throw "idf.py build failed with exit code $LASTEXITCODE" }

$descriptorAudit = Join-Path $buildDir "compiled-descriptors.json"
python (Join-Path $repoRoot "tools\utl01\audit_compiled_descriptors.py") `
    --elf (Join-Path $buildDir "utl01_sequence.elf") --output $descriptorAudit
if ($LASTEXITCODE -ne 0) { throw "Compiled descriptor audit failed with exit code $LASTEXITCODE" }

$sourceRevision = (git -C $repoRoot rev-parse HEAD).Trim()
$receiptPath = Join-Path $buildDir "target-playback-queue-receipt.json"
python (Join-Path $repoRoot "tools\utl01\make_target_playback_queue_receipt.py") `
    --project-dir $profileProject --build-dir $buildDir --source-revision $sourceRevision `
    --idf-revision $actualIdf --repository-root $repoRoot --sdkconfig $sdkconfig `
    --descriptor-audit $descriptorAudit --output $receiptPath
if ($LASTEXITCODE -ne 0) { throw "Playback queue build receipt failed with exit code $LASTEXITCODE" }

Write-Host "Playback queue staged specimen: $profileRoot"
Write-Host "Playback queue build project: $profileProject"
Write-Host "Playback queue build receipt: $receiptPath"
