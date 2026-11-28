using System.Buffers.Binary;
using System.Diagnostics;
using System.Text.Json;
using HidSharp;
using NAudio.CoreAudioApi;
using NAudio.Wave;

namespace Trn01.Uac;

internal static class Program
{
    private const int SampleRate = 48_000;
    private const int Channels = 2;
    private const int BitsPerSample = 16;
    private const int BlockAlign = Channels * BitsPerSample / 8;
    private const int HidVid = 0x303A;
    private const int HidPid = 0x8001;
    private const int WarmupFrames = SampleRate / 2;
    private const int ProbeFrames = 512;
    private const int CoarseProbeStep = 8;
    private const int ClockProbeIntervalSeconds = 1;
    private const int ClockProbeSearchRadiusFrames = 128;
    private const int InitialCorrelationSearchSeconds = 10;
    private const double MinimumAlignmentCorrelation = 0.7;
    private const int MaximumRunSeconds = 300;

    private static readonly JsonSerializerOptions JsonOptions = new() { WriteIndented = true, PropertyNamingPolicy = JsonNamingPolicy.CamelCase };

    public static async Task<int> Main(string[] args)
    {
        if (!OperatingSystem.IsWindows())
        {
            Console.Error.WriteLine("This qualification utility requires Windows WASAPI.");
            return 2;
        }

        if (args.Length == 0 || args[0] is "help" or "--help" or "-h")
        {
            PrintUsage();
            return 0;
        }

        try
        {
            var options = ParseOptions(args.Skip(1).ToArray());
            return args[0].ToLowerInvariant() switch
            {
                "list" => ListDevices(),
                "probe" => ProbeDevices(),
                "self-check" => SelfCheck(),
                "status" => ReadStatus(options),
                "control" => Control(options),
                "run" => await RunQualification(options, stress: false),
                "stress" => await RunQualification(options, stress: true),
                _ => UnknownCommand(args[0]),
            };
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine(JsonSerializer.Serialize(new { error = ex.Message, type = ex.GetType().Name }, JsonOptions));
            return 1;
        }
    }

    private static int ListDevices()
    {
        using var enumerator = new MMDeviceEnumerator();
        var endpoints = new List<object>();
        AddEndpoints(enumerator, DataFlow.Render, endpoints);
        AddEndpoints(enumerator, DataFlow.Capture, endpoints);

        var hid = DeviceList.Local.GetHidDevices(HidVid, HidPid)
            .Select((device, index) => (object)new
            {
                index,
                vendorId = $"0x{device.VendorID:X4}",
                productId = $"0x{device.ProductID:X4}",
                product = device.GetProductName(),
                serial = device.GetSerialNumber(),
                path = device.DevicePath,
                inputReportLength = device.GetMaxInputReportLength(),
                outputReportLength = device.GetMaxOutputReportLength(),
            }).ToArray();

        Console.WriteLine(JsonSerializer.Serialize(new { endpoints, hidDevices = hid }, JsonOptions));
        return 0;
    }

    private static void AddEndpoints(MMDeviceEnumerator enumerator, DataFlow flow, List<object> results)
    {
        using var devices = enumerator.EnumerateAudioEndPoints(flow, DeviceState.Active);
        foreach (var device in devices)
        {
            using var client = device.CreateAudioClient();
            results.Add(new
            {
                flow = flow.ToString(),
                id = device.ID,
                name = device.FriendlyName,
                state = device.State.ToString(),
                mixFormat = FormatInfo(client.MixFormat),
            });
        }
    }

    private static int ProbeDevices()
    {
        using var enumerator = new MMDeviceEnumerator();
        var format = new WaveFormat(SampleRate, BitsPerSample, Channels);
        var results = new List<object>();
        ProbeFlow(enumerator, DataFlow.Render, format, results);
        ProbeFlow(enumerator, DataFlow.Capture, format, results);
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            requested = new { sampleRate = SampleRate, channels = Channels, bitsPerSample = BitsPerSample, encoding = "PCM" },
            endpoints = results,
            note = "sharedExact is the WASAPI IsFormatSupported S_OK result; sharedClosest is populated when WASAPI reports only a closest shared-mode format. The Windows Audio Engine may still mix/process the accepted client format. Exclusive exact support is the stronger endpoint-format check.",
        }, JsonOptions));
        return 0;
    }

    private static void ProbeFlow(MMDeviceEnumerator enumerator, DataFlow flow, WaveFormat requested, List<object> results)
    {
        using var devices = enumerator.EnumerateAudioEndPoints(flow, DeviceState.Active);
        foreach (var device in devices)
        {
            try
            {
                using var client = device.CreateAudioClient();
                var shared = client.IsFormatSupported(AudioClientShareMode.Shared, requested, out var closestShared);
                var exclusive = client.IsFormatSupported(AudioClientShareMode.Exclusive, requested, out var closestExclusive);
                results.Add(new
                {
                    flow = flow.ToString(),
                    id = device.ID,
                    name = device.FriendlyName,
                    mixFormat = FormatInfo(client.MixFormat),
                    sharedExact = shared,
                    sharedClosest = closestShared is null ? null : FormatInfo(closestShared),
                    exclusiveExact = exclusive,
                    exclusiveClosest = closestExclusive is null ? null : FormatInfo(closestExclusive),
                });
            }
            catch (Exception ex)
            {
                results.Add(new { flow = flow.ToString(), id = device.ID, name = device.FriendlyName, probeError = ex.Message });
            }
        }
    }

    private static object FormatInfo(WaveFormat format) => new
    {
        sampleRate = format.SampleRate,
        channels = format.Channels,
        bitsPerSample = format.BitsPerSample,
        blockAlign = format.BlockAlign,
        encoding = format.Encoding.ToString(),
        detail = format.ToString(),
    };

    private static int SelfCheck()
    {
        const int testFrames = SampleRate * 2;
        const int captureLeadFrames = 12_345;
        var pattern = BuildPattern(testFrames);
        var repeat = BuildPattern(testFrames);
        if (!pattern.AsSpan().SequenceEqual(repeat))
            throw new InvalidOperationException("Host test pattern is not deterministic.");

        var provider = new BufferedPatternProvider(new WaveFormat(SampleRate, BitsPerSample, Channels), pattern);
        var firstChunk = new byte[ProbeFrames * BlockAlign];
        if (provider.Read(firstChunk.AsSpan()) != firstChunk.Length)
            throw new InvalidOperationException("Pattern provider returned a short first chunk.");
        var expectedChunk = ToPcmBytes(pattern[..(ProbeFrames * Channels)]);
        if (!firstChunk.AsSpan().SequenceEqual(expectedChunk))
            throw new InvalidOperationException("Pattern provider PCM bytes do not match the reference samples.");

        var patternFrames = pattern.Length / Channels - WarmupFrames;
        var captureSamples = new short[(captureLeadFrames + patternFrames) * Channels];
        Array.Copy(pattern, WarmupFrames * Channels, captureSamples, captureLeadFrames * Channels, patternFrames * Channels);
        var syntheticCapture = ToPcmBytes(captureSamples);
        var alignment = FindCorrelation(pattern, syntheticCapture);
        if (alignment.CapturedFrameOffset != captureLeadFrames || alignment.Correlation < 0.999)
            throw new InvalidOperationException($"Correlation oracle failed: frame={alignment.CapturedFrameOffset}, corr={alignment.Correlation:F6}");
        var integrityJson = JsonSerializer.SerializeToElement(CompareAlignedSamples(pattern, syntheticCapture, alignment.CapturedFrameOffset), JsonOptions);
        if (integrityJson.GetProperty("mismatchSamples").GetInt64() != 0)
            throw new InvalidOperationException("Digital sample-integrity comparison did not produce an exact match.");
        var driftJson = JsonSerializer.SerializeToElement(EstimateClockDrift(pattern, syntheticCapture, alignment.CapturedFrameOffset, 2), JsonOptions);
        if (driftJson.GetProperty("state").GetString() != "MEASURED_FROM_PCM_CORRELATION" ||
            Math.Abs(driftJson.GetProperty("estimatedRelativeDriftPpm").GetDouble()) > 0.001)
            throw new InvalidOperationException("Synthetic zero-drift oracle did not measure zero relative clock drift.");

        Console.WriteLine(JsonSerializer.Serialize(new
        {
            selfCheck = "PASS",
            hardwareAccessed = false,
            deterministicPattern = true,
            pcmProviderBytesMatchReference = true,
            correlationExpectedOffsetFrames = captureLeadFrames,
            correlationMeasuredOffsetFrames = alignment.CapturedFrameOffset,
            correlation = alignment.Correlation,
            digitalIdentityMismatchSamples = integrityJson.GetProperty("mismatchSamples").GetInt64(),
            zeroClockDriftPpm = driftJson.GetProperty("estimatedRelativeDriftPpm").GetDouble(),
        }, JsonOptions));
        return 0;
    }

    private static int ReadStatus(Dictionary<string, string> options)
    {
        var hid = OpenHid(Option(options, "hid-id"));
        using var hidStream = hid.Stream;
        var status = ReadHidStatus(hidStream, TimeSpan.FromSeconds(3));
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            hidPath = hid.Device.DevicePath,
            status = status.ToObject(),
        }, JsonOptions));
        return 0;
    }

    private static int Control(Dictionary<string, string> options)
    {
        var action = Required(options, "action").ToLowerInvariant();
        byte command;
        byte value;
        switch (action)
        {
            case "mode":
                command = 1;
                value = Required(options, "value").ToLowerInvariant() switch
                {
                    "generated" => 0,
                    "identity" => 1,
                    _ => throw new ArgumentException("mode value must be generated or identity"),
                };
                break;
            case "route":
                command = 2;
                value = Required(options, "value").ToLowerInvariant() switch
                {
                    "identity" => 0,
                    "swap" => 1,
                    "left-to-both" => 2,
                    "right-to-both" => 3,
                    "mono-sum" => 4,
                    _ => throw new ArgumentException("route value must be identity, swap, left-to-both, right-to-both, or mono-sum"),
                };
                break;
            case "gain":
                command = 3;
                value = ParseByte(Required(options, "value"), 100, "gain");
                break;
            case "mute":
                command = 4;
                value = Required(options, "value").ToLowerInvariant() switch
                {
                    "on" or "1" => 1,
                    "off" or "0" => 0,
                    _ => throw new ArgumentException("mute value must be on or off"),
                };
                break;
            case "reset":
                command = 5;
                value = 0;
                break;
            default:
                throw new ArgumentException("action must be mode, route, gain, mute, or reset");
        }

        var hid = OpenHid(Option(options, "hid-id"));
        using var hidStream = hid.Stream;
        SendHidCommand(hidStream, command, value);
        var status = ReadHidStatus(hidStream, TimeSpan.FromSeconds(3));
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            hidPath = hid.Device.DevicePath,
            command = action,
            value = Option(options, "value"),
            status = status.ToObject(),
        }, JsonOptions));
        return 0;
    }

    private static async Task<int> RunQualification(Dictionary<string, string> options, bool stress)
    {
        var renderId = Required(options, "render-id");
        var captureId = Required(options, "capture-id");
        var shareModeText = (Option(options, "mode") ?? "shared").ToLowerInvariant();
        var shareMode = shareModeText switch
        {
            "shared" => AudioClientShareMode.Shared,
            "exclusive" => AudioClientShareMode.Exclusive,
            _ => throw new ArgumentException("mode must be shared or exclusive"),
        };
        var bufferMs = ParseInt(Option(options, "buffer-ms") ?? "40", 1, 2000, "buffer-ms");
        var seconds = ParseInt(Option(options, "seconds") ?? (stress ? "120" : "8"), 2, MaximumRunSeconds, "seconds");
        var outputDirectory = Path.GetFullPath(Option(options, "outdir") ?? Path.Combine("captures", DateTimeOffset.UtcNow.ToString("yyyyMMdd-HHmmss-fff")));
        Directory.CreateDirectory(outputDirectory);

        using var enumerator = new MMDeviceEnumerator();
        using var renderDevice = enumerator.GetDevice(renderId);
        using var captureDevice = enumerator.GetDevice(captureId);
        var hid = OpenHid(Option(options, "hid-id"));
        using var hidStream = hid.Stream;

        SendHidCommand(hidStream, 1, 1); // identity loopback
        SendHidCommand(hidStream, 2, 0); // identity channel route
        SendHidCommand(hidStream, 3, 100); // unity gain
        SendHidCommand(hidStream, 4, 0); // unmuted
        SendHidCommand(hidStream, 5, 0); // fresh counters
        var armedStatus = ReadHidStatus(hidStream, TimeSpan.FromSeconds(3));

        var waveFormat = new WaveFormat(SampleRate, BitsPerSample, Channels);
        var testFrames = checked((seconds + 2) * SampleRate);
        var pattern = BuildPattern(testFrames);
        var source = new BufferedPatternProvider(waveFormat, pattern);
        var captureBytes = new MemoryStream(checked(seconds * SampleRate * BlockAlign));
        var captureBlocks = new List<CaptureBlock>();
        var captureGate = new object();
        long captureFileFrames = 0;
        long captureGaps = 0;
        long captureOverlaps = 0;
        Exception? recordingError = null;
        var stopSignal = new TaskCompletionSource<Exception?>(TaskCreationOptions.RunContinuationsAsynchronously);

        using var recorder = new WasapiRecorderBuilder()
            .WithDevice(captureDevice)
            .WithFormat(waveFormat)
            .WithBufferLength(bufferMs)
            .WithMmcssThreadPriority("Pro Audio")
            .ApplyShareMode(shareMode)
            .Build();

        recorder.RecordingStopped += (_, e) => stopSignal.TrySetResult(e.Exception);
        recorder.DataAvailable += (ReadOnlySpan<byte> data, AudioClientBufferFlags flags, long devicePosition, long qpcPosition) =>
        {
            if (data.Length == 0) return;
            var bytes = data.Length - (data.Length % BlockAlign);
            var frames = bytes / BlockAlign;
            lock (captureGate)
            {
                if (captureBlocks.Count > 0)
                {
                    var previous = captureBlocks[^1];
                    var delta = devicePosition - (previous.DevicePosition + previous.Frames);
                    if (delta > 0) captureGaps += delta;
                    else if (delta < 0) captureOverlaps += -delta;
                }
                captureBlocks.Add(new CaptureBlock(captureFileFrames, devicePosition, frames, qpcPosition, flags.ToString()));
                captureBytes.Write(data[..bytes]);
                captureFileFrames += frames;
            }
        };

        using var player = new WasapiPlayerBuilder()
            .WithDevice(renderDevice)
            .WithLatency(bufferMs)
            .WithMmcssThreadPriority("Pro Audio")
            .ApplyPlayerShareMode(shareMode)
            .Build();
        player.Init(source);

        var captureClientFormat = recorder.WaveFormat;
        var outputClientFormat = player.OutputWaveFormat;
        var playbackTimeline = new List<PlaybackPosition>();
        var timer = Stopwatch.StartNew();

        recorder.StartRecording();
        await Task.Delay(200);
        var playCallQpc = QpcNow100ns();
        player.Play();
        var positionTask = Task.Run(async () =>
        {
            while (timer.Elapsed.TotalSeconds < seconds)
            {
                try
                {
                    var bytes = player.GetPosition();
                    lock (playbackTimeline)
                        playbackTimeline.Add(new PlaybackPosition(bytes / Math.Max(1, outputClientFormat.BlockAlign), QpcNow100ns()));
                }
                catch (Exception) { /* The final device position is also captured below. */ }
                await Task.Delay(2);
            }
        });

        await Task.Delay(TimeSpan.FromSeconds(seconds));
        player.Stop();
        try { recorder.StopRecording(); } catch (Exception ex) { recordingError = ex; }
        try { recordingError ??= await stopSignal.Task.WaitAsync(TimeSpan.FromSeconds(5)); }
        catch (TimeoutException) { recordingError ??= new TimeoutException("WASAPI capture stop callback did not arrive within 5 seconds."); }
        await positionTask;
        var renderedBytes = 0L;
        try { renderedBytes = player.GetPosition(); } catch { }
        var deviceStatus = ReadHidStatus(hidStream, TimeSpan.FromSeconds(3));

        byte[] captureCopy;
        CaptureBlock[] blocksCopy;
        PlaybackPosition[] timelineCopy;
        lock (captureGate)
        {
            captureCopy = captureBytes.ToArray();
            blocksCopy = captureBlocks.ToArray();
        }
        lock (playbackTimeline) timelineCopy = playbackTimeline.ToArray();

        var capturePath = Path.Combine(outputDirectory, "recording-capture.wav");
        var sourcePath = Path.Combine(outputDirectory, "playback-source.wav");
        WritePcm16Wave(capturePath, captureCopy, SampleRate, Channels);
        WritePcm16Wave(sourcePath, ToPcmBytes(pattern), SampleRate, Channels);

        var correlation = FindCorrelation(pattern, captureCopy);
        var alignmentValid = correlation.CapturedFrameOffset >= 0 && Math.Abs(correlation.Correlation) >= MinimumAlignmentCorrelation;
        var alignedCaptureOffset = alignmentValid ? correlation.CapturedFrameOffset : -1;
        var integrity = CompareAlignedSamples(pattern, captureCopy, alignedCaptureOffset);
        var clockDrift = EstimateClockDrift(pattern, captureCopy, alignedCaptureOffset, seconds);
        var captureQpc = alignmentValid ? EstimateCaptureQpc(correlation.CapturedFrameOffset, blocksCopy) : null;
        var signalStartOutputFrame = (long)Math.Round(WarmupFrames * outputClientFormat.SampleRate / (double)SampleRate);
        var renderQpc = alignmentValid ? EstimatePlaybackQpc(signalStartOutputFrame, timelineCopy) : null;
        var latencyMs = captureQpc.HasValue && renderQpc.HasValue
            ? (captureQpc.Value - renderQpc.Value) / 10_000.0
            : (double?)null;

        var result = new
        {
            schema = "trn01-qualification-v1",
            startedUtc = DateTimeOffset.UtcNow,
            host = new { os = Environment.OSVersion.VersionString, runtime = Environment.Version.ToString() },
            operation = stress ? "sustained" : "roundtrip",
            requestedDurationSeconds = seconds,
            windowsShareMode = shareMode.ToString(),
            requestedBufferMs = bufferMs,
            render = new { endpointId = renderDevice.ID, endpointName = renderDevice.FriendlyName, streamFormat = FormatInfo(outputClientFormat) },
            capture = new { endpointId = captureDevice.ID, endpointName = captureDevice.FriendlyName, streamFormat = FormatInfo(captureClientFormat), frames = captureCopy.Length / BlockAlign, devicePositionGaps = captureGaps, devicePositionOverlaps = captureOverlaps, blocks = blocksCopy.Length },
            usbHid = new { path = hid.Device.DevicePath, armed = armedStatus.ToObject(), final = deviceStatus.ToObject() },
            alignment = new
            {
                method = $"{ProbeFrames}-frame stereo PCM sample correlation; source starts at {WarmupFrames} frames ({WarmupFrames * 1000.0 / SampleRate:F2} ms) after playback stream position zero",
                state = alignmentValid ? "ALIGNED" : "LOW_CORRELATION_OR_NOT_FOUND",
                capturedFrameOffset = correlation.CapturedFrameOffset,
                correlation = correlation.Correlation,
                minimumAcceptedCorrelation = MinimumAlignmentCorrelation,
                clockDrift,
                digitalIdentitySampleIntegrity = integrity,
                sourceAndCaptureSampleRatesMatch = outputClientFormat.SampleRate == SampleRate && captureClientFormat.SampleRate == SampleRate,
                estimatedSignalStartOutputFrame = signalStartOutputFrame,
                renderedBytes = renderedBytes,
                playbackPositionSamples = timelineCopy.Length,
                playbackCallQpc100ns = playCallQpc,
                estimatedRenderQpc100ns = renderQpc,
                estimatedCaptureQpc100ns = captureQpc,
                measuredRoundtripLatencyMs = latencyMs,
            },
            discontinuities = new
            {
                usbPlaybackFrames = deviceStatus.PlaybackFrames,
                usbCaptureFrames = deviceStatus.CaptureFrames,
                usbLoopbackUnderflowFrames = deviceStatus.UnderflowFrames,
                usbPlaybackDroppedFrames = deviceStatus.DroppedFrames,
                usbMalformedBytes = deviceStatus.InvalidBytes,
                captureDevicePositionGapFrames = captureGaps,
                captureDevicePositionOverlapFrames = captureOverlaps,
            },
            recordingError = recordingError?.ToString(),
            artifacts = new
            {
                playbackSource = Path.GetFileName(sourcePath),
                recordingCapture = Path.GetFileName(capturePath),
                playbackSha256 = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(sourcePath))).ToLowerInvariant(),
                captureSha256 = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(capturePath))).ToLowerInvariant(),
            },
        };
        var jsonPath = Path.Combine(outputDirectory, "result.json");
        await File.WriteAllTextAsync(jsonPath, JsonSerializer.Serialize(result, JsonOptions));
        Console.WriteLine(JsonSerializer.Serialize(result, JsonOptions));
        Console.WriteLine($"Artifacts: {Path.GetFullPath(jsonPath)}");
        return recordingError is null ? 0 : 3;
    }

    private static short[] BuildPattern(int totalFrames)
    {
        var samples = new short[checked(totalFrames * Channels)];
        uint leftState = 0x1ACEB00C;
        uint rightState = 0x91E10DA5;
        for (var frame = WarmupFrames; frame < totalFrames; frame++)
        {
            samples[frame * 2] = NextNoise(ref leftState);
            samples[frame * 2 + 1] = NextNoise(ref rightState);
        }
        return samples;
    }

    private static short NextNoise(ref uint state)
    {
        var x = state;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        state = x;
        return (short)(((int)(x >> 16) - 32768) / 5);
    }

    private static CorrelationResult FindCorrelation(short[] source, byte[] capture)
    {
        var captureFrames = capture.Length / BlockAlign;
        if (captureFrames < ProbeFrames) return new CorrelationResult(-1, 0);
        var searchEnd = Math.Min(captureFrames - ProbeFrames, InitialCorrelationSearchSeconds * SampleRate);
        var best = new CorrelationResult(-1, double.NegativeInfinity);
        for (var offset = 0; offset <= searchEnd; offset++)
        {
            var normalized = CorrelateAt(source, capture, WarmupFrames, offset, CoarseProbeStep);
            if (best.CapturedFrameOffset < 0 || Math.Abs(normalized) > Math.Abs(best.Correlation))
                best = new CorrelationResult(offset, normalized);
        }

        var refined = new CorrelationResult(-1, double.NegativeInfinity);
        var start = Math.Max(0, (int)best.CapturedFrameOffset - CoarseProbeStep + 1);
        var end = Math.Min(searchEnd, (int)best.CapturedFrameOffset + CoarseProbeStep - 1);
        for (var offset = start; offset <= end; offset++)
        {
            var normalized = CorrelateAt(source, capture, WarmupFrames, offset, 1);
            if (refined.CapturedFrameOffset < 0 || Math.Abs(normalized) > Math.Abs(refined.Correlation))
                refined = new CorrelationResult(offset, normalized);
        }
        return refined;
    }

    private static double CorrelateAt(short[] source, byte[] capture, int sourceStartFrame, int captureStartFrame, int step)
    {
        var dot = 0.0;
        var sourceEnergy = 0.0;
        var captureEnergy = 0.0;
        for (var i = 0; i < ProbeFrames; i += step)
        {
            var sourceIndex = (sourceStartFrame + i) * Channels;
            var captureIndex = (captureStartFrame + i) * BlockAlign;
            var left = (short)(capture[captureIndex] | (capture[captureIndex + 1] << 8));
            var right = (short)(capture[captureIndex + 2] | (capture[captureIndex + 3] << 8));
            var sourceLeft = source[sourceIndex];
            var sourceRight = source[sourceIndex + 1];
            dot += sourceLeft * (double)left + sourceRight * (double)right;
            sourceEnergy += sourceLeft * (double)sourceLeft + sourceRight * (double)sourceRight;
            captureEnergy += left * (double)left + right * (double)right;
        }
        return sourceEnergy == 0 || captureEnergy == 0 ? 0 : dot / Math.Sqrt(sourceEnergy * captureEnergy);
    }

    private static object CompareAlignedSamples(short[] source, byte[] capture, long capturedFrameOffset)
    {
        var captureFrames = capture.Length / BlockAlign;
        if (capturedFrameOffset < 0 || capturedFrameOffset >= captureFrames)
            return new { comparedFrames = 0L, comparedSamples = 0L, exactSamples = 0L, mismatchSamples = 0L, maxAbsErrorLsb = 0, rmsErrorLsb = (double?)null, unmatchedSourceFrames = source.Length / Channels - WarmupFrames };

        var availableSourceFrames = source.Length / Channels - WarmupFrames;
        var comparedFrames = Math.Min(availableSourceFrames, captureFrames - capturedFrameOffset);
        long comparedSamples = 0;
        long exactSamples = 0;
        long sumSquaredError = 0;
        var maxAbsError = 0;
        for (long frame = 0; frame < comparedFrames; frame++)
        {
            for (var channel = 0; channel < Channels; channel++)
            {
                var expected = source[((int)frame + WarmupFrames) * Channels + channel];
                var byteIndex = checked((int)((capturedFrameOffset + frame) * BlockAlign + channel * sizeof(short)));
                var actual = (short)(capture[byteIndex] | (capture[byteIndex + 1] << 8));
                var error = Math.Abs((int)actual - expected);
                comparedSamples++;
                if (error == 0) exactSamples++;
                sumSquaredError += (long)error * error;
                if (error > maxAbsError) maxAbsError = error;
            }
        }
        return new
        {
            comparedFrames,
            comparedSamples,
            exactSamples,
            mismatchSamples = comparedSamples - exactSamples,
            exactSampleFraction = comparedSamples == 0 ? 0 : exactSamples / (double)comparedSamples,
            maxAbsErrorLsb = maxAbsError,
            rmsErrorLsb = comparedSamples == 0 ? (double?)null : Math.Sqrt(sumSquaredError / (double)comparedSamples),
            unmatchedSourceFrames = availableSourceFrames - comparedFrames,
            unmatchedCaptureFramesAfterAlignment = captureFrames - capturedFrameOffset - comparedFrames,
            captureFramesBeforeAlignment = capturedFrameOffset,
        };
    }

    private static object EstimateClockDrift(short[] source, byte[] capture, long initialCaptureOffset, int requestedSeconds)
    {
        var captureFrames = capture.Length / BlockAlign;
        if (initialCaptureOffset < 0 || initialCaptureOffset >= captureFrames)
            return new { state = "UNAVAILABLE", reason = "No initial PCM correlation was found.", points = Array.Empty<object>() };

        var points = new List<ClockDriftPoint>();
        var priorCaptureOffset = initialCaptureOffset;
        for (var elapsed = 0; elapsed < requestedSeconds; elapsed += ClockProbeIntervalSeconds)
        {
            var sourceStartFrame = WarmupFrames + elapsed * SampleRate;
            var center = elapsed == 0 ? initialCaptureOffset : priorCaptureOffset + SampleRate * ClockProbeIntervalSeconds;
            var radius = elapsed == 0 ? 0 : ClockProbeSearchRadiusFrames;
            var first = Math.Max(0, center - radius);
            var last = Math.Min(captureFrames - ProbeFrames, center + radius);
            if (first > last || sourceStartFrame + ProbeFrames > source.Length / Channels) break;

            var best = new CorrelationResult(-1, double.NegativeInfinity);
            for (var captureOffset = first; captureOffset <= last; captureOffset++)
            {
                var normalized = CorrelateAt(source, capture, sourceStartFrame, (int)captureOffset, 1);
                if (best.CapturedFrameOffset < 0 || Math.Abs(normalized) > Math.Abs(best.Correlation))
                    best = new CorrelationResult(captureOffset, normalized);
            }
            if (best.CapturedFrameOffset < 0 || Math.Abs(best.Correlation) < MinimumAlignmentCorrelation) break;

            var delta = best.CapturedFrameOffset - (initialCaptureOffset + elapsed * SampleRate);
            points.Add(new ClockDriftPoint(elapsed, sourceStartFrame, best.CapturedFrameOffset, delta, best.Correlation));
            priorCaptureOffset = best.CapturedFrameOffset;
        }

        if (points.Count < 2)
            return new { state = "INSUFFICIENT_CAPTURE", points };

        var meanX = points.Average(p => (double)p.ElapsedSeconds);
        var meanY = points.Average(p => (double)p.DeltaFramesFromNominal);
        var numerator = points.Sum(p => (p.ElapsedSeconds - meanX) * (p.DeltaFramesFromNominal - meanY));
        var denominator = points.Sum(p => Math.Pow(p.ElapsedSeconds - meanX, 2));
        var slopeFramesPerSecond = denominator == 0 ? 0 : numerator / denominator;
        return new
        {
            state = "MEASURED_FROM_PCM_CORRELATION",
            method = "one 512-frame correlation window per second; each window searches within 128 frames of the prior offset advanced by 48,000 frames",
            estimatedRelativeDriftFramesPerSecond = slopeFramesPerSecond,
            estimatedRelativeDriftPpm = slopeFramesPerSecond / SampleRate * 1_000_000,
            points,
        };
    }

    private static long? EstimateCaptureQpc(long capturedFrameOffset, CaptureBlock[] blocks)
    {
        foreach (var block in blocks)
        {
            var withinBlock = capturedFrameOffset - block.FileFrameStart;
            if (withinBlock >= 0 && withinBlock < block.Frames)
                return block.QpcPosition100ns + (long)(withinBlock * 10_000_000.0 / SampleRate);
        }
        return null;
    }

    private static long? EstimatePlaybackQpc(long sourceFrame, PlaybackPosition[] positions)
    {
        for (var i = 1; i < positions.Length; i++)
        {
            var before = positions[i - 1];
            var after = positions[i];
            if (before.Frame <= sourceFrame && after.Frame >= sourceFrame && after.Frame > before.Frame)
            {
                var ratio = (sourceFrame - before.Frame) / (double)(after.Frame - before.Frame);
                return before.QpcPosition100ns + (long)((after.QpcPosition100ns - before.QpcPosition100ns) * ratio);
            }
        }
        return null;
    }

    private static void WritePcm16Wave(string path, byte[] data, int sampleRate, short channels)
    {
        using var stream = File.Create(path);
        using var writer = new BinaryWriter(stream);
        var blockAlign = (short)(channels * sizeof(short));
        writer.Write("RIFF"u8);
        writer.Write(checked(36 + data.Length));
        writer.Write("WAVE"u8);
        writer.Write("fmt "u8);
        writer.Write(16);
        writer.Write((short)1);
        writer.Write(channels);
        writer.Write(sampleRate);
        writer.Write(sampleRate * blockAlign);
        writer.Write(blockAlign);
        writer.Write((short)16);
        writer.Write("data"u8);
        writer.Write(data.Length);
        writer.Write(data);
    }

    private static long QpcNow100ns() =>
        (long)(Stopwatch.GetTimestamp() * (10_000_000.0 / Stopwatch.Frequency));

    private static byte[] ToPcmBytes(short[] samples)
    {
        var bytes = new byte[checked(samples.Length * sizeof(short))];
        for (var i = 0; i < samples.Length; i++)
            BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(i * 2, 2), samples[i]);
        return bytes;
    }

    private static (HidDevice Device, HidStream Stream) OpenHid(string? selectedPath)
    {
        var devices = DeviceList.Local.GetHidDevices(HidVid, HidPid).ToArray();
        if (devices.Length == 0)
            throw new InvalidOperationException($"No TRN-01 HID interface (VID 0x{HidVid:X4}, PID 0x{HidPid:X4}) is present. The firmware must be running and enumerated first.");
        var device = selectedPath is null
            ? devices.Length == 1 ? devices[0] : throw new ArgumentException("Multiple TRN-01 HID interfaces found; provide --hid-id with the exact path from list.")
            : devices.SingleOrDefault(d => string.Equals(d.DevicePath, selectedPath, StringComparison.OrdinalIgnoreCase))
                ?? throw new ArgumentException("--hid-id did not match a currently enumerated TRN-01 HID interface.");
        if (!device.TryOpen(out var stream) || stream is null)
            throw new IOException($"Could not open the selected HID interface: {device.DevicePath}");
        stream.ReadTimeout = 3000;
        stream.WriteTimeout = 3000;
        return (device, stream);
    }

    private static void SendHidCommand(HidStream stream, byte command, byte value)
    {
        // Report ID 1 plus the eight-byte output payload. TinyUSB receives the payload without the ID.
        var report = new byte[9];
        report[0] = 1;
        report[1] = command;
        report[2] = value;
        stream.Write(report, 0, report.Length);
    }

    private static HidStatus ReadHidStatus(HidStream stream, TimeSpan timeout)
    {
        var priorTimeout = stream.ReadTimeout;
        stream.ReadTimeout = checked((int)timeout.TotalMilliseconds);
        try
        {
            var report = stream.Read();
            var start = report.Length >= 41 && report[0] == 2 ? 1 : 0;
            if (report.Length - start < 36)
                throw new IOException($"Short HID status report: received {report.Length} bytes.");
            var bytes = report.AsSpan(start);
            return new HidStatus(
                BinaryPrimitives.ReadUInt32LittleEndian(bytes[0..4]),
                BinaryPrimitives.ReadUInt32LittleEndian(bytes[4..8]),
                BinaryPrimitives.ReadUInt32LittleEndian(bytes[8..12]),
                BinaryPrimitives.ReadUInt32LittleEndian(bytes[12..16]),
                BinaryPrimitives.ReadUInt32LittleEndian(bytes[16..20]),
                BinaryPrimitives.ReadUInt32LittleEndian(bytes[20..24]),
                BinaryPrimitives.ReadUInt16LittleEndian(bytes[24..26]),
                BinaryPrimitives.ReadUInt16LittleEndian(bytes[26..28]),
                bytes[28], bytes[29], bytes[30], bytes[31], bytes[32], bytes[33],
                BinaryPrimitives.ReadUInt16LittleEndian(bytes[34..36]));
        }
        finally { stream.ReadTimeout = priorTimeout; }
    }

    private static Dictionary<string, string> ParseOptions(string[] args)
    {
        var values = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        for (var i = 0; i < args.Length; i++)
        {
            if (!args[i].StartsWith("--", StringComparison.Ordinal) || i + 1 >= args.Length)
                throw new ArgumentException($"Expected --option value near '{args[i]}'.");
            values[args[i][2..]] = args[++i];
        }
        return values;
    }

    private static string Required(Dictionary<string, string> options, string name) =>
        Option(options, name) is { Length: > 0 } value ? value : throw new ArgumentException($"Missing required --{name}.");

    private static string? Option(Dictionary<string, string> options, string name) => options.TryGetValue(name, out var value) ? value : null;

    private static int ParseInt(string text, int min, int max, string name)
    {
        if (!int.TryParse(text, out var value) || value < min || value > max)
            throw new ArgumentException($"--{name} must be an integer in {min}..{max}.");
        return value;
    }

    private static byte ParseByte(string text, byte max, string name)
    {
        if (!byte.TryParse(text, out var value) || value > max)
            throw new ArgumentException($"--{name} must be an integer in 0..{max}.");
        return value;
    }

    private static int UnknownCommand(string command)
    {
        Console.Error.WriteLine($"Unknown command '{command}'.");
        PrintUsage();
        return 2;
    }

    private static void PrintUsage()
    {
        Console.WriteLine("TRN-01 Windows UAC utility (WASAPI PCM16/48k, USB VID 303A PID 8001)");
        Console.WriteLine("  trn01-uac list");
        Console.WriteLine("  trn01-uac probe");
        Console.WriteLine("  trn01-uac self-check");
        Console.WriteLine("  trn01-uac status [--hid-id <exact HID path>]");
        Console.WriteLine("  trn01-uac control --action mode|route|gain|mute|reset [--value ...] [--hid-id <exact HID path>]");
        Console.WriteLine("  trn01-uac run --render-id <MMDevice ID> --capture-id <MMDevice ID> [--mode shared|exclusive] [--buffer-ms 40] [--seconds 8] [--outdir captures/run]");
        Console.WriteLine("  trn01-uac stress --render-id <MMDevice ID> --capture-id <MMDevice ID> [--mode shared|exclusive] [--buffer-ms 40] [--seconds 120]");
        Console.WriteLine("Run uses the selected device-to-host capture endpoint, not Windows system loopback capture.");
    }

    private sealed class BufferedPatternProvider(WaveFormat waveFormat, short[] samples) : IWaveProvider
    {
        private int _samplePosition;
        public WaveFormat WaveFormat { get; } = waveFormat;
        public int Read(Span<byte> buffer)
        {
            var availableBytes = (samples.Length - _samplePosition) * sizeof(short);
            var bytesToCopy = Math.Min(buffer.Length, availableBytes);
            bytesToCopy -= bytesToCopy % BlockAlign;
            var sampleCount = bytesToCopy / sizeof(short);
            for (var i = 0; i < sampleCount; i++)
                BinaryPrimitives.WriteInt16LittleEndian(buffer.Slice(i * 2, 2), samples[_samplePosition + i]);
            _samplePosition += sampleCount;
            return bytesToCopy;
        }
        public int Read(byte[] buffer, int offset, int count)
        {
            var availableBytes = (samples.Length - _samplePosition) * sizeof(short);
            var bytesToCopy = Math.Min(count, availableBytes);
            bytesToCopy -= bytesToCopy % BlockAlign;
            var sampleCount = bytesToCopy / sizeof(short);
            for (var i = 0; i < sampleCount; i++)
                BinaryPrimitives.WriteInt16LittleEndian(buffer.AsSpan(offset + i * 2, 2), samples[_samplePosition + i]);
            _samplePosition += sampleCount;
            return bytesToCopy;
        }
    }

    private readonly record struct CorrelationResult(long CapturedFrameOffset, double Correlation);
    private readonly record struct ClockDriftPoint(int ElapsedSeconds, long SourceFrame, long CapturedFrameOffset, long DeltaFramesFromNominal, double Correlation);
    private readonly record struct CaptureBlock(long FileFrameStart, long DevicePosition, int Frames, long QpcPosition100ns, string Flags);
    private readonly record struct PlaybackPosition(long Frame, long QpcPosition100ns);
    private readonly record struct HidStatus(uint PlaybackFrames, uint CaptureFrames, uint GeneratedFrames, uint UnderflowFrames,
        uint DroppedFrames, uint InvalidBytes, ushort RingMinFrames, ushort RingMaxFrames,
        byte Mode, byte Route, byte GainLevel, byte Muted, byte UsbFlags, byte Version, ushort RingNowFrames)
    {
        public object ToObject() => new
        {
            playbackFrames = PlaybackFrames,
            captureFrames = CaptureFrames,
            generatedFrames = GeneratedFrames,
            loopbackUnderflowFrames = UnderflowFrames,
            playbackDroppedFrames = DroppedFrames,
            malformedBytes = InvalidBytes,
            ringMinFrames = RingMinFrames,
            ringMaxFrames = RingMaxFrames,
            ringCurrentFrames = RingNowFrames,
            mode = Mode == 1 ? "identity" : "generated",
            route = Route,
            gainLevel = GainLevel,
            muted = Muted != 0,
            usbMounted = (UsbFlags & 1) != 0,
            usbSuspended = (UsbFlags & 2) != 0,
            playbackActive = (UsbFlags & 4) != 0,
            captureActive = (UsbFlags & 8) != 0,
            version = Version,
        };
    }
}

internal static class WasapiBuilderExtensions
{
    public static WasapiRecorderBuilder ApplyShareMode(this WasapiRecorderBuilder builder, AudioClientShareMode mode) =>
        mode == AudioClientShareMode.Exclusive ? builder.WithExclusiveMode() : builder.WithSharedMode();

    public static WasapiPlayerBuilder ApplyPlayerShareMode(this WasapiPlayerBuilder builder, AudioClientShareMode mode) =>
        mode == AudioClientShareMode.Exclusive ? builder.WithExclusiveMode() : builder.WithSharedMode();
}
