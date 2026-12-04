# USB Audio Capture utility

Small Windows recorder for physical USB Audio Class endpoint qualification. It uses NAudio/WASAPI and the installed Windows class driver. It does not install a driver, alter Windows audio defaults, or select a device implicitly.

Build with the .NET 8 SDK:

```powershell
dotnet restore --locked-mode
dotnet build --no-restore -c Release
```

List active capture endpoints and their Windows mix formats:

```powershell
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --list
```

Capture from an explicitly named endpoint in shared mode:

```powershell
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --device "Microphone (Audio control)" --mode shared --seconds 30 --output .\evidence\capture-shared.wav
```

Repeat with `--mode exclusive` as a separate trial. Exclusive capture defaults to the direct-client implementation; shared capture defaults to NAudio. `--list` prints active endpoint IDs for local exact selection. If a friendly name is duplicated, pass `--device-id` rather than selecting by name. Verify the selected endpoint's PnP parent before physical qualification. Capture receipts omit endpoint IDs.

For exclusive capture, the direct-client path calls NAudio's `AudioClient`/`IAudioClient` API on one dedicated MTA thread and records native packet positions/flags. It uses the requested buffer duration as both exclusive buffer duration and device period for event-driven capture, retrying an aligned-size response with a fresh client. The API thread creates, initializes, starts, services, stops and disposes its own WASAPI objects. The drain calls `GetBuffer` until it returns zero frames; it never calls `GetNextPacketSize`, which Microsoft documents as shared-mode only. `AUDCLNT_E_BUFFER_ERROR` is counted and waits for another service pass; device invalidation and resource errors remain failures. The tool copies packets into a bounded, preallocated memory buffer and releases the native lease before any file writing. It then writes both a WAVE file and raw PCM, hashes the PCM and emits the receipt. The capture storage is capped at 512 MiB. The receipt omits the endpoint ID; identify the selected endpoint by its exact name and separately verify its PnP parent before physical qualification. Example:

```powershell
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --device "Microphone (Audio control)" --mode exclusive --implementation direct-client --format pcm16-extensible --buffer-ms 10 --seconds 15 --output .\evidence\capture-exclusive-direct-client.wav
```

### Frame-index diagnostic capture

The R3 firmware has an opt-in diagnostic build that replaces the musical renderer with a stereo PCM16 frame sequence and CRC-8. It is intended to distinguish real sample loss or corruption from Windows packet-position accounting. The sequence fills both 16-bit channels with pseudorandom-looking full-range values and is **not safe to monitor audibly**. Use exclusive capture, do not enable host playback/monitoring, and restore the ordinary R3 profile after the diagnostic campaign.

The offline analyzer verifies modulo wrap, checks a bounded 64-frame reorder window, counts exact missing runs in CRC-valid sequence data (including 480 and 2,880 frames), detects recent duplicates and sequence resets, and counts CRC-invalid frames as corrupted. A corrupted frame's sequence attribution is ambiguous, so `ambiguousCorruptFrames` remains explicit and only the residual forward gap is added to `missingFrames`; in that case `missingFrames` is a conservative lower bound and the oracle fails. This prevents one CRC failure from cascading into false missing-frame counts while preserving evidence of corruption. Its first observed valid sequence index may be nonzero so capture can begin midstream; the receipt preserves that index. A sequence `PASS` means the captured PCM frames are internally consecutive from the first observed valid index. It does not prove that no samples were lost before capture began or after it ended.

Build the diagnostic profile from an ESP-IDF 5.5.6 shell at the repository root:

```bash
R3_FIRMWARE="$PWD/specimens/synth/SYN-PHY-001-pm-uac/firmware-r3"
export SDKCONFIG_DEFAULTS="$R3_FIRMWARE/sdkconfig.defaults;$R3_FIRMWARE/sdkconfig.diagnostic.defaults"
idf.py -C "$R3_FIRMWARE" -B "$R3_FIRMWARE/build-diagnostic" -D "SDKCONFIG=$R3_FIRMWARE/sdkconfig.diagnostic" set-target esp32s3
idf.py -C "$R3_FIRMWARE" -B "$R3_FIRMWARE/build-diagnostic" -D "SDKCONFIG=$R3_FIRMWARE/sdkconfig.diagnostic" reconfigure
grep -Fx 'CONFIG_SYN_R3_DIAGNOSTIC_SEQUENCE=y' "$R3_FIRMWARE/sdkconfig.diagnostic"
idf.py -C "$R3_FIRMWARE" -B "$R3_FIRMWARE/build-diagnostic" -D "SDKCONFIG=$R3_FIRMWARE/sdkconfig.diagnostic" build
```

The profile uses the same endpoint and callback transport as the musical R3 build; it does not change descriptors or add a host control interface. Flash only after identifying the allocated target board and preserving its current recovery path. The current source/host changes have not yet been flashed or physically exercised.

On Windows, list active endpoints, verify the intended device's PnP parent, and select its exact MMDevice ID privately. Do not publish the identifier in a receipt or PR. Capture and analyze with:

```powershell
UsbAudioCapture.exe --device-id '<private exact capture MMDevice ID>' --mode exclusive --format pcm16 --implementation direct-client --buffer-ms 10 --seconds 300 --sequence-oracle true --strict-continuity true --output .\evidence\r3-sequence-5min.wav
UsbAudioCapture.exe --analyze-sequence .\evidence\r3-sequence-5min.raw
```

The direct recorder retains a WAVE, raw PCM and JSON receipt. Strict frame-count qualification permits a shortfall no larger than one negotiated WASAPI buffer, capped at 10 ms of audio; the receipt records the requested frames, tolerance and minimum accepted frames. The strict gate also verifies that the captured byte length encodes exactly the reported number of complete frames. A strict `PASS` additionally requires zero device-position gaps/overlaps, WASAPI discontinuity/timestamp/buffer errors, silent packets, host service deadline misses and event timeouts, no recorder exception, and a passing source-sequence/CRC oracle. Receipt schemas are versioned when their fields change: current direct capture is `usb-audio-capture-direct-v4`, sequence analysis is `usb-audio-continuity-oracle-analysis-v2`, and offline self-check is `usb-audio-capture-self-check-v4`. The standalone recording disposition only reports that usable files were written; it never overrides a failed strict outcome. The offline `--self-check` injects one-frame, 480-frame and 2,880-frame sequence losses, duplicates, adjacent reorder, sequence-bit and CRC-byte corruption, corruption at modulo wrap, consecutive corrupted frames, corruption plus true loss, corrupted duplicate slots, reorder-window drain after a corrupt bridge, channel swap, truncation, reset, insufficient duration, inconsistent/empty capture payloads, each strict verdict counter, event timeout and missing/failed sequence-oracle outcomes. It checks actual modulo wrap and verifies endpoint-selection rejection for missing IDs, mismatched names, playback endpoints, inactive endpoints and ambiguous duplicate names. It is a host test and does not establish a physical result.

This path does not change endpoint settings. A successful initialization is required before samples can be captured. `--strict-continuity true` returns `FAIL` for insufficient captured frames, position gaps/overlaps, WASAPI discontinuity/timestamp/buffer errors, silent packets or host service deadline misses. Without `--sequence-oracle true`, strict disposition is `INCONCLUSIVE`; with it, the PCM frame-index/CRC result must also pass, and any event wait timeout prevents strict `PASS`. The frame-count shortfall allowance is one negotiated buffer, capped at 10 ms, and is recorded explicitly in each receipt. A continuous device-position result is explicitly **not** a source-sequence PCM oracle. Default diagnostic capture reports `outcome: NOT-RUN` while retaining the recording disposition and metadata.

Probe one explicitly selected active endpoint's exact format support and device periods:

```powershell
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --probe --device "Microphone (Audio control)"
```

Shared mode defaults to the Windows endpoint mix format and a 100 ms capture buffer. Exclusive mode defaults to stereo PCM16 at 48 kHz and a 10 ms event-driven buffer, matching the Windows endpoint's reported default period and the specimen's USB Audio Class descriptor. `--format pcm16-extensible` requests a WAVEFORMATEXTENSIBLE PCM16 stream. Set `--event-sync false` to request polling capture, or `--buffer-ms N` to change the recorder buffer for a controlled comparison. A failed exclusive initialization is written to the receipt as a failed trial with its HRESULT.

`analyze_capture.py` is a separate descriptive WAV parser. It bounds RIFF chunks, rejects malformed or empty files with structured `FAIL` JSON and a nonzero exit, and compares frame count against `--expected-seconds` with a default 10 ms tolerance. An expected-duration mismatch is `FAIL` and exits nonzero; otherwise the analysis outcome is `INCONCLUSIVE` because the tool does not test continuity. Its file/format, silence and clipping fields are not a strict continuity verdict: they do not establish WASAPI continuity, source-sequence integrity or the recorder's host scheduling counters. Those remain the responsibility of the .NET strict capture receipt and sequence oracle. Run its regression suite with `python tools/usb_audio_capture/tests/run_tests.py --json-output <path>` after installing `tools/usb_audio_capture/requirements.txt`.
