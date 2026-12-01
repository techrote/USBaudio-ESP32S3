using NAudio.Wave;

if (args.Length != 3 || (args[2] != "pcm16" && args[2] != "pcm16-extensible"))
    throw new ArgumentException("Usage: UsbAudioCapture <raw> <wav> <pcm16|pcm16-extensible>");
byte[] captureStorage = File.ReadAllBytes(args[0]);
if (captureStorage.Length == 0 || captureStorage.Length % 4 != 0 || captureStorage.Length > 4 * 1024 * 1024)
    throw new ArgumentException("Bounded whole-frame synthetic PCM required");
if (File.Exists(args[1]))
    throw new IOException("Refusing to overwrite WAV");
WaveFormat format = args[2] == "pcm16" ? new WaveFormat(48000, 16, 2) : new WaveFormatExtensible(48000, 16, 2);
// Same format construction and writer call as pinned recorder; no audio-device API.
using (var writer = new WaveFileWriter(args[1], format))
    writer.Write(captureStorage, 0, captureStorage.Length);
