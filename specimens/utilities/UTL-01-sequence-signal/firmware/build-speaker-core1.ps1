$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not $env:IDF_PATH) {
    throw "Activate the pinned ESP-IDF 5.5.6 PowerShell environment first."
}
$expectedIdf = "880a203ae603d08a94d06aa01e0d6761958e5e9e"
$actualIdf = (git -C $env:IDF_PATH rev-parse HEAD).Trim()
if ($actualIdf -ne $expectedIdf) {
    throw "Expected ESP-IDF $expectedIdf, found $actualIdf"
}

$buildDir = Join-Path $PSScriptRoot "build-speaker-core1"
$sdkconfig = Join-Path $buildDir "sdkconfig"
$defaults = "sdkconfig.defaults;sdkconfig.utl01-speaker-core1.defaults"
$idfArgs = @(
    "-B", $buildDir,
    "-D", "SDKCONFIG=$sdkconfig",
    "-D", "SDKCONFIG_DEFAULTS=$defaults"
)

if (-not (Test-Path -LiteralPath $sdkconfig)) {
    idf.py @idfArgs set-target esp32s3
    if ($LASTEXITCODE -ne 0) { throw "idf.py set-target failed with exit code $LASTEXITCODE" }
}
idf.py @idfArgs reconfigure
if ($LASTEXITCODE -ne 0) { throw "idf.py reconfigure failed with exit code $LASTEXITCODE" }

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
python (Join-Path $repoRoot "tools\utl01\apply_uac_lifecycle_patch.py") `
    --component-dir (Join-Path $PSScriptRoot "managed_components\espressif__usb_device_uac")
if ($LASTEXITCODE -ne 0) { throw "Pinned UAC lifecycle overlay failed with exit code $LASTEXITCODE" }

idf.py @idfArgs build
if ($LASTEXITCODE -ne 0) { throw "idf.py build failed with exit code $LASTEXITCODE" }
