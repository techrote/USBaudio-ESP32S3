using System.Diagnostics;
using System.Text.Json;
using NAudio.CoreAudioApi;
using NAudio.Wave;

static int Usage()
{
    Console.Error.WriteLine("Usage:\n  UsbAudioCapture --list\n  UsbAudioCapture --probe --device \"exact recording endpoint name\"\n  UsbAudioCapture --device \"exact recording endpoint name\" --mode shared|exclusive --seconds N --output capture.wav [--format mix|pcm16|pcm16-extensible] [--implementation naudio|direct-client]");
    return 2;
}

if (args.Length == 1 && args[0] == "--list")
{
    using var enumerator = new MMDeviceEnumerator();
    var endpoints = enumerator.EnumerateAudioEndPoints(DataFlow.Capture, DeviceState.Active);
    foreach (var endpoint in endpoints)
    {
        using (endpoint)
        {
            var format = endpoint.AudioClient.MixFormat;
            Console.WriteLine($"{endpoint.FriendlyName}\t{format.SampleRate} Hz\t{format.Channels} ch\t{format.Encoding}\t{format.BitsPerSample} bit");
        }
    }
    return 0;
}

string? Option(string name)
{
    var index = Array.IndexOf(args, name);
    return index >= 0 && index + 1 < args.Length ? args[index + 1] : null;
}

if (args.Length == 3 && args[0] == "--probe" && args[1] == "--device")
{
    using var probeEnumerator = new MMDeviceEnumerator();
    var endpoints = probeEnumerator.EnumerateAudioEndPoints(DataFlow.Capture, DeviceState.Active);
    var probeMatches = endpoints.Where(d => string.Equals(d.FriendlyName, args[2], StringComparison.OrdinalIgnoreCase)).ToArray();
    if (probeMatches.Length != 1)
    {
        foreach (var endpoint in endpoints) endpoint.Dispose();
        Console.Error.WriteLine($"Expected one exact active endpoint named '{args[2]}', found {probeMatches.Length}.");
        return 3;
    }
    using var probeEndpoint = probeMatches[0];
    foreach (var other in endpoints.Where(d => !ReferenceEquals(d, probeEndpoint))) other.Dispose();
    using var client = probeEndpoint.AudioClient;
    var probeFormats = new WaveFormat[]
    {
        client.MixFormat,
        new WaveFormat(48000, 16, 2),
        new WaveFormatExtensible(48000, 16, 2),
    };
    var support = new List<object>();
    foreach (var format in probeFormats)
    {
        foreach (var shareMode in new[] { AudioClientShareMode.Shared, AudioClientShareMode.Exclusive })
        {
            try
            {
                support.Add(new { format = format.ToString(), mode = shareMode.ToString(), supported = client.IsFormatSupported(shareMode, format) });
            }
            catch (Exception exception)
            {
                support.Add(new { format = format.ToString(), mode = shareMode.ToString(), supported = false, error = exception.Message });
            }
        }
    }
    Console.WriteLine(JsonSerializer.Serialize(new
    {
        endpointName = probeEndpoint.FriendlyName,
        mixFormat = client.MixFormat.ToString(),
        defaultDevicePeriodMs = client.DefaultDevicePeriod / 10000.0,
        minimumDevicePeriodMs = client.MinimumDevicePeriod / 10000.0,
        formatSupport = support,
    }, new JsonSerializerOptions { WriteIndented = true }));
    return 0;
}

var deviceName = Option("--device");
var modeText = Option("--mode");
var outputPath = Option("--output");
var mode = modeText?.ToLowerInvariant() switch
{
    "shared" => AudioClientShareMode.Shared,
    "exclusive" => AudioClientShareMode.Exclusive,
    _ => (AudioClientShareMode?)null,
};
var defaultEventSync = true;
var eventSync = (Option("--event-sync") ?? defaultEventSync.ToString()).Equals("true", StringComparison.OrdinalIgnoreCase);
var defaultBufferMs = mode == AudioClientShareMode.Exclusive ? 10 : 100;
var bufferMs = int.TryParse(Option("--buffer-ms") ?? defaultBufferMs.ToString(), out var parsedBufferMs) ? parsedBufferMs : 0;
if (deviceName is null || modeText is null || outputPath is null || !int.TryParse(Option("--seconds"), out var seconds) || seconds is < 1 or > 1800)
    return Usage();
if (mode is null || bufferMs is < 1 or > 1000)
    return Usage();
var formatText = (Option("--format") ?? (mode == AudioClientShareMode.Exclusive ? "pcm16" : "mix")).ToLowerInvariant();
var implementation = (Option("--implementation") ?? "naudio").ToLowerInvariant();

using var deviceEnumerator = new MMDeviceEnumerator();
var devices = deviceEnumerator.EnumerateAudioEndPoints(DataFlow.Capture, DeviceState.Active);
var matches = devices.Where(d => string.Equals(d.FriendlyName, deviceName, StringComparison.OrdinalIgnoreCase)).ToArray();
if (matches.Length != 1)
{
    Console.Error.WriteLine($"Expected one exact active capture endpoint named '{deviceName}', found {matches.Length}. Use --list and select explicitly.");
    foreach (var endpoint in devices) endpoint.Dispose();
    return 3;
}

using var selectedDevice = matches[0];
foreach (var endpoint in devices.Where(d => !ReferenceEquals(d, selectedDevice))) endpoint.Dispose();
if (implementation == "direct-client")
{
    if (mode != AudioClientShareMode.Exclusive)
    {
        Console.Error.WriteLine("The direct-client path is an exclusive-mode diagnostic.");
        return Usage();
    }

    WaveFormat directFormat = formatText switch
    {
        "pcm16" => new WaveFormat(48000, 16, 2),
        "pcm16-extensible" => new WaveFormatExtensible(48000, 16, 2),
        _ => throw new ArgumentException("The direct-client path requires pcm16 or pcm16-extensible format."),
    };
    return DirectWasapiCapture.Run(selectedDevice.ID, selectedDevice.FriendlyName, directFormat, bufferMs, seconds, outputPath);
}
if (implementation != "naudio")
    return Usage();

using var capture = new WasapiCapture(selectedDevice, useEventSync: eventSync, audioBufferMillisecondsLength: bufferMs)
{
    ShareMode = mode.Value,
};
if (formatText == "pcm16")
    capture.WaveFormat = new WaveFormat(48000, 16, 2);
else if (formatText == "pcm16-extensible")
    capture.WaveFormat = new WaveFormatExtensible(48000, 16, 2);
else if (formatText != "mix")
    return Usage();

var fullOutputPath = Path.GetFullPath(outputPath);
Directory.CreateDirectory(Path.GetDirectoryName(fullOutputPath)!);
long writtenBytes = 0;
long callbackCount = 0;
long firstDataTimestamp = 0;
long lastDataTimestamp = 0;
Exception? callbackException = null;
var stopped = new TaskCompletionSource<Exception?>(TaskCreationOptions.RunContinuationsAsynchronously);
using var writer = new WaveFileWriter(fullOutputPath, capture.WaveFormat);
capture.DataAvailable += (_, eventArgs) =>
{
    try
    {
        if (Interlocked.CompareExchange(ref firstDataTimestamp, Stopwatch.GetTimestamp(), 0) == 0) { }
        Interlocked.Exchange(ref lastDataTimestamp, Stopwatch.GetTimestamp());
        writer.Write(eventArgs.Buffer, 0, eventArgs.BytesRecorded);
        Interlocked.Add(ref writtenBytes, eventArgs.BytesRecorded);
        Interlocked.Increment(ref callbackCount);
    }
    catch (Exception exception)
    {
        callbackException = exception;
        capture.StopRecording();
    }
};
capture.RecordingStopped += (_, eventArgs) => stopped.TrySetResult(eventArgs.Exception ?? callbackException);

var requestedSeconds = seconds;
var startedAt = DateTimeOffset.UtcNow;
var stopwatch = Stopwatch.StartNew();
Exception? stopException = null;
var recordingStarted = false;
try
{
    capture.StartRecording();
    recordingStarted = true;
    await Task.Delay(TimeSpan.FromSeconds(requestedSeconds));
    capture.StopRecording();
    stopException = await stopped.Task.WaitAsync(TimeSpan.FromSeconds(10));
}
catch (Exception exception)
{
    stopException = exception;
    if (recordingStarted && !stopped.Task.IsCompleted)
    {
        try
        {
            capture.StopRecording();
            await stopped.Task.WaitAsync(TimeSpan.FromSeconds(10));
        }
        catch (Exception stopFailure)
        {
            stopException = new AggregateException(exception, stopFailure);
        }
    }
}
stopwatch.Stop();

var formatDetails = capture.WaveFormat;
var bytesPerFrame = Math.Max(1, formatDetails.BlockAlign);
var capturedFrames = writtenBytes / bytesPerFrame;
var mediaDurationSeconds = (double)capturedFrames / formatDetails.SampleRate;
var receipt = new
{
    tool = "UsbAudioCapture",
    toolVersion = "1.1.0",
    deviceName,
    mode = mode.ToString(),
    requestedFormat = formatText,
    requestedSeconds,
    bufferMilliseconds = bufferMs,
    eventSync,
    hostElapsedSeconds = stopwatch.Elapsed.TotalSeconds,
    startedUtc = startedAt,
    waveFormat = new
    {
        format = formatDetails.ToString(),
        encoding = formatDetails.Encoding.ToString(),
        sampleRate = formatDetails.SampleRate,
        channels = formatDetails.Channels,
        bitsPerSample = formatDetails.BitsPerSample,
        blockAlign = formatDetails.BlockAlign,
    },
    callbackCount,
    bytesWritten = writtenBytes,
    capturedFrames,
    wavDurationSeconds = mediaDurationSeconds,
    callbackDataSpanSeconds = firstDataTimestamp == 0 ? 0 : (double)(lastDataTimestamp - firstDataTimestamp) / Stopwatch.Frequency,
    discontinuities = (string?)null,
    endpointId = (string?)null,
    errorType = stopException?.GetType().Name,
    errorHResult = stopException is null ? (string?)null : $"0x{stopException.HResult:X8}",
    error = stopException?.Message,
    wavPath = Path.GetFileName(fullOutputPath),
};
var receiptPath = Path.ChangeExtension(fullOutputPath, ".receipt.json");
await File.WriteAllTextAsync(receiptPath, JsonSerializer.Serialize(receipt, new JsonSerializerOptions { WriteIndented = true }));
Console.WriteLine(JsonSerializer.Serialize(receipt, new JsonSerializerOptions { WriteIndented = true }));
return stopException is null && writtenBytes > 0 ? 0 : 4;
