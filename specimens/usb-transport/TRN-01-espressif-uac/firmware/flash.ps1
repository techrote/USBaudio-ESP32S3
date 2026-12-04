param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^COM\d+$')]
    [string] $Port,

    [ValidateSet('baseline', 'mic-1ms')]
    [string] $Profile = 'baseline',

    [Parameter(Mandatory = $true)]
    [string] $BoardIdentityFile,

    [Parameter(Mandatory = $true)]
    [string] $BackupDirectory
)

$ErrorActionPreference = 'Stop'
$firmwareDirectory = $PSScriptRoot
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$backupPath = [System.IO.Path]::GetFullPath($BackupDirectory)
$identityPath = [System.IO.Path]::GetFullPath($BoardIdentityFile)
$repoPrefix = $repositoryRoot.TrimEnd('\') + '\'
if ($backupPath.Equals($repositoryRoot, [StringComparison]::OrdinalIgnoreCase) -or
    $backupPath.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase) -or
    $identityPath.Equals($repositoryRoot, [StringComparison]::OrdinalIgnoreCase) -or
    $identityPath.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The private Board A identity and full-flash backup must remain outside the public repository.'
}
if (-not (Test-Path -LiteralPath $identityPath -PathType Leaf)) {
    throw "Private Board A identity allowlist not found: $identityPath"
}
$privateIdentity = Get-Content -LiteralPath $identityPath -Raw | ConvertFrom-Json
$expectedBoardMac = ([string]$privateIdentity.chipMac).Trim().ToUpperInvariant()
if ($privateIdentity.schema -ne 'trn01-private-board-identity-v1' -or
    $privateIdentity.boardRole -ne 'Board A primary USB audio specimen' -or
    $expectedBoardMac -notmatch '^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$') {
    throw 'Private identity file must contain the verified Board A chip MAC allowlist. No device access attempted.'
}

$headCommit = (& git -C $repositoryRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $headCommit -notmatch '^[0-9a-f]{40}$') {
    throw 'Could not establish the exact repository commit. No device access attempted.'
}
$dirtyMissionFiles = & git -C $repositoryRoot status --porcelain -- `
    'specimens/usb-transport/TRN-01-espressif-uac/firmware' `
    'tools/windows-uac-control' `
    '.github/workflows/usb-uac-qualification.yml' `
    'specimens/usb-transport/TRN-01-espressif-uac/evidence/descriptor-evidence.json' `
    'specimens/usb-transport/TRN-01-espressif-uac/evidence/mic-1ms-descriptor-evidence.json' `
    'specimens/usb-transport/TRN-01-espressif-uac/evidence/build-receipt.json' `
    'specimens/usb-transport/TRN-01-espressif-uac/evidence/mic-1ms-build.json' `
    'specimens/usb-transport/TRN-01-espressif-uac/QUALIFICATION.md' `
    'specimens/usb-transport/TRN-01-espressif-uac/evidence/artifacts'
if ($LASTEXITCODE -ne 0 -or $dirtyMissionFiles) {
    throw 'Firmware, evaluator or qualification workflow has uncommitted changes. Commit the exact candidate before flashing.'
}

$expectedMicIntervalMs = if ($Profile -eq 'baseline') { 10 } else { 1 }
$descriptorFileName = if ($Profile -eq 'baseline') { 'descriptor-evidence.json' } else { 'mic-1ms-descriptor-evidence.json' }
$descriptorReceiptPath = Join-Path $repositoryRoot ("specimens\usb-transport\TRN-01-espressif-uac\evidence\{0}" -f $descriptorFileName)
$buildReceiptPath = if ($Profile -eq 'baseline') {
    Join-Path $repositoryRoot 'specimens\usb-transport\TRN-01-espressif-uac\evidence\build-receipt.json'
} else {
    Join-Path $repositoryRoot 'specimens\usb-transport\TRN-01-espressif-uac\evidence\mic-1ms-build.json'
}
if (-not (Test-Path -LiteralPath $descriptorReceiptPath)) {
    throw "Compiled descriptor receipt is missing: $descriptorReceiptPath"
}
if (-not (Test-Path -LiteralPath $buildReceiptPath)) {
    throw "Committed build receipt is missing: $buildReceiptPath"
}
$descriptorReceipt = Get-Content -LiteralPath $descriptorReceiptPath -Raw | ConvertFrom-Json
$buildReceipt = Get-Content -LiteralPath $buildReceiptPath -Raw | ConvertFrom-Json
if ($descriptorReceipt.sourceCommit -notmatch '^[0-9a-f]{40}$') {
    throw 'Compiled descriptor evidence does not name an exact firmware source commit. Rebuild and refresh evidence before flashing.'
}
$sourceCommit = $descriptorReceipt.sourceCommit
if ($buildReceipt.sourceCommit -ne $sourceCommit -or $buildReceipt.buildStatus -ne 'PASS' -or
    $buildReceipt.profile -ne $Profile -or $buildReceipt.micIntervalMs -ne $expectedMicIntervalMs -or
    $descriptorReceipt.profile -ne $Profile -or $descriptorReceipt.micIntervalMs -ne $expectedMicIntervalMs) {
    throw 'The committed firmware build receipt and descriptor receipt do not identify the same passed source revision.'
}
& git -C $repositoryRoot merge-base --is-ancestor $sourceCommit $headCommit
if ($LASTEXITCODE -ne 0) {
    throw 'The firmware source commit is not an ancestor of the current repository revision. No device access attempted.'
}
& git -C $repositoryRoot diff --quiet $sourceCommit $headCommit -- `
    'specimens/usb-transport/TRN-01-espressif-uac/firmware' `
    'tools/windows-uac-control' `
    '.github/workflows/usb-uac-qualification.yml'
if ($LASTEXITCODE -ne 0) {
    throw 'Firmware or host evaluator changed after the committed build receipt. Rebuild and refresh evidence before flashing.'
}

$idfPath = if ($env:IDF_PATH) { $env:IDF_PATH } else { 'C:\Espressif\frameworks\esp-idf-v5.5.6' }
$toolsPath = if ($env:IDF_TOOLS_PATH) { $env:IDF_TOOLS_PATH } else { 'C:\Espressif' }
if ((Split-Path -Leaf $idfPath) -ne 'esp-idf-v5.5.6') {
    throw "Expected pinned ESP-IDF v5.5.6 path, got $idfPath"
}
$idfCommit = (& git -C $idfPath rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $idfCommit -ne '880a203ae603d08a94d06aa01e0d6761958e5e9e') {
    throw 'ESP-IDF checkout does not match the pinned v5.5.6 commit. No device access attempted.'
}
$idfStatus = & git -C $idfPath status --porcelain
if ($LASTEXITCODE -ne 0 -or $idfStatus) {
    throw 'ESP-IDF checkout has local modifications or untracked files. No device access attempted.'
}
$python = Join-Path $toolsPath 'python_env\idf5.5_py3.12_env\Scripts\python.exe'
$esptoolModule = Join-Path $idfPath 'components\esptool_py\esptool\esptool.py'
$espefuse = Join-Path $toolsPath 'python_env\idf5.5_py3.12_env\Scripts\espefuse.exe'
foreach ($required in @($python, $esptoolModule, $espefuse)) {
    if (-not (Test-Path -LiteralPath $required)) {
        throw "Pinned ESP-IDF v5.5.6 tool not found: $required"
    }
}

$profileBuildDirectory = if ($Profile -eq 'baseline') { 'build' } else { 'build-mic-1ms' }
$profileBuildPath = Join-Path $firmwareDirectory $profileBuildDirectory
$sdkconfigFileName = if ($Profile -eq 'baseline') { 'sdkconfig' } else { 'sdkconfig.mic-1ms' }
$sdkconfigPath = Join-Path $firmwareDirectory $sdkconfigFileName
if (-not (Test-Path -LiteralPath $sdkconfigPath -PathType Leaf)) {
    throw "Effective profile configuration not found: $sdkconfigPath. No device access attempted."
}
$sdkconfigLines = @(Get-Content -LiteralPath $sdkconfigPath | Where-Object { $_ -like 'CONFIG_UAC_MIC_INTERVAL_MS=*' })
$expectedSdkconfigLine = "CONFIG_UAC_MIC_INTERVAL_MS=$expectedMicIntervalMs"
if ($sdkconfigLines.Count -ne 1 -or $sdkconfigLines[0] -ne $expectedSdkconfigLine) {
    throw "Effective $Profile config does not contain exactly $expectedSdkconfigLine. No device access attempted."
}
$sdkconfigHash = (Get-FileHash -LiteralPath $sdkconfigPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($buildReceipt.sdkconfigSha256 -ne $sdkconfigHash -or $descriptorReceipt.sdkconfigSha256 -ne $sdkconfigHash) {
    throw 'The effective sdkconfig hash does not match the committed profile receipts. No device access attempted.'
}
$bootloader = Join-Path $profileBuildPath 'bootloader\bootloader.bin'
$partitionTable = Join-Path $profileBuildPath 'partition_table\partition-table.bin'
$application = Join-Path $profileBuildPath 'trn01_uac.bin'
foreach ($image in @($bootloader, $partitionTable, $application)) {
    if (-not (Test-Path -LiteralPath $image)) {
        throw "Firmware image missing. Run build.cmd successfully first: $image"
    }
}
$bootLength = (Get-Item -LiteralPath $bootloader).Length
$partitionLength = (Get-Item -LiteralPath $partitionTable).Length
$appLength = (Get-Item -LiteralPath $application).Length
if ($bootLength -gt 0x8000 -or $partitionLength -gt 0x1000 -or $appLength -gt 0x100000) {
    throw 'Built image does not fit the expected ESP32-S3 4 MiB flash layout.'
}
$expectedAppHash = (Get-FileHash -LiteralPath $application -Algorithm SHA256).Hash.ToLowerInvariant()
if (-not $descriptorReceipt.firmwareAppImage -or
    $descriptorReceipt.firmwareAppImage.sha256 -ne $expectedAppHash -or
    $descriptorReceipt.firmwareAppImage.sizeBytes -ne $appLength) {
    throw 'Built application image does not match the committed descriptor/build evidence. No device access attempted.'
}
$artifactChecks = @(
    @{ Path = $buildReceipt.artifacts.application.path; BuildPath = $application; Key = 'application' },
    @{ Path = $buildReceipt.artifacts.bootloader.path; BuildPath = $bootloader; Key = 'bootloader' },
    @{ Path = $buildReceipt.artifacts.partitionTable.path; BuildPath = $partitionTable; Key = 'partitionTable' }
)
foreach ($check in $artifactChecks) {
    $artifact = Join-Path $repositoryRoot ('specimens\usb-transport\TRN-01-espressif-uac\' + $check.Path.Replace('/', '\'))
    if (-not (Test-Path -LiteralPath $artifact)) {
        throw "Committed firmware artifact missing: $artifact"
    }
    $artifactHash = (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant()
    $buildImageHash = (Get-FileHash -LiteralPath $check.BuildPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $recordedImage = $buildReceipt.artifacts.($check.Key)
    if ($artifactHash -ne $buildImageHash -or $artifactHash -ne $recordedImage.sha256) {
        throw "Committed artifact $($check.Key) does not match the reproducible build receipt. No device access attempted."
    }
}

$otherFlashWorkers = Get-CimInstance -ClassName Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and $_.CommandLine -match '(?i)(esptool\.py|idf\.py.*(?:flash|erase-flash|monitor)|espefuse)'
}
if ($otherFlashWorkers) {
    throw 'Another ESP-IDF, esptool or espefuse process is active. Resolve the other session before touching Board A.'
}

$presentPort = Get-CimInstance -ClassName Win32_PnPEntity | Where-Object {
    $_.Name -match ('\(' + [regex]::Escape($Port) + '\)$') -and
    $_.PNPDeviceID -match '^USB\\VID_303A&PID_1001&MI_00\\'
} | Select-Object -First 1
if (-not $presentPort) {
    throw "$Port is not the currently present ESP32-S3 USB Serial/JTAG interface. No write attempted."
}

New-Item -ItemType Directory -Path $backupPath -Force | Out-Null
$timestamp = [DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss')
$privateLog = Join-Path $backupPath "Board-A-$timestamp-private-tool-output.txt"
$backupFile = Join-Path $backupPath "Board-A-$timestamp-full-flash.bin"
$readbackFile = Join-Path $backupPath "Board-A-$timestamp-install-readback.bin"

function Invoke-PrivateTool {
    param(
        [Parameter(Mandatory = $true)][string] $Executable,
        [Parameter(Mandatory = $true)][string[]] $Arguments,
        [Parameter(Mandatory = $true)][string] $Label,
        [switch] $AppendLog
    )
    $output = & $Executable @Arguments 2>&1
    $exitCode = $LASTEXITCODE
    $logText = "[$([DateTime]::UtcNow.ToString('o'))] $Label`r`n" + ($output -join "`r`n") + "`r`n"
    if ($AppendLog) {
        Add-Content -LiteralPath $privateLog -Value $logText -Encoding utf8
    } else {
        Set-Content -LiteralPath $privateLog -Value $logText -Encoding utf8
    }
    if ($exitCode -ne 0) {
        throw "$Label failed with exit code $exitCode. Private output retained at $privateLog; no subsequent flash step was run."
    }
    return ($output -join "`n")
}

Write-Host 'Preflight: confirming ESP32-S3 revision and 4 MiB flash; output is retained privately.'
$chipInfo = Invoke-PrivateTool -Executable $python -Arguments @(
    $esptoolModule, '--chip', 'esp32s3', '--port', $Port, '--before', 'usb_reset', '--after', 'no_reset', 'chip_id'
) -Label 'chip_id'
if ($chipInfo -notmatch 'Chip is ESP32-S3 \(QFN56\) \(revision v0\.2\)') {
    throw 'Detected chip type/revision does not match the revalidated primary board. No write attempted.'
}
$chipMacMatch = [regex]::Match($chipInfo, '(?im)^MAC:\s*(?<mac>(?:[0-9a-f]{2}:){5}[0-9a-f]{2})\s*$')
if (-not $chipMacMatch.Success -or $chipMacMatch.Groups['mac'].Value.ToUpperInvariant() -ne $expectedBoardMac) {
    throw 'Selected chip does not match the private Board A identity allowlist. No write attempted; Board B remains protected.'
}

$flashInfo = Invoke-PrivateTool -Executable $python -Arguments @(
    $esptoolModule, '--chip', 'esp32s3', '--port', $Port, '--before', 'no_reset', '--after', 'no_reset', 'flash_id'
) -Label 'flash_id' -AppendLog
if ($flashInfo -notmatch '(?m)^Manufacturer: 46\s*$' -or
    $flashInfo -notmatch '(?m)^Device: 4016\s*$' -or
    $flashInfo -notmatch '(?m)^Detected flash size: 4MB\s*$') {
    throw 'Detected flash ID/capacity differs from Board A preflight (XMC 4 MiB). No write attempted.'
}

$efuseInfo = Invoke-PrivateTool -Executable $espefuse -Arguments @(
    '--chip', 'esp32s3', '--port', $Port, '--before', 'usb_reset', 'summary'
) -Label 'read-only eFuse summary' -AppendLog
$safeFuseRequirements = @(
    @{ Name = 'SECURE_BOOT_EN'; Pattern = '(?m)^SECURE_BOOT_EN\s.*= False\b' },
    @{ Name = 'SPI_BOOT_CRYPT_CNT'; Pattern = '(?m)^SPI_BOOT_CRYPT_CNT\s.*= Disable\b' },
    @{ Name = 'DIS_DOWNLOAD_MODE'; Pattern = '(?m)^DIS_DOWNLOAD_MODE\s.*= False\b' },
    @{ Name = 'DIS_USB_OTG'; Pattern = '(?m)^DIS_USB_OTG\s.*= False\b' },
    @{ Name = 'DIS_USB_SERIAL_JTAG'; Pattern = '(?m)^DIS_USB_SERIAL_JTAG\s.*= False\b' },
    @{ Name = 'DIS_USB_SERIAL_JTAG_DOWNLOAD_MODE'; Pattern = '(?m)^DIS_USB_SERIAL_JTAG_DOWNLOAD_MODE\s.*= False\b' },
    @{ Name = 'DIS_USB_OTG_DOWNLOAD_MODE'; Pattern = '(?m)^DIS_USB_OTG_DOWNLOAD_MODE\s.*= False\b' },
    @{ Name = 'ENABLE_SECURITY_DOWNLOAD'; Pattern = '(?m)^ENABLE_SECURITY_DOWNLOAD\s.*= False\b' }
)
foreach ($requirement in $safeFuseRequirements) {
    if ($efuseInfo -notmatch $requirement.Pattern) {
        throw "Read-only security preflight did not confirm $($requirement.Name) is in the expected recoverable state. No write attempted."
    }
}
$usbPhySelectionMatch = [regex]::Match($efuseInfo,
    '(?is)\bUSB_PHY_SEL\s+\(BLOCK0\).*?R/W\s*\(0b(?<value>[01])\)')
if (-not $usbPhySelectionMatch.Success) {
    throw 'Read-only eFuse summary did not report USB_PHY_SEL. No flash write attempted.'
}
$usbPhySelection = [int]$usbPhySelectionMatch.Groups['value'].Value

Write-Host "Preflight passed for profile '$Profile': private Board A chip identity, ESP32-S3 rev0.2, XMC 4 MiB, USB_PHY_SEL=$usbPhySelection (read-only), ROM download recovery enabled, secure boot/encryption disabled."
Write-Host 'Taking a fresh, complete, private 4 MiB backup before any flash write.'
$null = Invoke-PrivateTool -Executable $python -Arguments @(
    $esptoolModule, '--chip', 'esp32s3', '--port', $Port, '--baud', '460800',
    '--before', 'default_reset', '--after', 'no_reset', 'read_flash', '0x0', '0x400000', $backupFile
) -Label 'full-flash backup' -AppendLog
$backupItem = Get-Item -LiteralPath $backupFile
if ($backupItem.Length -ne 4194304) {
    throw "Backup size is $($backupItem.Length), expected 4194304 bytes. No flash write attempted."
}
$backupHash = (Get-FileHash -LiteralPath $backupFile -Algorithm SHA256).Hash.ToLowerInvariant()
"board=Board-A`nsize_bytes=$($backupItem.Length)`nsha256=$backupHash`ncreated_utc=$([DateTime]::UtcNow.ToString('o'))" |
    Set-Content -LiteralPath "$backupFile.receipt.txt" -Encoding ascii
Write-Host "Private full-flash backup verified: $($backupItem.Length) bytes, SHA256 $backupHash."

$bootHash = (Get-FileHash -LiteralPath $bootloader -Algorithm SHA256).Hash.ToLowerInvariant()
$partitionHash = (Get-FileHash -LiteralPath $partitionTable -Algorithm SHA256).Hash.ToLowerInvariant()
$appHash = (Get-FileHash -LiteralPath $application -Algorithm SHA256).Hash.ToLowerInvariant()
$readbackLength = 0x10000 + $appLength

Write-Host 'Installing the standard ESP-IDF bootloader, partition table, and TRN-01 application to Board A.'
$null = Invoke-PrivateTool -Executable $python -Arguments @(
    $esptoolModule, '--chip', 'esp32s3', '--port', $Port, '--baud', '460800',
    '--before', 'default_reset', '--after', 'no_reset', 'write_flash',
    '--flash_mode', 'dio', '--flash_size', '4MB', '--flash_freq', '80m',
    '0x0', $bootloader, '0x8000', $partitionTable, '0x10000', $application
) -Label 'standard bootloader/partition/application install' -AppendLog

Write-Host 'Reading back the installed flash regions and comparing exact image hashes.'
$null = Invoke-PrivateTool -Executable $python -Arguments @(
    $esptoolModule, '--chip', 'esp32s3', '--port', $Port, '--baud', '460800',
    '--before', 'no_reset', '--after', 'hard_reset', 'read_flash', '0x0', ('0x{0:X}' -f $readbackLength), $readbackFile
) -Label 'installed-image readback' -AppendLog
$readbackBytes = [System.IO.File]::ReadAllBytes($readbackFile)
if ($readbackBytes.Length -ne $readbackLength) {
    throw "Installed-image readback size mismatch ($($readbackBytes.Length) != $readbackLength). Board remains recoverable; details are in $privateLog."
}
function Get-Sha256Slice([byte[]] $Data, [int] $Offset, [int] $Length) {
    $slice = [byte[]]::new($Length)
    [Array]::Copy($Data, $Offset, $slice, 0, $Length)
    return [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($slice)).ToLowerInvariant()
}
$readbackBootHash = Get-Sha256Slice $readbackBytes 0 $bootLength
$readbackPartitionHash = Get-Sha256Slice $readbackBytes 0x8000 $partitionLength
$readbackAppHash = Get-Sha256Slice $readbackBytes 0x10000 $appLength
if ($readbackBootHash -ne $bootHash -or $readbackPartitionHash -ne $partitionHash -or $readbackAppHash -ne $appHash) {
    throw 'One or more installed flash regions do not match the built image. Keep the verified private backup for recovery.'
}

Remove-Item -LiteralPath $readbackFile -Force
$evidenceDirectory = Join-Path $repositoryRoot 'specimens\usb-transport\TRN-01-espressif-uac\evidence\hardware'
New-Item -ItemType Directory -Path $evidenceDirectory -Force | Out-Null
$receipt = [ordered]@{
    schema = 'trn01-board-install-receipt-v1'
    evidenceClass = 'PHYSICAL-FIRMWARE-INSTALL-READBACK'
    boardRole = 'Board A primary USB audio specimen'
    firmwareProfile = $Profile
    captureIntervalMs = $expectedMicIntervalMs
    sourceCommit = $sourceCommit
    target = 'esp32s3'
    chip = 'ESP32-S3 QFN56 revision v0.2'
    detectedFlash = 'XMC 4 MiB'
    securityPreflight = 'PASS; secure boot and flash encryption disabled; USB/ROM recovery enabled; read-only'
    usbPhySelection = "USB_PHY_SEL=$usbPhySelection; read-only; no eFuse writes"
    boardIdentity = 'PASS; selected chip MAC matched the private Board A allowlist; value withheld'
    backup = 'private full-flash backup verified before write; private receipt contains its SHA-256'
    bootloader = [ordered]@{ offset = '0x000000'; sizeBytes = $bootLength; sha256 = $bootHash; readbackMatch = $true }
    partitionTable = [ordered]@{ offset = '0x008000'; sizeBytes = $partitionLength; sha256 = $partitionHash; readbackMatch = $true }
    application = [ordered]@{ offset = '0x010000'; sizeBytes = $appLength; sha256 = $appHash; readbackMatch = $true }
    installReadback = 'PASS'
    eFusesWritten = $false
    originalFlashContentsPublic = $false
    installedUtc = [DateTime]::UtcNow.ToString('o')
}
$evidenceFile = Join-Path $evidenceDirectory "board-a-install-$Profile-$timestamp.json"
$receipt | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $evidenceFile -Encoding utf8
Write-Host "Verified installation receipt: $evidenceFile"
Write-Host "Board A reset after readback of profile '$Profile'. USB Audio Class enumeration and streaming must be rechecked after every install."
