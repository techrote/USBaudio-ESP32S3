using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.Json;
using NAudio.CoreAudioApi;
using NAudio.Wave;

internal static class DirectWasapiCapture
{
    private sealed record DevicePositionGap(long PacketNumber, long ExpectedPosition, long ActualPosition, long DifferenceFrames, long QpcPosition, int PacketFrames, string Flags);

    public static int Run(string endpointId, string endpointName, WaveFormat format, int bufferMilliseconds, int seconds, string outputPath)
    {
        var exitCode = 4;
        Exception? threadFailure = null;
        var thread = new Thread(() =>
        {
            try
            {
                exitCode = RunSta(endpointId, endpointName, format, bufferMilliseconds, seconds, outputPath);
            }
            catch (Exception exception)
            {
                threadFailure = exception;
            }
        })
        {
            Name = "Direct WASAPI exclusive capture (STA)",
        };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        if (threadFailure is null)
            return exitCode;

        Console.Error.WriteLine($"Direct WASAPI worker failed: {threadFailure.GetType().Name}: {threadFailure.Message}");
        return 4;
    }

    private static int RunSta(string endpointId, string endpointName, WaveFormat format, int bufferMilliseconds, int seconds, string outputPath)
    {
        var fullOutputPath = Path.GetFullPath(outputPath);
        Directory.CreateDirectory(Path.GetDirectoryName(fullOutputPath)!);
        long bytesWritten = 0;
        long packetCount = 0;
        long silentPacketCount = 0;
        long discontinuityPacketCount = 0;
        long timestampErrorPacketCount = 0;
        long devicePositionGapCount = 0;
        long eventTimeoutCount = 0;
        long? expectedDevicePosition = null;
        long? firstDevicePosition = null;
        long? lastDevicePositionEnd = null;
        long? firstQpcPosition = null;
        long? lastQpcPosition = null;
        var devicePositionGapDetails = new List<DevicePositionGap>();
        int? bufferFrames = null;
        long? defaultPeriodTicks = null;
        long? minimumPeriodTicks = null;
        long? requestedPeriodTicks = null;
        string? errorType = null;
        string? error = null;
        int? errorHResult = null;
        var startedAt = DateTimeOffset.UtcNow;
        var stopwatch = Stopwatch.StartNew();

        using var writer = new WaveFileWriter(fullOutputPath, format);
        using var enumerator = new MMDeviceEnumerator();
        using var endpoint = enumerator.GetDevice(endpointId);
        using var client = endpoint.AudioClient;
        EventWaitHandle? readyEvent = null;
        AudioCaptureClient? captureClient = null;
        var streamStarted = false;
        try
        {
            defaultPeriodTicks = client.DefaultDevicePeriod;
            minimumPeriodTicks = client.MinimumDevicePeriod;
            requestedPeriodTicks = checked(bufferMilliseconds * 10_000L);
            client.Initialize(
                AudioClientShareMode.Exclusive,
                AudioClientStreamFlags.EventCallback,
                requestedPeriodTicks.Value,
                requestedPeriodTicks.Value,
                format,
                Guid.Empty);

            bufferFrames = client.BufferSize;
            readyEvent = new EventWaitHandle(false, EventResetMode.AutoReset);
            client.SetEventHandle(readyEvent.SafeWaitHandle.DangerousGetHandle());
            captureClient = client.AudioCaptureClient;
            client.Start();
            streamStarted = true;

            var deadline = Stopwatch.GetTimestamp() + (long)(seconds * (double)Stopwatch.Frequency);
            var waitMilliseconds = Math.Clamp(bufferMilliseconds * 3, 30, 500);
            while (Stopwatch.GetTimestamp() < deadline)
            {
                if (!readyEvent.WaitOne(waitMilliseconds))
                {
                    eventTimeoutCount++;
                    continue;
                }

                var framesAvailable = captureClient.GetNextPacketSize();
                while (framesAvailable > 0)
                {
                    var data = captureClient.GetBuffer(out var frames, out var flags, out var devicePosition, out var qpcPosition);
                    try
                    {
                        var byteCount = checked(frames * format.BlockAlign);
                        var block = new byte[byteCount];
                        if ((flags & AudioClientBufferFlags.Silent) != 0)
                        {
                            silentPacketCount++;
                        }
                        else if (byteCount > 0)
                        {
                            Marshal.Copy(data, block, 0, byteCount);
                        }

                        if ((flags & AudioClientBufferFlags.DataDiscontinuity) != 0)
                            discontinuityPacketCount++;
                        if ((flags & AudioClientBufferFlags.TimestampError) != 0)
                            timestampErrorPacketCount++;

                        if ((flags & AudioClientBufferFlags.TimestampError) == 0)
                        {
                            firstDevicePosition ??= devicePosition;
                            if (expectedDevicePosition.HasValue && devicePosition != expectedDevicePosition.Value)
                            {
                                devicePositionGapCount++;
                                if (devicePositionGapDetails.Count < 100)
                                {
                                    devicePositionGapDetails.Add(new DevicePositionGap(
                                        packetCount + 1,
                                        expectedDevicePosition.Value,
                                        devicePosition,
                                        devicePosition - expectedDevicePosition.Value,
                                        qpcPosition,
                                        frames,
                                        flags.ToString()));
                                }
                            }
                            expectedDevicePosition = devicePosition + frames;
                            lastDevicePositionEnd = expectedDevicePosition;
                        }

                        firstQpcPosition ??= qpcPosition;
                        lastQpcPosition = qpcPosition;
                        writer.Write(block, 0, block.Length);
                        bytesWritten += block.Length;
                        packetCount++;
                    }
                    finally
                    {
                        captureClient.ReleaseBuffer(frames);
                    }

                    framesAvailable = captureClient.GetNextPacketSize();
                }
            }
        }
        catch (Exception exception)
        {
            errorType = exception.GetType().Name;
            error = exception.Message;
            errorHResult = exception.HResult;
        }
        finally
        {
            if (streamStarted)
            {
                try { client.Stop(); }
                catch (Exception exception) when (error is not null) { _ = exception; }
            }
            captureClient?.Dispose();
            readyEvent?.Dispose();
        }

        stopwatch.Stop();
        var receipt = new
        {
            tool = "UsbAudioCapture",
            toolVersion = "1.1.0-direct-client",
            apiPath = "NAudio AudioClient / IAudioClient direct calls on an STA thread",
            endpointName,
            mode = "Exclusive",
            requestedFormat = format.ToString(),
            requestedSeconds = seconds,
            eventSync = true,
            bufferMilliseconds,
            defaultDevicePeriodTicks = defaultPeriodTicks,
            minimumDevicePeriodTicks = minimumPeriodTicks,
            requestedPeriodTicks,
            bufferFrames,
            comApartment = "STA",
            hostElapsedSeconds = stopwatch.Elapsed.TotalSeconds,
            startedUtc = startedAt,
            waveFormat = new
            {
                format = format.ToString(),
                encoding = format.Encoding.ToString(),
                sampleRate = format.SampleRate,
                channels = format.Channels,
                bitsPerSample = format.BitsPerSample,
                blockAlign = format.BlockAlign,
            },
            packetCount,
            bytesWritten,
            capturedFrames = bytesWritten / Math.Max(1, format.BlockAlign),
            wavDurationSeconds = bytesWritten / (double)Math.Max(1, format.BlockAlign) / format.SampleRate,
            silentPacketCount,
            discontinuityPacketCount,
            timestampErrorPacketCount,
            devicePositionGapCount,
            devicePositionGapDetails,
            firstDevicePosition,
            lastDevicePositionEnd,
            eventTimeoutCount,
            firstQpcPosition,
            lastQpcPosition,
            errorType,
            errorHResult = errorHResult is null ? null : $"0x{errorHResult.Value:X8}",
            error,
            wavPath = Path.GetFileName(fullOutputPath),
        };
        var receiptPath = Path.ChangeExtension(fullOutputPath, ".receipt.json");
        File.WriteAllText(receiptPath, JsonSerializer.Serialize(receipt, new JsonSerializerOptions { WriteIndented = true }));
        Console.WriteLine(JsonSerializer.Serialize(receipt, new JsonSerializerOptions { WriteIndented = true }));
        return error is null && bytesWritten > 0 ? 0 : 4;
    }
}
