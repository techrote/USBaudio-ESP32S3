# USB-AUDIO-JOINT-RECOVERED-002 — Draft/HOLD

This is the exact independently replayed recovered-input offline owner evaluator, not a recovery of the historical cumulative or joint ZIP. This directory preserves the unchanged assembler and both executed receipts. It does not embed the large archive or donor binaries. No firmware, transport, or source pins have been moved.

## Reproduce

Use the three exact donor ZIPs supplied in the preceding Population and Speech worker deliveries. Authenticate the complete SHA-256 values in author-receipt.json, not just names. Recovered population input is distinct from the historical cumulative archive; exact speech and Windows inputs retain their historical identity. The assembler refuses other inputs and existing output files.

From Python 3.13.5 / zlib 1.3.1, run in a directory containing the three donor archives:

    python assemble.py --population USBaudio-cumulative-recovered-HOLD.zip --speech TTS-corrected-HOLD.zip --windows USBaudio-Windows-evaluator-001-HOLD.zip --out USBaudio-joint-recovered-002-HOLD.zip

Allow the command to finish; discard any partial archive after failure. The expected complete ZIP is 424551992 bytes, SHA-256 fa1c95473d5319ac65bd74708f46ff915b287278360e2a4560cc38e419536e6c. A different digest is not accepted as this exact candidate. Archive bytes depend on compression implementation, and the assembler embeds its own exact source bytes. Preserve LF line endings of assemble.py.

Population author evidence: https://github.com/techrote/USBaudio-ESP32S3/pull/38#issuecomment-7332989429

Independent Speech replay: https://github.com/techrote/USBaudio-ESP32S3/pull/38#issuecomment-7333105818

## Windows owner operation (combined extraction still NOT-RUN)

On Windows 11, use a short fresh local folder on an ordinary writable volume. Check the ZIP with Get-FileHash -Algorithm SHA256 before extracting. In PowerShell:

    $zip = (Resolve-Path '.\USBaudio-joint-recovered-002-HOLD.zip').Path
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'fa1c95473d5319ac65bd74708f46ff915b287278360e2a4560cc38e419536e6c') { throw 'Wrong archive' }
    $dest = Join-Path (Get-Location) 'USB joint 002'
    if (Test-Path -LiteralPath $dest) { throw 'Use a fresh directory' }
    Expand-Archive -LiteralPath $zip -DestinationPath $dest -ErrorAction Stop
    $manifest = Join-Path $dest 'SHA256SUMS'
    $entries = @(Get-Content -LiteralPath $manifest -Encoding UTF8)
    if ($entries.Count -ne 1668) { throw 'Wrong manifest count' }
    foreach ($row in $entries) {
      if ($row -notmatch '^([a-f0-9]{64})  (.+)$') { throw 'Malformed manifest' }
      $hash = $Matches[1]; $relative = $Matches[2]
      $path = Join-Path $dest $relative
      if ((Get-FileHash -LiteralPath $path -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant() -ne $hash) { throw "Mismatch: $relative" }
    }
    if (@(Get-ChildItem -LiteralPath $dest -Recurse -Force -File).Count -ne 1669) { throw 'Wrong inventory' }
    Start-Process (Join-Path $dest 'index.html')

These are manual extraction instructions, not a new Windows execution receipt. Start with low listening volume; use attenuated previews first. Original diagnostic WAVs may be full-scale. The Windows companion's START-HERE.md describes its existing offline recorder and replay procedures. Its original exact archive references remain historical. No flash, driver changes, or device mutation are needed for this offline gallery.

## Evidence boundary

Author and independent replay agree byte-for-byte; 1562 donor files are preserved, 1669 files extracted, and 253 original/253 preview recordings are included. Independent replay checked all 150 speech preview pairs. Windows native compact companion evidence is separate: https://github.com/techrote/USBaudio-ESP32S3/pull/38#issuecomment-7330680010 (historical hosted job FAIL retained).

Combined Windows extraction, actual listening, physical USB enumeration, sustained streaming, latency, deployment and release are NOT-RUN/HOLD. Formal promotion remains owner/independent decision. Do not interpret the 22 retained firmware profiles as newly built or physically tested. No automatic merge.
