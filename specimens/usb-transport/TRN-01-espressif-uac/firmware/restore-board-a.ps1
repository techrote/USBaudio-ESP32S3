param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^COM\d+$')]
    [string] $Port,

    [Parameter(Mandatory = $true)]
    [string] $BoardIdentityFile,

    [Parameter(Mandatory = $true)]
    [string] $BackupImage,

    [Parameter(Mandatory = $true)]
    [string] $BackupReceiptFile,

    [Parameter(Mandatory = $true)]
    [string] $RecoveryBackupDirectory
)

$ErrorActionPreference = 'Stop'
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$repoPrefix = $repositoryRoot.TrimEnd('\') + '\'
$identityPath = [System.IO.Path]::GetFullPath($BoardIdentityFile)
$backupImagePath = [System.IO.Path]::GetFullPath($BackupImage)
$backupReceiptPath = [System.IO.Path]::GetFullPath($BackupReceiptFile)
$recoveryPath = [System.IO.Path]::GetFullPath($RecoveryBackupDirectory)
foreach ($privatePath in @($identityPath, $backupImagePath, $backupReceiptPath, $recoveryPath)) {
    if ($privatePath.Equals($repositoryRoot, [StringComparison]::OrdinalIgnoreCase) -or
        $privatePath.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'The Board A identity, source backup and recovery copy must remain outside the public repository.'
    }
}

foreach ($path in @($identityPath, $backupImagePath, $backupReceiptPath)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required private recovery file is missing: $path"
    }
}
$identity = Get-Content -LiteralPath $identityPath -Raw | ConvertFrom-Json
$expectedMac = ([string]$identity.chipMac).Trim().ToUpperInvariant()
if ($identity.schema -ne 'trn01-private-board-identity-v1' -or
    $identity.boardRole -ne 'Board A primary USB audio specimen' -or
    $expectedMac -notmatch '^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$') {
    throw 'Private identity file is not the recorded Board A allowlist.'
}
$backupReceipt = Get-Content -LiteralPath $backupReceiptPath -Raw | ConvertFrom-Json
$expectedBackupHash = ([string]$backupReceipt.backupSha256).Trim().ToLowerInvariant()
if ($backupReceipt.board -ne 'A' -or $backupReceipt.chip -ne 'ESP32-S3 revision 0.2' -or
    $backupReceipt.embeddedFlash -ne '4MB XMC' -or $backupReceipt.backupSizeBytes -ne 4194304 -or
    $backupReceipt.secureBootEnabled -ne $false -or $backupReceipt.flashEncryptionEnabled -ne $false -or
    $backupReceipt.romDownloadDisabled -ne $false -or $expectedBackupHash -notmatch '^[0-9a-f]{64}$') {
    throw 'Private recovery receipt does not describe the verified, recoverable 4 MiB Board A backup.'
}
if ((Get-Item -LiteralPath $backupImagePath).Length -ne 4194304 -or
    (Get-FileHash -LiteralPath $backupImagePath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedBackupHash) {
    throw 'Original flash image size/hash does not match its private pre-write receipt. No device access attempted.'
}

$head = (& git -C $repositoryRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $head -notmatch '^[0-9a-f]{40}$') {
    throw 'Could not establish the exact repository revision.'
}
$idfPath = if ($env:IDF_PATH) { $env:IDF_PATH } else { 'C:\Espressif\frameworks\esp-idf-v5.5.6' }
$toolsPath = if ($env:IDF_TOOLS_PATH) { $env:IDF_TOOLS_PATH } else { 'C:\Espressif' }
if ((Split-Path -Leaf $idfPath) -ne 'esp-idf-v5.5.6') {
    throw 'Recovery requires the pinned ESP-IDF v5.5.6 checkout.'
}
$idfCommit = (& git -C $idfPath rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $idfCommit -ne '880a203ae603d08a94d06aa01e0d6761958e5e9e') {
    throw 'ESP-IDF checkout does not match the pinned v5.5.6 commit.'
}
$idfStatus = & git -C $idfPath status --porcelain
if ($LASTEXITCODE -ne 0 -or $idfStatus) {
    throw 'ESP-IDF checkout has local modifications or untracked files.'
}
$python = Join-Path $toolsPath 'python_env\idf5.5_py3.12_env\Scripts\python.exe'
$esptoolModule = Join-Path $idfPath 'components\esptool_py\esptool\esptool.py'
$espefuse = Join-Path $toolsPath 'python_env\idf5.5_py3.12_env\Scripts\espefuse.exe'
foreach ($required in @($python, $esptoolModule, $espefuse)) {
    if (-not (Test-Path -LiteralPath $required)) { throw "Pinned recovery tool not found: $required" }
}

$presentPort = Get-CimInstance -ClassName Win32_PnPEntity | Where-Object {
    $_.Name -match ('\(' + [regex]::Escape($Port) + '\)$') -and
    $_.PNPDeviceID -match '^USB\\VID_303A&PID_1001&MI_00\\'
} | Select-Object -First 1
if (-not $presentPort) {
    throw "$Port is not a present ESP32-S3 USB Serial/JTAG interface. No device command was run."
}
$otherFlashWorkers = Get-CimInstance -ClassName Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and $_.CommandLine -match '(?i)(esptool\.py|idf\.py.*(?:flash|erase-flash|monitor)|espefuse)'
}
if ($otherFlashWorkers) {
    throw 'Another ESP-IDF, esptool or espefuse process is active.'
}

New-Item -ItemType Directory -Path $recoveryPath -Force | Out-Null
$stamp = [DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss-fff')
$privateLog = Join-Path $recoveryPath "Board-A-restore-$stamp-private.txt"
$currentImage = Join-Path $recoveryPath "Board-A-$stamp-before-restore.bin"
$readbackImage = Join-Path $recoveryPath "Board-A-$stamp-restored-readback.bin"
function Invoke-PrivateTool {
    param([string[]] $Arguments, [string] $Label, [switch] $AppendLog)
    $output = & $python $esptoolModule @Arguments 2>&1
    $exitCode = $LASTEXITCODE
    $content = "[$([DateTime]::UtcNow.ToString('o'))] $Label`r`n" + ($output -join "`r`n") + "`r`n"
    if ($AppendLog) { Add-Content -LiteralPath $privateLog -Value $content -Encoding utf8 }
    else { Set-Content -LiteralPath $privateLog -Value $content -Encoding utf8 }
    if ($exitCode -ne 0) { throw "$Label failed ($exitCode); private recovery log retained." }
    return ($output -join "`n")
}

$chip = Invoke-PrivateTool -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--before', 'no_reset', '--after', 'no_reset', 'chip_id'
) -Label 'read-only chip identity'
if ($chip -notmatch 'Chip is ESP32-S3 \(QFN56\) \(revision v0\.2\)') {
    throw 'Selected device is not the recorded ESP32-S3 QFN56 revision 0.2.'
}
$macMatch = [regex]::Match($chip, '(?im)^MAC:\s*(?<mac>(?:[0-9a-f]{2}:){5}[0-9a-f]{2})\s*$')
if (-not $macMatch.Success -or $macMatch.Groups['mac'].Value.ToUpperInvariant() -ne $expectedMac) {
    throw 'Selected chip does not match the private Board A identity allowlist. No write attempted.'
}
$flashInfo = Invoke-PrivateTool -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--before', 'no_reset', '--after', 'no_reset', 'flash_id'
) -Label 'read-only flash identity' -AppendLog
if ($flashInfo -notmatch '(?m)^Manufacturer: 46\s*$' -or
    $flashInfo -notmatch '(?m)^Device: 4016\s*$' -or
    $flashInfo -notmatch '(?m)^Detected flash size: 4MB\s*$') {
    throw 'Selected flash does not match Board A XMC 4 MiB.'
}
$efuseInfo = Invoke-PrivateTool -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--before', 'usb_reset', 'summary'
) -Label 'read-only security/eFuse summary' -AppendLog
$safeFuseRequirements = @(
    '(?m)^SECURE_BOOT_EN\s.*= False\b',
    '(?m)^SPI_BOOT_CRYPT_CNT\s.*= Disable\b',
    '(?m)^DIS_DOWNLOAD_MODE\s.*= False\b',
    '(?m)^DIS_USB_OTG\s.*= False\b',
    '(?m)^DIS_USB_SERIAL_JTAG\s.*= False\b',
    '(?m)^DIS_USB_SERIAL_JTAG_DOWNLOAD_MODE\s.*= False\b',
    '(?m)^DIS_USB_OTG_DOWNLOAD_MODE\s.*= False\b',
    '(?m)^ENABLE_SECURITY_DOWNLOAD\s.*= False\b'
)
foreach ($pattern in $safeFuseRequirements) {
    if ($efuseInfo -notmatch $pattern) {
        throw 'Read-only security preflight did not confirm that ROM recovery is enabled and secure boot/encryption are disabled.'
    }
}
$phyMatch = [regex]::Match($efuseInfo, '(?is)\bUSB_PHY_SEL\s+\(BLOCK0\).*?R/W\s*\(0b(?<value>[01])\)')
if (-not $phyMatch.Success) {
    throw 'Read-only eFuse summary did not report USB_PHY_SEL; no flash write attempted.'
}
$usbPhySelection = [int]$phyMatch.Groups['value'].Value

Write-Host 'Board A recovery preflight passed. Capturing current 4 MiB flash before restoration.'
$null = Invoke-PrivateTool -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--baud', '460800', '--before', 'no_reset', '--after', 'no_reset',
    'read_flash', '0x0', '0x400000', $currentImage
) -Label 'pre-restore full-flash backup' -AppendLog
if ((Get-Item -LiteralPath $currentImage).Length -ne 4194304) {
    throw 'Pre-restore safety backup is incomplete. Original contents have not been written.'
}
$currentHash = (Get-FileHash -LiteralPath $currentImage -Algorithm SHA256).Hash.ToLowerInvariant()
"board=Board-A`nsize_bytes=4194304`nsha256=$currentHash`ncreated_utc=$([DateTime]::UtcNow.ToString('o'))" |
    Set-Content -LiteralPath "$currentImage.receipt.txt" -Encoding ascii

Write-Host 'Restoring the verified private 4 MiB pre-write flash image at offset 0x0.'
$null = Invoke-PrivateTool -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--baud', '460800', '--before', 'no_reset', '--after', 'no_reset',
    'write_flash', '--flash_mode', 'keep', '--flash_size', 'keep', '--flash_freq', 'keep', '--verify',
    '0x0', $backupImagePath
) -Label 'restore original full-flash image' -AppendLog
$null = Invoke-PrivateTool -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--baud', '460800', '--before', 'no_reset', '--after', 'hard_reset',
    'read_flash', '0x0', '0x400000', $readbackImage
) -Label 'restored full-flash readback' -AppendLog
if ((Get-Item -LiteralPath $readbackImage).Length -ne 4194304) {
    throw 'Restored flash readback is incomplete; keep both private images for recovery.'
}
$restoredHash = (Get-FileHash -LiteralPath $readbackImage -Algorithm SHA256).Hash.ToLowerInvariant()
if ($restoredHash -ne $expectedBackupHash) {
    throw 'Restored full flash does not match the verified private original. Keep the current-state backup for recovery.'
}
$receipt = [ordered]@{
    schema = 'trn01-board-a-restore-receipt-v1'
    evidenceClass = 'PHYSICAL-FULL-FLASH-RESTORE-READBACK'
    boardRole = 'Board A primary USB audio specimen'
    sourceCommit = $head
    target = 'esp32s3'
    usbPhySelection = "USB_PHY_SEL=$usbPhySelection; read-only; no eFuse writes"
    identityMatchedPrivateBoardAAllowlist = $true
    originalImageSizeBytes = 4194304
    originalImageSha256 = $expectedBackupHash
    restoredReadbackSizeBytes = 4194304
    restoredReadbackSha256 = $restoredHash
    currentStateBackupSha256 = $currentHash
    restoreReadback = 'PASS'
    eFusesWritten = $false
    privateFilesRemainOutsideRepository = $true
    restoredUtc = [DateTime]::UtcNow.ToString('o')
}
$receiptPath = Join-Path $recoveryPath "Board-A-restore-$stamp-receipt.json"
$receipt | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $receiptPath -Encoding utf8
Remove-Item -LiteralPath $readbackImage -Force
Write-Host "Original full-flash image restored and hash-verified. Private receipt: $receiptPath"
