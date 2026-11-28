param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('COM22', 'COM23')]
    [string] $Port,

    [Parameter(Mandatory = $true)]
    [string] $BackupDirectory,

    [switch] $AllowBootloaderAndPartitionWrite
)

$ErrorActionPreference = 'Stop'
$firmwareDirectory = $PSScriptRoot
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$backupPath = [System.IO.Path]::GetFullPath($BackupDirectory)
$repoPrefix = $repositoryRoot.TrimEnd('\') + '\'
if ($backupPath.Equals($repositoryRoot, [StringComparison]::OrdinalIgnoreCase) -or
    $backupPath.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Backups must be outside the public repository. Supplied: $backupPath"
}
if (-not $AllowBootloaderAndPartitionWrite) {
    throw 'This board has blank flash. A persistent install writes the standard ESP-IDF bootloader, partition table, and app. Re-run only after the owner explicitly approves those writes, with -AllowBootloaderAndPartitionWrite.'
}

$idfPath = if ($env:IDF_PATH) { $env:IDF_PATH } else { 'C:\Espressif\frameworks\esp-idf-v5.5.6' }
$toolsPath = if ($env:IDF_TOOLS_PATH) { $env:IDF_TOOLS_PATH } else { 'C:\Espressif' }
$python = Join-Path $toolsPath 'python_env\idf5.5_py3.12_env\Scripts\python.exe'
$esptoolModule = Join-Path $idfPath 'components\esptool_py\esptool\esptool.py'
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $esptoolModule)) {
    throw 'Pinned ESP-IDF v5.5.6 Python/esptool paths were not found; use the pinned environment before flashing.'
}
if (-not (Test-Path -LiteralPath (Join-Path $firmwareDirectory 'build\trn01_uac.bin'))) {
    throw 'Firmware image missing. Run build.cmd successfully first.'
}

New-Item -ItemType Directory -Path $backupPath -Force | Out-Null
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupFile = Join-Path $backupPath "trn01-$Port-$timestamp-full-flash.bin"
Write-Host "Reading full 4 MiB flash from $Port to private backup before write..."
& $python $esptoolModule --chip esp32s3 --port $Port --baud 460800 read-flash 0x0 0x400000 $backupFile
if ($LASTEXITCODE -ne 0) { throw "Read-only backup failed on $Port; no flash write was attempted." }
$backupItem = Get-Item -LiteralPath $backupFile
if ($backupItem.Length -ne 4194304) { throw "Backup has unexpected size $($backupItem.Length); no flash write was attempted." }
$backupHash = (Get-FileHash -LiteralPath $backupFile -Algorithm SHA256).Hash.ToLowerInvariant()
"port=$Port`nsize=$($backupItem.Length)`nsha256=$backupHash`ncreated_utc=$([DateTime]::UtcNow.ToString('o'))" |
    Set-Content -LiteralPath "$backupFile.receipt.txt" -Encoding ascii
Write-Host "Verified private backup: $backupFile (SHA256 $backupHash)"

$env:IDF_TOOLS_PATH = $toolsPath
$env:PATH = "$(Join-Path $toolsPath 'python_env\idf5.5_py3.12_env\Scripts');$env:PATH"
$command = 'call "' + (Join-Path $idfPath 'export.bat') + '" && idf.py -p ' + $Port + ' flash'
Push-Location $firmwareDirectory
try {
    & $env:ComSpec /d /c $command
    if ($LASTEXITCODE -ne 0) { throw "ESP-IDF flash failed for $Port." }
} finally {
    Pop-Location
}
