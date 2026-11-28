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

Repeat with `--mode exclusive` as a separate trial. The utility writes the captured stream in the format exposed by WASAPI and a JSON receipt next to the WAV. The receipt records bytes, frames, duration, event count, and format. It deliberately omits Windows endpoint IDs; callers must choose the exact active endpoint name and verify its PnP parent before physical qualification.

Probe one explicitly selected active endpoint's exact format support and device periods:

```powershell
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --probe --device "Microphone (Audio control)"
```

Shared mode defaults to the Windows endpoint mix format and a 100 ms capture buffer. Exclusive mode defaults to stereo PCM16 at 48 kHz and a 10 ms event-driven buffer, matching the Windows endpoint's reported default period and the specimen's USB Audio Class descriptor. `--format pcm16-extensible` requests a WAVEFORMATEXTENSIBLE PCM16 stream. Set `--event-sync false` to request polling capture, or `--buffer-ms N` to change the recorder buffer for a controlled comparison. A failed exclusive initialization is written to the receipt as a failed trial with its HRESULT.
