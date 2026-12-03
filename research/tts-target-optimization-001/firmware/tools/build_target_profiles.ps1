param(
    [Parameter(Mandatory = $true)]
    [string]$ReferenceRoot,

    [string]$OutputRoot = (Join-Path $env:TEMP 'tts-target-optimization-001/target-builds'),

    [string]$IdfPath = $env:IDF_PATH,

    [ValidateSet('microvox', 'lpc-speak')]
    [string[]]$Engines = @('microvox', 'lpc-speak'),

    [ValidateSet('float', 'q15')]
    [string[]]$Modes = @('float', 'q15')
)

$ErrorActionPreference = 'Stop'
$firmwareRoot = Split-Path -Parent $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $firmwareRoot '..\..\..')).Path
$referenceRoot = (Resolve-Path $ReferenceRoot).Path

if (-not $IdfPath) {
    throw 'Set IDF_PATH or pass -IdfPath for the pinned ESP-IDF checkout.'
}
$IdfPath = (Resolve-Path $IdfPath).Path
$exportScript = Join-Path $IdfPath 'export.ps1'
if (-not (Test-Path -LiteralPath $exportScript)) {
    throw "ESP-IDF export script not found: $exportScript"
}

$idfCommit = (& git -C $IdfPath rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Could not identify the ESP-IDF source revision.' }
$referenceCommit = (& git -C $referenceRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Could not identify the pinned PR #30 source revision.' }
$referenceStatus = (& git -C $referenceRoot status --porcelain | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $referenceStatus) { throw 'PR #30 reference checkout must be clean.' }
$candidateCommit = (& git -C $repoRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Could not identify the candidate source revision.' }
$sourceDateEpoch = [int64]((& git -C $repoRoot show -s --format=%ct $candidateCommit).Trim())
if ($LASTEXITCODE -ne 0 -or $sourceDateEpoch -le 0) { throw 'Could not read the candidate commit timestamp for SOURCE_DATE_EPOCH.' }

if ($referenceCommit -ne 'beb2ec2848fc8a38d6114e6a23272c74b08365f1') {
    throw "Unexpected PR #30 reference commit: $referenceCommit"
}
if ($idfCommit -ne '880a203ae603d08a94d06aa01e0d6761958e5e9e') {
    throw "Unexpected ESP-IDF source commit: $idfCommit"
}

$env:IDF_TOOLS_PATH = if ($env:IDF_TOOLS_PATH) { $env:IDF_TOOLS_PATH } else { 'C:\Espressif' }
$env:SOURCE_DATE_EPOCH = $sourceDateEpoch.ToString([Globalization.CultureInfo]::InvariantCulture)
. $exportScript | Out-Null
$idfVersionOutput = (& idf.py --version | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $idfVersionOutput -ne 'ESP-IDF v5.5.6') {
    throw "Expected ESP-IDF v5.5.6 after export; found '$idfVersionOutput'."
}

$compiler = Join-Path $env:IDF_TOOLS_PATH 'tools/xtensa-esp-elf/esp-14.2.0_20260121/xtensa-esp-elf/bin/xtensa-esp32s3-elf-gcc.exe'
$nm = Join-Path $env:IDF_TOOLS_PATH 'tools/xtensa-esp-elf/esp-14.2.0_20260121/xtensa-esp-elf/bin/xtensa-esp32s3-elf-nm.exe'
$objdump = Join-Path $env:IDF_TOOLS_PATH 'tools/xtensa-esp-elf/esp-14.2.0_20260121/xtensa-esp-elf/bin/xtensa-esp32s3-elf-objdump.exe'
foreach ($tool in @($compiler, $nm, $objdump)) {
    if (-not (Test-Path -LiteralPath $tool)) { throw "Pinned Xtensa tool not found: $tool" }
}
$compilerIdentity = (& $compiler --version | Select-Object -First 1).Trim()
$compilerSha256 = (Get-FileHash -LiteralPath $compiler -Algorithm SHA256).Hash.ToLowerInvariant()

$lockPath = Join-Path $firmwareRoot 'dependencies.lock'
$lockText = Get-Content -LiteralPath $lockPath -Raw
if ($lockText -notmatch 'version: 0\.19\.0~3') {
    throw 'dependencies.lock does not pin espressif/tinyusb 0.19.0~3.'
}
if ($lockText -notmatch 'component_hash: ([0-9a-f]{64})') {
    throw 'Could not read the pinned TinyUSB component hash from dependencies.lock.'
}
$tinyusbHash = $Matches[1]

New-Item -ItemType Directory -Force -Path $OutputRoot | Out-Null
$receiptRoot = Join-Path $OutputRoot 'receipts'
New-Item -ItemType Directory -Force -Path $receiptRoot | Out-Null

foreach ($engine in $Engines) {
    foreach ($mode in $Modes) {
        $profile = "$engine-$mode"
        $buildRoot = Join-Path $OutputRoot $profile
        $useQ15 = $mode -eq 'q15'
        $env:TTS_REFERENCE_ROOT = $referenceRoot
        $env:TTS_ENGINE = $engine
        $env:TTS_USE_Q15_TANH = if ($useQ15) { 'ON' } else { 'OFF' }
        $sdkconfigPath = Join-Path $buildRoot 'sdkconfig'

        Write-Host "Building $profile in $buildRoot"
        New-Item -ItemType Directory -Force -Path $buildRoot | Out-Null
        if (Test-Path -LiteralPath $sdkconfigPath) {
            Remove-Item -LiteralPath $sdkconfigPath -Force
        }
        $logPath = Join-Path $buildRoot 'build.log'
        & idf.py -C $firmwareRoot -B $buildRoot -D "SDKCONFIG=$sdkconfigPath" build *> $logPath
        $buildExit = $LASTEXITCODE
        if ($buildExit -ne 0) {
            Get-Content -LiteralPath $logPath -Tail 80 | Write-Host
            throw "$profile build failed with exit code $buildExit; see $logPath"
        }

        $imageName = if ($useQ15) { 'tts_target_optimization_q15' } else { 'tts_target_optimization_float' }
        $imagePath = Join-Path $buildRoot "$imageName.bin"
        $elfPath = Join-Path $buildRoot "$imageName.elf"
        $mapPath = Join-Path $buildRoot "$imageName.map"
        $bootPath = Join-Path $buildRoot 'bootloader\bootloader.bin'
        $partitionPath = Join-Path $buildRoot 'partition_table\partition-table.bin'
        $sdkconfigHeaderPath = Join-Path $buildRoot 'config\sdkconfig.h'
        foreach ($path in @($imagePath, $elfPath, $mapPath, $bootPath, $partitionPath, $sdkconfigPath)) {
            if (-not (Test-Path -LiteralPath $path)) { throw "$profile output missing: $path" }
        }
        if (-not (Test-Path -LiteralPath $sdkconfigHeaderPath)) { throw "$profile generated sdkconfig header is missing." }
        $descriptorValidator = Join-Path $repoRoot 'research\tts-target-optimization-001\firmware\tools\verify_usb_descriptors.py'
        $descriptorProofPath = Join-Path $buildRoot 'usb-descriptor-proof.json'
        & python $descriptorValidator --bin $imagePath --engine $engine --json-output $descriptorProofPath
        if ($LASTEXITCODE -ne 0) { throw "$profile USB descriptor validation failed." }
        $requiredSdkconfigSettings = @(
            'CONFIG_APP_REPRODUCIBLE_BUILD=y',
            'CONFIG_COMPILER_HIDE_PATHS_MACROS=y',
            'CONFIG_APP_PROJECT_VER_FROM_CONFIG=y',
            'CONFIG_APP_PROJECT_VER="1"'
        )
        $sdkconfigLines = Get-Content -LiteralPath $sdkconfigPath
        foreach ($setting in $requiredSdkconfigSettings) {
            if ($sdkconfigLines -cnotcontains $setting) {
                throw "$profile generated sdkconfig is missing required setting: $setting"
            }
        }

        $ninjaText = Get-Content -LiteralPath (Join-Path $buildRoot 'build.ninja') -Raw
        $symbolText = (& $nm -C --defined-only $elfPath) -join "`n"
        $sizedSymbolText = (& $nm -S -C --defined-only $elfPath) -join "`n"
        $wrapperDisassembly = (& $objdump -d -C --disassemble=__wrap_tanhf $elfPath) -join "`n"
        $engineObjectName = if ($engine -eq 'microvox') { 'microvox.c.obj' } else { 'lpc_speak.c.obj' }
        $engineObject = Get-ChildItem -LiteralPath (Join-Path $buildRoot 'esp-idf\main') -Filter $engineObjectName -Recurse -File | Select-Object -First 1
        if (-not $engineObject) { throw "$profile engine object was not produced." }
        $relocations = (& $objdump -r $engineObject.FullName) -join "`n"

        $linkProof = [ordered]@{
            linkWrapOption = $ninjaText.Contains('--wrap=tanhf')
            wrapperSymbol = $symbolText.Contains('__wrap_tanhf')
            q15TableSymbol = $symbolText.Contains('q15_table')
            wrapperUsesQ15Table = $wrapperDisassembly.Contains('q15_table')
            q15TableBytes = if ($sizedSymbolText -match '(?m)^\S+\s+([0-9a-fA-F]+)\s+[a-zA-Z]\s+q15_table$') { [Convert]::ToInt64($Matches[1], 16) } else { $null }
            engineTanhRelocation = $relocations -match '\btanhf\b'
        }
        if ($useQ15 -and -not ($linkProof.linkWrapOption -and $linkProof.wrapperSymbol -and $linkProof.q15TableSymbol -and $linkProof.wrapperUsesQ15Table -and $linkProof.q15TableBytes -eq 1026 -and $linkProof.engineTanhRelocation)) {
            throw "$profile does not prove tanhf redirection from the selected engine through the Q15 wrapper."
        }
        if (-not $useQ15 -and ($linkProof.linkWrapOption -or $linkProof.q15TableSymbol -or $linkProof.wrapperSymbol)) {
            throw "$profile float baseline unexpectedly includes the Q15 path."
        }

        $buildLogText = Get-Content -LiteralPath $logPath -Raw
        $appPartitionBytes = if ($buildLogText -match 'Smallest app partition is 0x([0-9a-fA-F]+) bytes') { [Convert]::ToInt64($Matches[1], 16) } else { $null }
        $sizeOutput = (& idf.py -C $firmwareRoot -B $buildRoot size 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0) { throw "$profile size report failed." }
        $sizeReportPath = Join-Path $buildRoot 'size.txt'
        $sizeOutput | Set-Content -LiteralPath $sizeReportPath -Encoding utf8
        $imageSize = if ($sizeOutput -match 'Total image size:\s*([\d,]+) bytes') { [int64]($Matches[1] -replace ',', '') } else { $null }
        $flashCodeBytes = if ($sizeOutput -match '(?m)^\|\s*Flash Code\s*\|\s*([\d,]+)') { [int64]($Matches[1] -replace ',', '') } else { $null }
        $flashDataBytes = if ($sizeOutput -match '(?m)^\|\s*Flash Data\s*\|\s*([\d,]+)') { [int64]($Matches[1] -replace ',', '') } else { $null }
        $diram = if ($sizeOutput -match '(?m)^\|\s*DIRAM\s*\|\s*([\d,]+)\s*\|\s*[\d.]+\s*\|\s*([\d,]+)\s*\|\s*([\d,]+)') { @([int64]($Matches[1] -replace ',', ''), [int64]($Matches[2] -replace ',', ''), [int64]($Matches[3] -replace ',', '')) } else { @($null, $null, $null) }
        $iram = if ($sizeOutput -match '(?m)^\|\s*IRAM\s*\|\s*([\d,]+)\s*\|\s*[\d.]+\s*\|\s*([\d,]+)\s*\|\s*([\d,]+)') { @([int64]($Matches[1] -replace ',', ''), [int64]($Matches[2] -replace ',', ''), [int64]($Matches[3] -replace ',', '')) } else { @($null, $null, $null) }
        $componentSizeOutput = (& idf.py -C $firmwareRoot -B $buildRoot size-components 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0) { throw "$profile component-size report failed." }
        $componentSizeReportPath = Join-Path $buildRoot 'size-components.txt'
        $componentSizeOutput | Set-Content -LiteralPath $componentSizeReportPath -Encoding utf8
        $files = [ordered]@{}
        foreach ($entry in @(
            @{ name = 'application'; path = $imagePath },
            @{ name = 'usbDescriptorProof'; path = $descriptorProofPath },
            @{ name = 'bootloader'; path = $bootPath },
            @{ name = 'partitionTable'; path = $partitionPath },
            @{ name = 'elf'; path = $elfPath },
            @{ name = 'map'; path = $mapPath },
            @{ name = 'sdkconfig'; path = $sdkconfigPath },
            @{ name = 'sdkconfigHeader'; path = $sdkconfigHeaderPath },
            @{ name = 'sizeReport'; path = $sizeReportPath },
            @{ name = 'componentSizeReport'; path = $componentSizeReportPath }
        )) {
            $hash = (Get-FileHash -LiteralPath $entry.path -Algorithm SHA256).Hash.ToLowerInvariant()
            $files[$entry.name] = [ordered]@{
                bytes = (Get-Item -LiteralPath $entry.path).Length
                sha256 = $hash
            }
        }

        $receipt = [ordered]@{
            schema = 'techrote.tts-target-build-receipt/v1'
            disposition = 'PASS_BUILD_ONLY'
            physicalExecution = 'NOT-RUN'
            profile = $profile
            engine = $engine
            tanhImplementation = $mode
            generatedUtc = [DateTime]::UtcNow.ToString('o')
            source = [ordered]@{
                candidateCommit = $candidateCommit
                referenceCommit = $referenceCommit
                candidateInputs = [ordered]@{}
                referenceInputs = [ordered]@{}
            }
            sourceDateEpoch = $sourceDateEpoch
            toolchain = [ordered]@{
                espIdfVersion = '5.5.6'
                espIdfCommit = $idfCommit
                xtensaCompiler = $compilerIdentity
                xtensaCompilerSha256 = $compilerSha256
                tinyusbVersion = '0.19.0~3'
                tinyusbComponentHash = $tinyusbHash
            }
            optimizationLinkProof = $linkProof
            sizes = [ordered]@{
                idfReportedImageBytes = $imageSize
                applicationPartitionBytes = $appPartitionBytes
                flashCodeBytes = $flashCodeBytes
                flashDataBytes = $flashDataBytes
                diramUsedBytes = $diram[0]
                diramFreeBytes = $diram[1]
                diramTotalBytes = $diram[2]
                iramUsedBytes = $iram[0]
                iramFreeBytes = $iram[1]
                iramTotalBytes = $iram[2]
            }
            artifacts = $files
        }
        $candidateInputPaths = @(
            'research/tts-target-optimization-001/.gitignore',
            'research/tts-target-optimization-001/firmware/CMakeLists.txt',
            'research/tts-target-optimization-001/firmware/sdkconfig.defaults',
            'research/tts-target-optimization-001/firmware/dependencies.lock',
            'research/tts-target-optimization-001/firmware/main/CMakeLists.txt',
            'research/tts-target-optimization-001/firmware/main/engine_binding.c',
            'research/tts-target-optimization-001/firmware/main/engine_binding_path.h.in',
            'research/tts-target-optimization-001/firmware/main/idf_component.yml',
            'research/tts-target-optimization-001/firmware/tools/build_target_profiles.ps1',
            'research/tts-target-optimization-001/firmware/tools/verify_usb_descriptors.py'
        )
        if ($useQ15) {
            $candidateInputPaths += @(
                'research/tts-target-optimization-001/tanh_q15.c',
                'research/tts-target-optimization-001/tanh_q15.h',
                'research/tts-target-optimization-001/tanh_q15_table.inc'
            )
        }
        foreach ($relativePath in $candidateInputPaths) {
            $absolutePath = Join-Path $repoRoot $relativePath
            if (-not (Test-Path -LiteralPath $absolutePath)) { throw "Candidate input missing: $relativePath" }
            $receipt.source.candidateInputs[$relativePath] = (Get-FileHash -LiteralPath $absolutePath -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        $referenceInputDirs = @(
            (Join-Path $referenceRoot 'support\tts-uac-cdc'),
            (Join-Path $referenceRoot 'support\tts-frontend')
        )
        if ($engine -eq 'microvox') {
            $referenceInputDirs += Join-Path $referenceRoot 'specimens\tts\TTS-01-microvox'
        } else {
            $referenceInputDirs += Join-Path $referenceRoot 'specimens\tts\TTS-02-lpc-speak'
        }
        $referenceInputFiles = @()
        foreach ($directory in $referenceInputDirs) {
            $referenceInputFiles += Get-ChildItem -LiteralPath $directory -Recurse -File | Where-Object {
                $_.Extension -in @('.c', '.h', '.inc')
            }
        }
        $referenceInputFiles += Get-Item -LiteralPath (Join-Path $referenceRoot 'support\tts-uac-cdc\component.cmake')
        foreach ($inputFile in $referenceInputFiles | Sort-Object -Property FullName -Unique) {
            $relativePath = $inputFile.FullName.Substring($referenceRoot.Length + 1).Replace('\', '/')
            $absolutePath = $inputFile.FullName
            $receipt.source.referenceInputs[$relativePath] = (Get-FileHash -LiteralPath $absolutePath -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        $receiptPath = Join-Path $receiptRoot "$profile.json"
        $receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding utf8
        Write-Host "PASS_BUILD_ONLY $profile receipt=$receiptPath"
    }
}
