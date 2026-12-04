param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^COM\d+$')]
    [string] $Port,

    [Parameter(Mandatory = $true)]
    [string] $BoardIdentityFile
)

$ErrorActionPreference = 'Stop'
$firmwareDirectory = $PSScriptRoot
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$identityPath = [System.IO.Path]::GetFullPath($BoardIdentityFile)
$repoPrefix = $repositoryRoot.TrimEnd('\') + '\'
if ($identityPath.Equals($repositoryRoot, [StringComparison]::OrdinalIgnoreCase) -or
    $identityPath.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The private Board A identity file must be outside the public repository.'
}
if (Test-Path -LiteralPath $identityPath) {
    throw "Refusing to overwrite an existing private Board A identity file: $identityPath"
}

$presentPort = Get-CimInstance -ClassName Win32_PnPEntity | Where-Object {
    $_.Name -match ('\(' + [regex]::Escape($Port) + '\)$') -and
    $_.PNPDeviceID -match '^USB\\VID_303A&PID_1001&MI_00\\'
} | Select-Object -First 1
if (-not $presentPort) {
    throw "$Port is not a present ESP32-S3 USB Serial/JTAG interface. No device command was run."
}

$idfPath = if ($env:IDF_PATH) { $env:IDF_PATH } else { 'C:\Espressif\frameworks\esp-idf-v5.5.6' }
$toolsPath = if ($env:IDF_TOOLS_PATH) { $env:IDF_TOOLS_PATH } else { 'C:\Espressif' }
if ((Split-Path -Leaf $idfPath) -ne 'esp-idf-v5.5.6') {
    throw "Expected pinned ESP-IDF v5.5.6 path, got $idfPath"
}
$idfCommit = (& git -C $idfPath rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $idfCommit -ne '880a203ae603d08a94d06aa01e0d6761958e5e9e') {
    throw 'ESP-IDF checkout does not match the pinned v5.5.6 commit. No chip query was run.'
}
$idfStatus = & git -C $idfPath status --porcelain
if ($LASTEXITCODE -ne 0 -or $idfStatus) {
    throw 'ESP-IDF checkout has local modifications or untracked files. No chip query was run.'
}
$python = Join-Path $toolsPath 'python_env\idf5.5_py3.12_env\Scripts\python.exe'
$esptoolModule = Join-Path $idfPath 'components\esptool_py\esptool\esptool.py'
foreach ($required in @($python, $esptoolModule)) {
    if (-not (Test-Path -LiteralPath $required)) {
        throw "Pinned ESP-IDF v5.5.6 read-only identification tool not found: $required"
    }
}

$otherFlashWorkers = Get-CimInstance -ClassName Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and $_.CommandLine -match '(?i)(esptool\.py|idf\.py.*(?:flash|erase-flash|monitor)|espefuse)'
}
if ($otherFlashWorkers) {
    throw 'Another ESP-IDF, esptool or espefuse process is active. Resolve the other session before identification.'
}

$privateDirectory = Split-Path -Parent $identityPath
New-Item -ItemType Directory -Path $privateDirectory -Force | Out-Null
$privateLog = Join-Path $privateDirectory ("Board-A-identification-{0}.txt" -f [DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss-fff'))
function Invoke-ReadOnlyTool {
    param([string[]] $Arguments, [string] $Label, [switch] $AppendLog)
    $output = & $python $esptoolModule @Arguments 2>&1
    $exitCode = $LASTEXITCODE
    $logText = "[$([DateTime]::UtcNow.ToString('o'))] $Label`r`n" + ($output -join "`r`n") + "`r`n"
    if ($AppendLog) { Add-Content -LiteralPath $privateLog -Value $logText -Encoding utf8 }
    else { Set-Content -LiteralPath $privateLog -Value $logText -Encoding utf8 }
    if ($exitCode -ne 0) {
        throw "$Label failed with exit code $exitCode. Private output retained outside the repository."
    }
    return ($output -join "`n")
}

$chipInfo = Invoke-ReadOnlyTool -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--before', 'no_reset', '--after', 'no_reset', 'chip_id'
) -Label 'read-only chip_id'
if ($chipInfo -notmatch 'Chip is ESP32-S3 \(QFN56\) \(revision v0\.2\)') {
    throw 'Selected device is not the revalidated ESP32-S3 QFN56 revision v0.2. Identity was not recorded.'
}
$macMatch = [regex]::Match($chipInfo, '(?im)^MAC:\s*(?<mac>(?:[0-9a-f]{2}:){5}[0-9a-f]{2})\s*$')
if (-not $macMatch.Success) {
    throw 'Could not obtain the selected chip MAC from read-only chip_id output. Identity was not recorded.'
}

$flashInfo = Invoke-ReadOnlyTool -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--before', 'no_reset', '--after', 'no_reset', 'flash_id'
) -Label 'read-only flash_id' -AppendLog
if ($flashInfo -notmatch '(?m)^Manufacturer: 46\s*$' -or
    $flashInfo -notmatch '(?m)^Device: 4016\s*$' -or
    $flashInfo -notmatch '(?m)^Detected flash size: 4MB\s*$') {
    throw 'Selected device flash does not match the revalidated XMC 4 MiB Board A profile. Identity was not recorded.'
}

$identity = [ordered]@{
    schema = 'trn01-private-board-identity-v1'
    boardRole = 'Board A primary USB audio specimen'
    chip = 'ESP32-S3 QFN56 revision v0.2'
    detectedFlash = 'XMC 4 MiB'
    chipMac = $macMatch.Groups['mac'].Value.ToUpperInvariant()
    identifiedBy = 'Owner-selected Board A in ROM download mode; read-only chip_id and flash_id'
    identifiedUtc = [DateTime]::UtcNow.ToString('o')
    publicRepository = $false
}
$identity | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $identityPath -Encoding utf8
Write-Host 'Read-only Board A identification PASS: ESP32-S3 QFN56 v0.2, XMC 4 MiB; private identity allowlist saved outside the repository.'
Write-Host "Private command output: $privateLog"
