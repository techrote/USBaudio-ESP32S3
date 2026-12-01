# TTS NAudio offline custody witness — Draft/HOLD

Population owns full recorder source/build/self-check. This independent Speech witness
reuses the exact Population evaluator 003 project and package lock from
ea93e190af561bb8da392eec797ddfd7b70a2ed4 (project 8bc06dc235da6ea166721e6e6463b9fb7b5ba1ce,
lock 7ff00eef6cccbc548c50576f90956a4122d2a038). No changes to either donor.
The pinned recorder Program.cs uses new WaveFormat(48000,16,2) for pcm16
and WaveFormatExtensible for pcm16-extensible. DirectWasapiCapture.cs writes
the same captureStorage range to raw and WaveFileWriter. The independent
Program.cs only writes supplied bounded PCM bytes, never opens an audio device.

On Windows with .NET 8 SDK, Python and Node, from this directory:
```
dotnet restore UsbAudioCapture.csproj --locked-mode
dotnet build UsbAudioCapture.csproj -c Release --no-restore
python qualify_naudio.py bin/Release/net8.0-windows/UsbAudioCapture.dll writer-evidence result.json
```
Use a new writer-evidence directory. The wrapper injects actual NAudio writing at
only the pinned synthetic full-paired fixture's WAV creation boundary; its
48 controls and all production gates remain unchanged. All 20 expected WAV
writes are authenticated, four extra whole-frame block-boundary writes
are compared against their raw payload, and an actual extensible-format output
must be refused by the existing strict PCM-only witness. Expected denominator
25 writer calls, 24 PCM16 writes, one extensible refusal, 48 fixture controls.
No pass until actual execution. Preserve returned WAVs, raw files, hashes,
locked build/runtime logs and result; this is offline writer compatibility,
not native recorder compilation or self-check, physical enumeration, capture,
USB continuity, timing, intelligibility or firmware identity. No device access,
flashing, release or merge. Independent acceptance HOLD.
