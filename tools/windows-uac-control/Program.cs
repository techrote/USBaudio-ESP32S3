using System.Buffers.Binary;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using HidSharp;
using NAudio.CoreAudioApi;
using NAudio.CoreAudioApi.Interfaces;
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
    private const long CriticalEventWindowFirstWaitIndex = 9_996;
    private const int CriticalEventWindowSampleCount = 9;
    private const int CoarseProbeStep = 8;
    private const int ClockProbeIntervalSeconds = 1;
    private const int ClockProbeSearchRadiusFrames = 128;
    private const int InitialCorrelationSearchSeconds = 10;
    private const double MinimumAlignmentCorrelation = 0.7;
    private const int MaximumRunSeconds = 1_800;
    private const int HidStatusPayloadLength = 48;
    private const int HidPerformancePayloadLength = 60;
    private const int HidCallbackInterarrivalPayloadLength = 60;
    private const int HidCallbackInterarrivalReportLength = HidCallbackInterarrivalPayloadLength + 1;
    private const int HidCallbackBoundaryPayloadLength = 60;
    private const int HidCallbackBoundaryReportLength = HidCallbackBoundaryPayloadLength + 1;
    private const byte HidStatusReportId = 2;
    private const byte HidPerformanceReportId = 3;
    private const byte HidCallbackInterarrivalReportId = 4;
    private const byte HidCallbackBoundaryReportId = 5;
    private const byte HidCommandReportId = 1;
    private const byte HidCallbackInterarrivalPreviousVersion = 1;
    private const byte HidCallbackInterarrivalVersion = 2;
    private const byte HidCallbackInterarrivalVersion1AllowedFlags = 0x93;
    private const byte HidCallbackInterarrivalAllowedFlags = 0xB3;
    private const byte HidCallbackInterarrivalSaturatedFlag = 1 << 4;
    private const byte HidCallbackInterarrivalAmbiguousFlag = 1 << 5;
    private const byte HidCallbackInterarrivalCrossCoreFlag = 1 << 7;
    private const int HidCallbackInterarrivalSampleRateHz = SampleRate;
    private const byte HidCallbackBoundaryVersion = 1;
    private const byte HidCallbackBoundaryAllowedFlags = 0xF3;
    private const byte HidCallbackBoundarySaturatedFlag = 1 << 4;
    private const byte HidCallbackBoundaryAmbiguousFlag = 1 << 5;
    private const byte HidCallbackBoundaryGenerationMismatchFlag = 1 << 6;
    private const byte HidCallbackBoundaryCrossCoreFlag = 1 << 7;
    private const int HidCallbackBoundarySampleRateHz = SampleRate;
    private const int HidAckTimeoutMs = 3000;
    private const int WasapiBufferErrorHresult = unchecked((int)0x88890018);

    private static readonly PropertyKey DeviceContainerIdKey = new(new Guid("8C7ED206-3F8A-4827-B3AB-AE9E1FAEFC6C"), 2);
    private static readonly Guid HidInterfaceGuid = new("4D1E55B2-F16F-11CF-88CB-001111000030");
    private static readonly DevPropKey DevNodeContainerIdKey = new(new Guid("8C7ED206-3F8A-4827-B3AB-AE9E1FAEFC6C"), 2);

    private static readonly JsonSerializerOptions JsonOptions = new() { WriteIndented = true, PropertyNamingPolicy = JsonNamingPolicy.CamelCase };
    private static readonly int?[] CallbackUtilizationBucketUpperBoundsPermille = [100, 250, 500, 750, 1_000, 1_500, 2_000, null];
    private static readonly ushort[] CallbackInterarrivalBucketUpperBoundsPermille = [750, 900, 975, 1_025, 1_100, 1_500, 2_000];
    private static readonly ushort[] CallbackBoundaryBucketUpperBoundsPermille = [100, 250, 500, 750, 1_000, 1_500, 2_000];
    private static readonly short[] SoftClipTable = Enumerable.Range(0, 257)
        .Select(index => SoftClipTableValue(index * 128)).ToArray();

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
                "perf" => ReadPerformance(options),
                "control" => Control(options),
                "capture" => await CaptureGenerated(options),
                "run" => await RunQualification(options, stress: false),
                "stress" => await RunQualification(options, stress: true),
                _ => UnknownCommand(args[0]),
            };
        }
        catch (Exception ex)
        {
            var code = ex is ArgumentException ? 2 : 1;
            Console.Error.WriteLine(JsonSerializer.Serialize(new { outcome = "NOT-RUN", exitCode = code, errorType = ex.GetType().Name, hresult = $"0x{ex.HResult:X8}" }, JsonOptions));
            return code;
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
                path = device.DevicePath,
                inputReportLength = device.GetMaxInputReportLength(),
                outputReportLength = device.GetMaxOutputReportLength(),
                featureReportLength = device.GetMaxFeatureReportLength(),
            }).ToArray();

        Console.WriteLine(JsonSerializer.Serialize(new { endpoints, hidDevices = hid }, JsonOptions));
        return 0;
    }

    private static void AddEndpoints(MMDeviceEnumerator enumerator, DataFlow flow, List<object> results)
    {
        using var devices = enumerator.EnumerateAudioEndPoints(flow, DeviceState.Active);
        var selectionIndex = 0;
        foreach (var device in devices)
        {
            using var client = device.CreateAudioClient();
            results.Add(new
            {
                flow = flow.ToString(),
                selectionIndex = selectionIndex++,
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
        var selectionIndex = 0;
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
                    selectionIndex,
                    mixFormat = FormatInfo(client.MixFormat),
                    sharedExact = shared,
                    sharedClosest = closestShared is null ? null : FormatInfo(closestShared),
                    exclusiveExact = exclusive,
                    exclusiveClosest = closestExclusive is null ? null : FormatInfo(closestExclusive),
                });
            }
            catch (Exception ex)
            {
                results.Add(new { flow = flow.ToString(), selectionIndex, probeError = ex.GetType().Name });
            }
            selectionIndex++;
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

    private enum CapturePacketDisposition { Empty, PacketAvailable, Invalid }

    private static CapturePacketDisposition ClassifyCapturePacket(int frameCount) =>
        frameCount == 0 ? CapturePacketDisposition.Empty :
        frameCount > 0 ? CapturePacketDisposition.PacketAvailable : CapturePacketDisposition.Invalid;

    private static bool IsRetryableCaptureBufferError(int hresult) => hresult == WasapiBufferErrorHresult;

    private static int SelfCheck()
    {
        if (!ExclusiveEventWasapiCapture.HistogramRangeSelfCheck())
            throw new InvalidOperationException("Exclusive WASAPI histograms did not cover packets beyond a 10 ms request.");

        var emptyPacketDisposition = ClassifyCapturePacket(0);
        var packetDisposition = ClassifyCapturePacket(48);
        var invalidPacketDisposition = ClassifyCapturePacket(-1);
        var retryableBufferError = IsRetryableCaptureBufferError(WasapiBufferErrorHresult);
        var invalidatedDeviceIsFatal = !IsRetryableCaptureBufferError(unchecked((int)0x88890004));
        if (emptyPacketDisposition != CapturePacketDisposition.Empty ||
            packetDisposition != CapturePacketDisposition.PacketAvailable ||
            invalidPacketDisposition != CapturePacketDisposition.Invalid ||
            !retryableBufferError || !invalidatedDeviceIsFatal)
            throw new InvalidOperationException("Exclusive WASAPI capture buffer outcomes were not classified safely.");

        const int testFrames = SampleRate * 2;
        const int captureLeadFrames = 12_345;
        var pattern = BuildPattern(testFrames);
        var repeat = BuildPattern(testFrames);
        if (!pattern.AsSpan().SequenceEqual(repeat))
            throw new InvalidOperationException("Host test pattern is not deterministic.");
        var waveshaperReference = ApplyDeviceProcessingReference(pattern, "waveshaper");
        var delayReference = ApplyDeviceProcessingReference(pattern, "delay");
        if (waveshaperReference.AsSpan().SequenceEqual(pattern) || delayReference.AsSpan().SequenceEqual(pattern))
            throw new InvalidOperationException("DSP reference processors did not transform the deterministic source.");
        var delayImpulse = new short[(5760 + 1) * Channels];
        delayImpulse[0] = 16000;
        var delayImpulseReference = ApplyDeviceProcessingReference(delayImpulse, "delay");
        if (delayImpulseReference[0] != 12000 || delayImpulseReference[5760 * Channels] != 4000)
            throw new InvalidOperationException("The delay reference did not produce its immediate dry and 120 ms echo taps.");
        short[] controlInput = [1000, -2000, -32768, 32767];
        var swapReference = ApplyDeviceOutputControlsReference(controlInput, 1, 100, false);
        var leftReference = ApplyDeviceOutputControlsReference(controlInput, 2, 100, false);
        var rightReference = ApplyDeviceOutputControlsReference(controlInput, 3, 100, false);
        var monoReference = ApplyDeviceOutputControlsReference(controlInput, 4, 100, false);
        var gainReference = ApplyDeviceOutputControlsReference(controlInput, 0, 50, false);
        var muteReference = ApplyDeviceOutputControlsReference(controlInput, 0, 100, true);
        if (!swapReference.AsSpan().SequenceEqual(new short[] { -2000, 1000, 32767, -32768 }) ||
            !leftReference.AsSpan().SequenceEqual(new short[] { 1000, 1000, -32768, -32768 }) ||
            !rightReference.AsSpan().SequenceEqual(new short[] { -2000, -2000, 32767, 32767 }) ||
            !monoReference.AsSpan().SequenceEqual(new short[] { -500, -500, 0, 0 }) ||
            !gainReference.AsSpan().SequenceEqual(new short[] { 56, -112, -1843, 1842 }) ||
            muteReference.Any(sample => sample != 0))
            throw new InvalidOperationException("Host route, gain, or mute reference failed representative stereo vectors.");
        foreach (var reference in new[] { waveshaperReference, delayReference })
        {
            var referenceBytes = ToPcmBytes(reference);
            var referenceAlignment = FindCorrelation(reference, referenceBytes);
            var referenceIntegrity = CompareAlignedSamples(reference, referenceBytes, referenceAlignment.CapturedFrameOffset);
            if (referenceAlignment.CapturedFrameOffset != WarmupFrames || referenceIntegrity.MismatchSamples != 0)
                throw new InvalidOperationException("A transformed PCM oracle failed its deterministic exact comparison.");
        }

        var provider = new BufferedPatternProvider(new WaveFormat(SampleRate, BitsPerSample, Channels), pattern);
        provider.StartDiagnostics(QpcNow100ns(), 40);
        var firstChunk = new byte[ProbeFrames * BlockAlign];
        if (provider.Read(firstChunk.AsSpan()) != firstChunk.Length)
            throw new InvalidOperationException("Pattern provider returned a short first chunk.");
        var expectedChunk = ToPcmBytes(pattern[..(ProbeFrames * Channels)]);
        if (!firstChunk.AsSpan().SequenceEqual(expectedChunk))
            throw new InvalidOperationException("Pattern provider PCM bytes do not match the reference samples.");
        if (provider.DiagnosticReadCalls != 1 || provider.DiagnosticFramesReturned != ProbeFrames ||
            provider.DiagnosticShortReadCalls != 0)
            throw new InvalidOperationException("Playback provider diagnostics did not account for its deterministic first PCM read.");

        var patternFrames = pattern.Length / Channels - WarmupFrames;
        var captureSamples = new short[(captureLeadFrames + patternFrames) * Channels];
        Array.Copy(pattern, WarmupFrames * Channels, captureSamples, captureLeadFrames * Channels, patternFrames * Channels);
        var syntheticCapture = ToPcmBytes(captureSamples);
        var alignment = FindCorrelation(pattern, syntheticCapture);
        if (alignment.CapturedFrameOffset != captureLeadFrames || alignment.Correlation < 0.999)
            throw new InvalidOperationException($"Correlation oracle failed: frame={alignment.CapturedFrameOffset}, corr={alignment.Correlation:F6}");
        var integrity = CompareAlignedSamples(pattern, syntheticCapture, alignment.CapturedFrameOffset);
        if (integrity.MismatchSamples != 0 || integrity.ComparedFrames != pattern.Length / Channels - WarmupFrames)
            throw new InvalidOperationException("Digital sample-integrity comparison did not produce an exact match.");
        var drift = EstimateClockDrift(pattern, syntheticCapture, alignment.CapturedFrameOffset, 2);
        if (drift.State != "MEASURED_FROM_PCM_CORRELATION" || Math.Abs(drift.EstimatedRelativeDriftPpm ?? double.MaxValue) > 0.001)
            throw new InvalidOperationException("Synthetic zero-drift oracle did not measure zero relative clock drift.");

        var syntheticCaptureFrames = syntheticCapture.Length / BlockAlign;
        var continuousBlock = new CaptureBlock(0, 0, 0, syntheticCaptureFrames,
            syntheticCapture.Length, 0, 0, 0);
        var positionAligned = CompareAlignedCaptureBlocks(pattern, syntheticCapture,
            [continuousBlock], drift.Points, testFrames);
        if (positionAligned.MismatchSamples != 0 || positionAligned.ComparedFrames != patternFrames)
            throw new InvalidOperationException($"Device-position-aligned integrity failed on a continuous exact capture: compared={positionAligned.ComparedFrames}, expected={patternFrames}, mismatches={positionAligned.MismatchSamples}, alignedBlocks={positionAligned.AlignedCaptureBlocks}, unalignedBlocks={positionAligned.UnalignedCaptureBlocks}.");

        const int syntheticGapFrames = 17;
        var syntheticGapAt = captureLeadFrames + ProbeFrames + 8;
        var gappedCapture = syntheticCapture;
        for (var i = 0; i < syntheticGapFrames; i++)
            gappedCapture = DeleteStereoFrame(gappedCapture, syntheticGapAt);
        var gappedFrameCount = gappedCapture.Length / BlockAlign;
        var framesBeforeGap = syntheticGapAt;
        var framesAfterGap = gappedFrameCount - framesBeforeGap;
        var gappedBlocks = new[]
        {
            new CaptureBlock(0, 0, 0, framesBeforeGap, framesBeforeGap * BlockAlign, 0, 0, 0),
            new CaptureBlock(framesBeforeGap, framesBeforeGap * BlockAlign,
                framesBeforeGap + syntheticGapFrames, framesAfterGap, framesAfterGap * BlockAlign, 0, 0, 0),
        };
        var gappedAlignment = FindCorrelation(pattern, gappedCapture);
        var gappedDrift = EstimateClockDrift(pattern, gappedCapture, gappedAlignment.CapturedFrameOffset,
            2, gappedBlocks, gappedAlignment.Correlation);
        var gappedIntegrity = CompareAlignedCaptureBlocks(pattern, gappedCapture,
            gappedBlocks, gappedDrift.Points, testFrames);
        var reportedGapFrames = gappedBlocks[1].DevicePosition -
                                (gappedBlocks[0].DevicePosition + gappedBlocks[0].Frames);
        if (gappedAlignment.CapturedFrameOffset != captureLeadFrames || gappedIntegrity.MismatchSamples != 0 ||
            gappedIntegrity.ComparedFrames != patternFrames - syntheticGapFrames ||
            reportedGapFrames != syntheticGapFrames)
            throw new InvalidOperationException("Capture-file gap was not excluded from sample comparison and retained as a device-position discontinuity.");

        const int largeGapFrames = 480;
        const int largeDevicePositionGapFrames = 960;
        var largeGappedCapture = syntheticCapture;
        for (var i = 0; i < largeGapFrames; i++)
            largeGappedCapture = DeleteStereoFrame(largeGappedCapture, syntheticGapAt);
        var largeGapFrameCount = largeGappedCapture.Length / BlockAlign;
        var largeGapFramesAfter = largeGapFrameCount - framesBeforeGap;
        var largeGapBlocks = new[]
        {
            new CaptureBlock(0, 0, 0, framesBeforeGap, framesBeforeGap * BlockAlign, 0, 0, 0),
            new CaptureBlock(framesBeforeGap, framesBeforeGap * BlockAlign,
                framesBeforeGap + largeDevicePositionGapFrames, largeGapFramesAfter, largeGapFramesAfter * BlockAlign, 0, 0, 0),
        };
        var largeGapAlignment = FindCorrelation(pattern, largeGappedCapture);
        var partialClockDrift = EstimateClockDrift(pattern, largeGappedCapture,
            largeGapAlignment.CapturedFrameOffset, 2, largeGapBlocks, largeGapAlignment.Correlation);
        var partialClockDriftReported = partialClockDrift.State == "PARTIAL_MEASUREMENT" &&
            partialClockDrift.RequestedPoints == 2 && partialClockDrift.Points.Length == 1;
        if (!partialClockDriftReported)
            throw new InvalidOperationException($"A clock-drift estimate truncated by a capture-position jump was not marked partial: state={partialClockDrift.State}, requested={partialClockDrift.RequestedPoints}, observed={partialClockDrift.Points.Length}, alignment={largeGapAlignment.CapturedFrameOffset}, reason={partialClockDrift.Reason ?? "none"}.");

        const int hiddenSourceDropFrames = 1;
        var hiddenDropAt = captureLeadFrames + ProbeFrames + 8;
        var hiddenDropCapture = syntheticCapture;
        for (var i = 0; i < hiddenSourceDropFrames; i++)
            hiddenDropCapture = DeleteStereoFrame(hiddenDropCapture, hiddenDropAt);
        var hiddenDropFramesBefore = hiddenDropAt;
        var hiddenDropFramesAfter = hiddenDropCapture.Length / BlockAlign - hiddenDropFramesBefore;
        var hiddenDropBlocks = new[]
        {
            new CaptureBlock(0, 0, 0, hiddenDropFramesBefore, hiddenDropFramesBefore * BlockAlign, 0, 0, 0),
            new CaptureBlock(hiddenDropFramesBefore, hiddenDropFramesBefore * BlockAlign,
                hiddenDropFramesBefore, hiddenDropFramesAfter, hiddenDropFramesAfter * BlockAlign, 0, 0, 0),
        };
        var hiddenDropIntegrity = CompareAlignedCaptureBlocks(pattern, hiddenDropCapture,
            hiddenDropBlocks, drift.Points, testFrames);
        if (hiddenDropIntegrity.MismatchSamples == 0)
            throw new InvalidOperationException("A missing source frame with continuous WASAPI device positions was hidden by block re-alignment.");

        var corruptCapture = (byte[])syntheticCapture.Clone();
        corruptCapture[(captureLeadFrames + ProbeFrames + 3) * BlockAlign] ^= 0x01;
        var corruptIntegrity = CompareAlignedSamples(pattern, corruptCapture, captureLeadFrames);
        if (corruptIntegrity.MismatchSamples == 0)
            throw new InvalidOperationException("Corrupt PCM negative check was not rejected.");

        var swappedCapture = SwapStereoFrames(syntheticCapture);
        var swappedAlignment = FindCorrelation(pattern, swappedCapture);
        var swappedIntegrity = CompareAlignedSamples(pattern, swappedCapture, captureLeadFrames);
        if (Math.Abs(swappedAlignment.Correlation) >= MinimumAlignmentCorrelation && swappedIntegrity.MismatchSamples == 0)
            throw new InvalidOperationException("Channel-swap negative check was not rejected.");

        var truncatedCapture = syntheticCapture[..(100 * BlockAlign)];
        if (FindCorrelation(pattern, truncatedCapture).CapturedFrameOffset >= 0)
            throw new InvalidOperationException("Truncated-capture negative check was not rejected.");

        var shortCaptureSamples = new short[(captureLeadFrames + 2_000) * Channels];
        Array.Copy(pattern, WarmupFrames * Channels, shortCaptureSamples, captureLeadFrames * Channels, 2_000 * Channels);
        var shortCapture = ToPcmBytes(shortCaptureSamples);
        var shortAlignment = FindCorrelation(pattern, shortCapture);
        var shortIntegrity = CompareAlignedSamples(pattern, shortCapture, shortAlignment.CapturedFrameOffset);
        var tooShortOutcome = EvaluateCaptureOutcome(true,
            shortAlignment.CapturedFrameOffset >= 0 && Math.Abs(shortAlignment.Correlation) >= MinimumAlignmentCorrelation,
            shortIntegrity.ComparedFrames, 10_000, shortAlignment.Correlation, shortIntegrity, false, false);
        if (tooShortOutcome != "FAIL")
            throw new InvalidOperationException("Insufficient-capture negative check did not produce FAIL.");

        var partialFrameCapture = syntheticCapture[..^1];
        if (!HasIncompleteStereoFrame(partialFrameCapture) ||
            EvaluateCaptureOutcome(true, true, integrity.ComparedFrames, integrity.ComparedFrames, alignment.Correlation, integrity, false, HasIncompleteStereoFrame(partialFrameCapture)) != "FAIL")
            throw new InvalidOperationException("Non-frame-aligned truncated capture negative check was not rejected.");

        var positionBlocksWithEmptyCallback = new[]
        {
            new CaptureBlock(0, 0, 100, 20, 20 * BlockAlign, 0, 1, 0),
            new CaptureBlock(20, 20 * BlockAlign, 0, 0, 0, 0, 0, 0),
            new CaptureBlock(20, 20 * BlockAlign, 120, 20, 20 * BlockAlign, 0, 2, 0),
        };
        var emptyCallbackContinuity = MeasureCaptureDevicePositionContinuity(positionBlocksWithEmptyCallback);
        var brokenPositionContinuity = MeasureCaptureDevicePositionContinuity(new[]
        {
            positionBlocksWithEmptyCallback[0],
            positionBlocksWithEmptyCallback[2] with { DevicePosition = 121 },
            positionBlocksWithEmptyCallback[2] with { DevicePosition = 140 },
        });
        if (emptyCallbackContinuity.Gaps != 0 || emptyCallbackContinuity.Overlaps != 0 ||
            brokenPositionContinuity.Gaps != 1 || brokenPositionContinuity.Overlaps != 1)
            throw new InvalidOperationException("Empty WASAPI callbacks must not create position faults, while real gaps and overlaps remain detectable.");

        var generatedNoiseReference = BuildDeterministicGeneratedNoise(2_048);
        var generatedNoiseCapture = new byte[checked(37 * BlockAlign + generatedNoiseReference.Length)];
        generatedNoiseReference.CopyTo(generatedNoiseCapture, 37 * BlockAlign);
        var generatedNoiseIntegrity = CompareDeterministicGeneratedNoise(generatedNoiseCapture, 100);
        var corruptedGeneratedNoise = (byte[])generatedNoiseCapture.Clone();
        corruptedGeneratedNoise[(37 + 1_000) * BlockAlign] ^= 0x01;
        var corruptedGeneratedNoiseIntegrity = CompareDeterministicGeneratedNoise(corruptedGeneratedNoise, 100);
        if (generatedNoiseIntegrity.AlignmentState != "ALIGNED" || generatedNoiseIntegrity.CapturedFrameOffset != 37 ||
            generatedNoiseIntegrity.MismatchSamples != 0 || corruptedGeneratedNoiseIntegrity.MismatchSamples == 0)
            throw new InvalidOperationException("Deterministic generated-noise reference or corruption rejection failed.");

        var inserted = InsertStereoFrame(syntheticCapture, captureLeadFrames + ProbeFrames + 8, duplicatePrevious: false);
        var dropped = DeleteStereoFrame(syntheticCapture, captureLeadFrames + ProbeFrames + 8);
        var duplicated = InsertStereoFrame(syntheticCapture, captureLeadFrames + ProbeFrames + 8, duplicatePrevious: true);
        if (CompareAlignedSamples(pattern, inserted, captureLeadFrames).MismatchSamples == 0 ||
            CompareAlignedSamples(pattern, dropped, captureLeadFrames).MismatchSamples == 0 ||
            CompareAlignedSamples(pattern, duplicated, captureLeadFrames).MismatchSamples == 0)
            throw new InvalidOperationException("Inserted, dropped, or duplicated-frame negative check was not rejected.");

        var silence = new byte[syntheticCapture.Length];
        if (FindCorrelation(pattern, silence).Correlation >= MinimumAlignmentCorrelation)
            throw new InvalidOperationException("Silence negative check was not rejected.");

        var statusBaseline = new HidStatus(PlaybackFrames: 0, CaptureFrames: 0, GeneratedFrames: 0, UnderflowFrames: 0,
            DroppedFrames: 0, InvalidBytes: 0, StaleFrames: 0, RingMinFrames: 0, RingMaxFrames: 0, Mode: 0, Route: 0,
            GainLevel: 100, Muted: 0, UsbFlags: 0, Version: 2, CommandSequence: 10, AppliedSequence: 10,
            StatusSequence: 100, LifecycleGeneration: 7, RingNowFrames: 0);
        var freshAck = statusBaseline with { CommandSequence = 11, AppliedSequence = 11, StatusSequence = 101 };
        var staleAck = statusBaseline with { CommandSequence = 11, AppliedSequence = 11 };
        var unappliedAck = freshAck with { AppliedSequence = 10 };
        if (!IsFreshAcknowledgement(freshAck, statusBaseline, 11) ||
            IsFreshAcknowledgement(staleAck, statusBaseline, 11) ||
            IsFreshAcknowledgement(unappliedAck, statusBaseline, 11))
            throw new InvalidOperationException("Fresh, stale, or unapplied HID acknowledgement checks failed.");

        var failedControlOutcome = !IsFreshAcknowledgement(staleAck, statusBaseline, 11) ? "FAIL" : "PASS";
        if (failedControlOutcome != "FAIL")
            throw new InvalidOperationException("Failed-control-ack negative check was not rejected.");
        var unavailableAck = statusBaseline with { StatusSequence = 102, CommandSequence = 12, AppliedSequence = 11 };
        var notRunWithoutAck = IsFreshAcknowledgement(unavailableAck, statusBaseline, 11) ? "PASS" : "NOT-RUN";
        if (notRunWithoutAck != "NOT-RUN")
            throw new InvalidOperationException("Unavailable-control acknowledgement negative check was not classified NOT-RUN.");
        if (!SelectionFlowMatches(DataFlow.Render, DataFlow.Render) || SelectionFlowMatches(DataFlow.Capture, DataFlow.Render))
            throw new InvalidOperationException("Incorrect render endpoint selection negative check failed.");

        const long timingStartQpc = 1_000_000;
        var freshTimedStatus = new TimedHidStatus(timingStartQpc + 500_000,
            statusBaseline with { StatusSequence = 101 });
        if (!IsFreshStatusAt(freshTimedStatus, statusBaseline, timingStartQpc + 1_000_000) ||
            IsFreshStatusAt(freshTimedStatus, statusBaseline, timingStartQpc + 6_000_000))
            throw new InvalidOperationException("Freshness evaluation accepted a stale HID status sample or rejected a current one.");
        var continuousCaptureStatuses = new[]
        {
            new TimedHidStatus(timingStartQpc + 1_000_000, statusBaseline with { StatusSequence = 101 }),
            new TimedHidStatus(timingStartQpc + 2_000_000, statusBaseline with { StatusSequence = 102 }),
        };
        var gappedCaptureStatuses = new[]
        {
            new TimedHidStatus(timingStartQpc + 6_000_000, statusBaseline with { StatusSequence = 101 }),
        };
        if (!HasContinuousHidSamples(statusBaseline, continuousCaptureStatuses,
                timingStartQpc, timingStartQpc + 2_500_000) ||
            HasContinuousHidSamples(statusBaseline, gappedCaptureStatuses,
                timingStartQpc, timingStartQpc + 6_500_000))
            throw new InvalidOperationException("Capture HID status polling accepted a missed or stale status interval.");
        var timingSamples = new[]
        {
            new TimedHidStatus(timingStartQpc + 2_000_000, statusBaseline with { UnderflowFrames = 2, DroppedFrames = 1, StatusSequence = 101 }),
            new TimedHidStatus(timingStartQpc + 6_000_000, statusBaseline with { UnderflowFrames = 5, DroppedFrames = 2, StatusSequence = 102 }),
        };
        var timingSamplesWithStop = timingSamples.Concat(new[]
        {
            new TimedHidStatus(timingStartQpc + 7_000_000, statusBaseline with { UnderflowFrames = 7, DroppedFrames = 2, PlaybackFrames = 300, StatusSequence = 103 }),
            new TimedHidStatus(timingStartQpc + 9_000_000, statusBaseline with { UnderflowFrames = 9, DroppedFrames = 2, PlaybackFrames = 300, StatusSequence = 104 }),
            new TimedHidStatus(timingStartQpc + 11_000_000, statusBaseline with { UnderflowFrames = 12, DroppedFrames = 2, PlaybackFrames = 300, StatusSequence = 105 }),
        }).ToArray();
        var counterTiming = SplitStatusCounterDeltas(statusBaseline, timingSamplesWithStop,
            timingStartQpc, timingStartQpc, timingStartQpc + 8_000_000, 0.5);
        if (counterTiming.Startup.UnderflowFrames != 2 || counterTiming.StartupBoundary.UnderflowFrames != 3 ||
            counterTiming.SteadyState.UnderflowFrames != 2 || counterTiming.PlaybackStopBoundary.UnderflowFrames != 2 ||
            counterTiming.PostPlayback.UnderflowFrames != 3 || counterTiming.Startup.DroppedFrames != 1 ||
            counterTiming.StartupBoundary.DroppedFrames != 1 || counterTiming.SteadyState.DroppedFrames != 0 ||
            counterTiming.PlaybackStopBoundary.DroppedFrames != 0 || counterTiming.PostPlayback.DroppedFrames != 0)
            throw new InvalidOperationException("Startup, steady-state, playback-stop-boundary, and post-playback firmware counter attribution failed.");
        if (!HasSteadyStateUsbFault(counterTiming))
            throw new InvalidOperationException("Attributed steady-state firmware underflow was not classified as an audio fault.");

        var sparseTimingSamples = new[]
        {
            new TimedHidStatus(timingStartQpc + 11_000_000,
                statusBaseline with { UnderflowFrames = 4, StatusSequence = 101 }),
            new TimedHidStatus(timingStartQpc + 31_000_000,
                statusBaseline with { UnderflowFrames = 8, StatusSequence = 102 }),
        };
        var sparseTiming = SplitStatusCounterDeltas(statusBaseline, sparseTimingSamples,
            timingStartQpc, timingStartQpc, timingStartQpc + 20_000_000, 0.5);
        if (sparseTiming.State != "INCOMPLETE" || !sparseTiming.Issues.Any(issue => issue.Contains("interval", StringComparison.OrdinalIgnoreCase)) ||
            sparseTiming.SteadyState.UnderflowFrames != 0 || HasSteadyStateUsbFault(sparseTiming))
            throw new InvalidOperationException("Sparse HID samples spanning the run were incorrectly accepted as steady-state counter attribution.");

        var phaseTimingSamples = new[]
        {
            new TimedHidStatus(timingStartQpc + 1_000_000, statusBaseline with { UnderflowFrames = 2, StatusSequence = 101 }),
            new TimedHidStatus(timingStartQpc + 3_000_000, statusBaseline with { UnderflowFrames = 4, StatusSequence = 102 }),
            new TimedHidStatus(timingStartQpc + 5_000_000, statusBaseline with { UnderflowFrames = 5, StatusSequence = 103 }),
            new TimedHidStatus(timingStartQpc + 8_000_000, statusBaseline with { UnderflowFrames = 6, StatusSequence = 104 }),
            new TimedHidStatus(timingStartQpc + 11_000_000, statusBaseline with { UnderflowFrames = 6, StatusSequence = 105 }),
            new TimedHidStatus(timingStartQpc + 15_000_000, statusBaseline with { UnderflowFrames = 7, StatusSequence = 106 }),
            new TimedHidStatus(timingStartQpc + 17_000_000, statusBaseline with { UnderflowFrames = 8, StatusSequence = 107 }),
        };
        var phaseTiming = SplitStatusCounterDeltas(statusBaseline, phaseTimingSamples,
            timingStartQpc, timingStartQpc + 2_000_000, timingStartQpc + 14_000_000, 0.5);
        if (phaseTiming.State != "MEASURED_FROM_CUMULATIVE_HID_STATUS_INTERVALS" ||
            phaseTiming.PrePlayback.UnderflowFrames != 2 || phaseTiming.PlaybackStartBoundary.UnderflowFrames != 2 ||
            phaseTiming.Startup.UnderflowFrames != 1 || phaseTiming.StartupBoundary.UnderflowFrames != 1 ||
            phaseTiming.SteadyState.UnderflowFrames != 0 || phaseTiming.PlaybackStopBoundary.UnderflowFrames != 1 ||
            phaseTiming.PostPlayback.UnderflowFrames != 1)
            throw new InvalidOperationException("HID counters sampled before play, across playback start, during startup, steady-state, and after stop were misattributed.");

        var incompleteTailOutcome = EvaluateCaptureOutcome(true, true, patternFrames - 1,
            patternFrames, alignment.Correlation, integrity, false, false);
        if (incompleteTailOutcome != "FAIL")
            throw new InvalidOperationException("A capture missing even one active source frame was incorrectly accepted as complete identity coverage.");
        var strictRejectsServiceFaults = EvaluateCaptureOutcome(true, true, patternFrames, patternFrames, alignment.Correlation, integrity,
                false, false, hostServiceDeadlineMisses: 1) != "FAIL" ||
            EvaluateCaptureOutcome(true, true, patternFrames, patternFrames, alignment.Correlation, integrity,
                false, false, getBufferErrors: 1) != "FAIL" ||
            EvaluateCaptureOutcome(true, true, patternFrames, patternFrames, alignment.Correlation, integrity,
                false, false, activeSilentFlagBlocks: 1) != "FAIL";
        if (strictRejectsServiceFaults)
            throw new InvalidOperationException("Strict roundtrip qualification accepted an active silent packet, capture deadline miss, or GetBuffer error.");
        var flagTestAnchor = new[] { new ClockDriftPoint(0, WarmupFrames, 1000, 1000, 0, 1) };
        var silentFlagClassification = CountFlaggedCaptureBlocksInActiveSource(new[]
        {
            new CaptureBlock(0, 0, 900, 48, 48 * BlockAlign, 0, 0, (int)AudioClientBufferFlags.Silent),
            new CaptureBlock(48, 48 * BlockAlign, 1000, 48, 48 * BlockAlign, 0, 0, (int)AudioClientBufferFlags.Silent),
            new CaptureBlock(96, 96 * BlockAlign, 1100, 48, 48 * BlockAlign, 0, 0, (int)AudioClientBufferFlags.Silent),
        }, flagTestAnchor, WarmupFrames + 100, (int)AudioClientBufferFlags.Silent) == 1;
        if (!silentFlagClassification)
            throw new InvalidOperationException("Silent-packet qualification did not exclude pre-start packets and detect a packet inside the active reference interval.");
        if (ApplyEventWaitObservation("PASS", 1) != "INCONCLUSIVE" ||
            ApplyEventWaitObservation("FAIL", 1) != "FAIL" ||
            ApplyEventWaitObservation("PASS", 0) != "PASS")
            throw new InvalidOperationException("WASAPI event-wait timeouts were not distinguished from demonstrated packet or PCM failure.");
        var eventWindowIndicesCorrect = CriticalEventWindowSlot(CriticalEventWindowFirstWaitIndex - 1) == -1 &&
            CriticalEventWindowSlot(CriticalEventWindowFirstWaitIndex) == 0 &&
            CriticalEventWindowSlot(10_000) == 4 &&
            CriticalEventWindowSlot(CriticalEventWindowFirstWaitIndex + CriticalEventWindowSampleCount - 1) == CriticalEventWindowSampleCount - 1 &&
            CriticalEventWindowSlot(CriticalEventWindowFirstWaitIndex + CriticalEventWindowSampleCount) == -1;
        if (!eventWindowIndicesCorrect)
            throw new InvalidOperationException("The bounded event timing window does not select wait indices 9,996 through 10,004 exactly.");
        if (ParseMmcssRelativePriority(null) != ("default", (int?)null) ||
            ParseMmcssRelativePriority("normal") != ("normal", (int?)0) ||
            ParseMmcssRelativePriority("high") != ("high", (int?)1) ||
            ParseMmcssRelativePriority("critical") != ("critical", (int?)2))
            throw new InvalidOperationException("The optional capture-thread MMCSS relative-priority mapping is incorrect.");

        var generatedCaptureGate = new GeneratedCaptureVerdictInput(true, true, 479_520, 479_520,
            false, true, false, false, true, true, true, true, true, 0, 0);
        var generatedCaptureGatePass = EvaluateGeneratedCaptureOutcome(generatedCaptureGate) == "PASS";
        var generatedCaptureGateAllowsBoundaryOnlyCounters = !HasSteadyStateUsbFault(phaseTiming) &&
            EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
            {
                FirmwareCountersClean = !HasSteadyStateUsbFault(phaseTiming),
            }) == "PASS";
        var generatedCaptureGateRejectsSteadyCounterFault = EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
        {
            FirmwareCountersClean = false,
        }) == "FAIL";
        var generatedCaptureGateMakesIncompleteCounterTimingInconclusive = EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
        {
            FirmwareCounterTimingAvailable = false,
        }) == "INCONCLUSIVE";
        var generatedCaptureGateRejects95Percent = EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
        {
            CapturedFrames = 456_000,
        }) == "FAIL";
        var generatedCaptureGateRejectsSilentAndPacketFaults = EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
        {
            PacketFault = true,
        }) == "FAIL";
        var generatedCaptureGateRejectsDeadlineMisses = EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
        {
            HostServiceDeadlineMisses = 1,
        }) == "FAIL";
        var generatedCaptureGateRejectsBufferErrors = EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
        {
            GetBufferErrors = 1,
        }) == "FAIL";
        var generatedCaptureGateRequiresExactReference = EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
        {
            DeterministicReferencePass = false,
        }) == "FAIL";
        var generatedCaptureGateTreatsWaitTimeoutAsInconclusive = EvaluateGeneratedCaptureOutcome(generatedCaptureGate with
        {
            EventWaitTimedOut = true,
        }) == "INCONCLUSIVE";
        if (!generatedCaptureGatePass || !generatedCaptureGateAllowsBoundaryOnlyCounters ||
            !generatedCaptureGateRejectsSteadyCounterFault || !generatedCaptureGateMakesIncompleteCounterTimingInconclusive ||
            !generatedCaptureGateRejects95Percent ||
            !generatedCaptureGateRejectsSilentAndPacketFaults || !generatedCaptureGateRejectsDeadlineMisses ||
            !generatedCaptureGateRejectsBufferErrors || !generatedCaptureGateRequiresExactReference ||
            !generatedCaptureGateTreatsWaitTimeoutAsInconclusive)
            throw new InvalidOperationException("Generated-capture strict duration and transport-fault gates failed.");

        var statusPayload = BuildTestHidStatusPayload();
        var parsedStatus = ParseHidStatusReport(statusPayload);
        var reportWithId = new byte[statusPayload.Length + 1];
        reportWithId[0] = HidStatusReportId;
        statusPayload.CopyTo(reportWithId, 1);
        var parsedStatusWithId = ParseHidStatusReport(reportWithId);
        var allFirmwareModesAccepted = true;
        for (byte mode = 0; mode <= 4; mode++)
        {
            var modePayload = (byte[])statusPayload.Clone();
            modePayload[32] = mode;
            allFirmwareModesAccepted &= ParseHidStatusReport(modePayload).Mode == mode;
        }
        var unsupportedMode = (byte[])statusPayload.Clone();
        unsupportedMode[32] = 5;
        var unsupportedModeRejected = ThrowsIOException(() => ParseHidStatusReport(unsupportedMode));
        var malformedStatusRejected = ThrowsIOException(() => ParseHidStatusReport(statusPayload[..^1]));
        var unsupportedStatusVersionRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])statusPayload.Clone();
            invalid[37] = 1;
            _ = ParseHidStatusReport(invalid);
        });
        var performancePayload = BuildTestHidPerformancePayload();
        var parsedPerformance = ParseHidPerformanceReport(performancePayload);
        var performanceWithId = new byte[performancePayload.Length + 1];
        performanceWithId[0] = HidPerformanceReportId;
        performancePayload.CopyTo(performanceWithId, 1);
        var parsedPerformanceWithId = ParseHidPerformanceReport(performanceWithId);
        var malformedPerformanceRejected = ThrowsIOException(() =>
            ParseHidPerformanceReport(performancePayload[..^1]));
        var unsupportedPerformanceVersionRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])performancePayload.Clone();
            invalid[0] = 2;
            _ = ParseHidPerformanceReport(invalid);
        });
        var invalidPerformanceCoreMaskRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])performancePayload.Clone();
            invalid[1] = 0x04;
            _ = ParseHidPerformanceReport(invalid);
        });
        var migratedPerformance = (byte[])performancePayload.Clone();
        migratedPerformance[1] |= 0x80;
        var crossCoreCycleCounterFlagAccepted = ParseHidPerformanceReport(migratedPerformance)
            .CycleCounterMigrationObserved;
        var saturatedCumulativeCounters = (byte[])performancePayload.Clone();
        saturatedCumulativeCounters[1] |= 0x10;
        BinaryPrimitives.WriteUInt32LittleEndian(saturatedCumulativeCounters.AsSpan(8, 4), uint.MaxValue);
        BinaryPrimitives.WriteUInt32LittleEndian(saturatedCumulativeCounters.AsSpan(28, 4), uint.MaxValue);
        BinaryPrimitives.WriteUInt32LittleEndian(saturatedCumulativeCounters.AsSpan(32, 4), 1);
        var cumulativeCounterSaturation = ParseHidPerformanceReport(saturatedCumulativeCounters);
        var saturatedCountersMakeSampleIncomplete = cumulativeCounterSaturation.CumulativeCountersSaturated &&
            !cumulativeCounterSaturation.HasCompleteCycleMeasurements &&
            cumulativeCounterSaturation.P95UtilizationUpperBoundPermille is null;
        var saturationFlagWithoutSaturatedCounterRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])performancePayload.Clone();
            invalid[1] |= 0x10;
            _ = ParseHidPerformanceReport(invalid);
        });
        var unsaturatedHistogramOverflowRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])saturatedCumulativeCounters.Clone();
            invalid[1] &= unchecked((byte)~0x10);
            _ = ParseHidPerformanceReport(invalid);
        });
        var saturatedPreupdateObservation = (byte[])performancePayload.Clone();
        saturatedPreupdateObservation[1] |= 0x40;
        var preupdateObservationSaturationFlagAccepted = ParseHidPerformanceReport(saturatedPreupdateObservation)
            .PreupdateObservationSaturated;
        var saturatedServiceBudget = (byte[])performancePayload.Clone();
        saturatedServiceBudget[1] |= 0x20;
        var serviceBudgetSaturationFlagAccepted = ParseHidPerformanceReport(saturatedServiceBudget)
            .ServiceBudgetSaturated;
        var impossiblePerformanceCountersRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])performancePayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(20, 4), 10);
            _ = ParseHidPerformanceReport(invalid);
        });
        if (parsedStatus != parsedStatusWithId || parsedStatus.PlaybackFrames != 0x12345678 ||
            parsedStatus.StaleFrames != 7 || parsedStatus.CommandSequence != 0x1234 ||
            parsedStatus.AppliedSequence != 0x2345 || parsedStatus.StatusSequence != 0x3456 ||
            parsedStatus.LifecycleGeneration != 0x4567 || parsedStatus.RingNowFrames != 0x5678 ||
            !allFirmwareModesAccepted || !unsupportedModeRejected ||
            !malformedStatusRejected || !unsupportedStatusVersionRejected)
            throw new InvalidOperationException("HID status v2 offsets, optional report ID, or invalid-report rejection failed.");
        if (!PerformanceReportsEqual(parsedPerformance, parsedPerformanceWithId) || parsedPerformance.CpuMhz != 240 ||
            parsedPerformance.SampleRateHz != SampleRate || parsedPerformance.CallbackCount != 8 ||
            parsedPerformance.ProcessedFrames != 384 || parsedPerformance.MaxElapsedServiceCycles != 120_000 ||
            parsedPerformance.DeadlineMisses != 1 || parsedPerformance.MaxUtilizationPermille != 1_800 ||
            parsedPerformance.MaxPreupdateObservationCycles != 320 ||
            parsedPerformance.UtilizationHistogram.Aggregate(0UL, (sum, count) => sum + count) != 8UL ||
            GetCallbackUtilizationPercentileUpperBoundPermille(parsedPerformance.UtilizationHistogram, 50) != 1_000 ||
            GetCallbackUtilizationPercentileUpperBoundPermille(parsedPerformance.UtilizationHistogram, 95) != 2_000 ||
            !malformedPerformanceRejected || !unsupportedPerformanceVersionRejected ||
            !invalidPerformanceCoreMaskRejected || !impossiblePerformanceCountersRejected ||
            !crossCoreCycleCounterFlagAccepted || !preupdateObservationSaturationFlagAccepted ||
            !serviceBudgetSaturationFlagAccepted || !saturatedCountersMakeSampleIncomplete ||
            !unsaturatedHistogramOverflowRejected || !saturationFlagWithoutSaturatedCounterRejected)
            throw new InvalidOperationException("HID callback performance report offsets, percentile bounds, or invalid-report rejection failed.");

        var interarrivalGoldenVectors = ReadCallbackInterarrivalGoldenVectors();
        var interarrivalPayload = interarrivalGoldenVectors["measured"];
        var interarrival = ParseHidCallbackInterarrivalReport(interarrivalPayload);
        var interarrivalWithIdBytes = new byte[HidCallbackInterarrivalReportLength];
        interarrivalWithIdBytes[0] = HidCallbackInterarrivalReportId;
        interarrivalPayload.CopyTo(interarrivalWithIdBytes, 1);
        var interarrivalWithId = ParseHidCallbackInterarrivalReport(interarrivalWithIdBytes);
        var interarrivalP50 = interarrival.PercentileBucket(500);
        var interarrivalP95 = interarrival.PercentileBucket(950);
        var interarrivalP99 = interarrival.PercentileBucket(990);
        var interarrivalLengthRejected = ThrowsIOException(() =>
            ParseHidCallbackInterarrivalReport(interarrivalPayload[..^1]));
        var interarrivalReportIdRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalWithIdBytes.Clone();
            invalid[0] = HidPerformanceReportId;
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalVersionRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            invalid[0] = 3;
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalReservedFlagsRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            invalid[1] |= 1 << 2;
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalCpuMetadataRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            BinaryPrimitives.WriteUInt16LittleEndian(invalid.AsSpan(2, 2), 0);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalSampleRateRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(4, 4), 44_100);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalNominalRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(8, 4), 239_999);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalCoreMaskRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            invalid[1] = 0;
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var ambiguousInterarrivalWithoutCoreRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalGoldenVectors["zero-delta"].Clone();
            invalid[1] &= 0xFC;
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalCountMismatchRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(12, 4), 999);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalExtremaBucketMismatchRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(28, 4), 0);
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(32, 4), 200);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalMinimumRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(16, 4), 600_000);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var version2ZeroMinimumRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(16, 4), 0);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var interarrivalDeviationRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])interarrivalPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(24, 4), 1);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var resetSeedInterarrival = ParseHidCallbackInterarrivalReport(interarrivalGoldenVectors["reset-seed"]);
        var zeroDeltaInterarrival = ParseHidCallbackInterarrivalReport(interarrivalGoldenVectors["zero-delta"]);
        var crossCoreInterarrival = ParseHidCallbackInterarrivalReport(interarrivalGoldenVectors["cross-core"]);
        var saturatedInterarrivalBytes = interarrivalGoldenVectors["saturated"];
        var saturatedInterarrival = ParseHidCallbackInterarrivalReport(saturatedInterarrivalBytes);
        var version1MeasuredPayload = (byte[])interarrivalPayload.Clone();
        version1MeasuredPayload[0] = HidCallbackInterarrivalPreviousVersion;
        var version1MeasuredInterarrival = ParseHidCallbackInterarrivalReport(version1MeasuredPayload);
        var legacyZeroDeltaInterarrival = ParseHidCallbackInterarrivalReport(BuildLegacyZeroDeltaPayload());
        var maximalInterarrival = ParseHidCallbackInterarrivalReport(BuildMaximalHidCallbackInterarrivalPayload());
        var interarrivalSaturationFlagRequired = ThrowsIOException(() =>
        {
            var invalid = (byte[])saturatedInterarrivalBytes.Clone();
            invalid[1] &= unchecked((byte)~HidCallbackInterarrivalSaturatedFlag);
            _ = ParseHidCallbackInterarrivalReport(invalid);
        });
        var unsupportedInterarrivalRead = new HidCallbackInterarrivalReadResult(
            "UNSUPPORTED", "INCONCLUSIVE", null, "Report 4 is not advertised.");
        var malformedInterarrivalRead = new HidCallbackInterarrivalReadResult(
            "PRESENT_BUT_INVALID", "INVALID", null, "Report 4 failed validation.");
        var emptyInterarrivalStart = new HidCallbackInterarrivalReadResult(
            "SUPPORTED", resetSeedInterarrival.State, resetSeedInterarrival, null);
        var validInterarrivalEnd = new HidCallbackInterarrivalReadResult(
            "SUPPORTED", interarrival.State, interarrival, null);
        var crossCoreInterarrivalEnd = new HidCallbackInterarrivalReadResult(
            "SUPPORTED", crossCoreInterarrival.State, crossCoreInterarrival, null);
        var saturatedInterarrivalEnd = new HidCallbackInterarrivalReadResult(
            "SUPPORTED", saturatedInterarrival.State, saturatedInterarrival, null);
        var interarrivalUnsupportedNotRun = EvaluateCallbackInterarrivalTelemetryOutcome(
            unsupportedInterarrivalRead, unsupportedInterarrivalRead) == "NOT-RUN" &&
            EvaluateCallbackInterarrivalSnapshotOutcome(unsupportedInterarrivalRead) == "NOT-RUN";
        var interarrivalMalformedFailsDiagnostic = EvaluateCallbackInterarrivalTelemetryOutcome(
            validInterarrivalEnd, malformedInterarrivalRead) == "FAIL" &&
            EvaluateCallbackInterarrivalSnapshotOutcome(malformedInterarrivalRead) == "FAIL";
        var interarrivalCrossCoreAndSaturationInconclusive =
            EvaluateCallbackInterarrivalTelemetryOutcome(emptyInterarrivalStart, crossCoreInterarrivalEnd) == "INCONCLUSIVE" &&
            EvaluateCallbackInterarrivalTelemetryOutcome(emptyInterarrivalStart, saturatedInterarrivalEnd) == "INCONCLUSIVE";
        var zeroDeltaInterarrivalEnd = new HidCallbackInterarrivalReadResult(
            "SUPPORTED", zeroDeltaInterarrival.State, zeroDeltaInterarrival, null);
        var interarrivalZeroDeltaIsInconclusive =
            zeroDeltaInterarrival.Ambiguous && zeroDeltaInterarrival.ValidIntervalCount == 0 &&
            zeroDeltaInterarrival.MinimumInterarrivalCycles == 0 &&
            EvaluateCallbackInterarrivalSnapshotOutcome(zeroDeltaInterarrivalEnd) == "INCONCLUSIVE" &&
            EvaluateCallbackInterarrivalTelemetryOutcome(emptyInterarrivalStart, zeroDeltaInterarrivalEnd) == "INCONCLUSIVE";
        var legacyZeroDeltaInterarrivalIsInconclusive = legacyZeroDeltaInterarrival.LegacyZeroDelta &&
            legacyZeroDeltaInterarrival.Version == HidCallbackInterarrivalPreviousVersion &&
            legacyZeroDeltaInterarrival.State == "INCONCLUSIVE";
        var interarrivalMeasuredEndPassesWithEmptyResetSnapshot =
            EvaluateCallbackInterarrivalTelemetryOutcome(emptyInterarrivalStart, validInterarrivalEnd) == "PASS";
        var interarrivalDoesNotChangeAudioVerdict = generatedCaptureGatePass &&
            CombineOutcomes("PASS", "PASS", true) == "PASS" && interarrivalUnsupportedNotRun &&
            interarrivalMalformedFailsDiagnostic && interarrivalCrossCoreAndSaturationInconclusive &&
            interarrivalZeroDeltaIsInconclusive;
        var interarrivalReportsEqual = CallbackInterarrivalReportsEqual(interarrival, interarrivalWithId);
        if (!interarrivalReportsEqual || interarrival.State != "MEASURED" ||
            interarrivalP50 is not { BucketIndex: 3, UpperBoundNominalPermilleInclusive: 1_025, UpperBoundCyclesInclusive: 246_000 } ||
            interarrivalP95 is not { BucketIndex: 6, UpperBoundNominalPermilleInclusive: 2_000, UpperBoundCyclesInclusive: 480_000 } ||
            interarrivalP99 is not { BucketIndex: 7, UpperBoundNominalPermilleInclusive: null, UpperBoundCyclesInclusive: null,
                LowerBoundNominalPermilleExclusive: 2_000, LowerBoundCyclesExclusive: 480_000 } ||
            !interarrivalLengthRejected || !interarrivalReportIdRejected || !interarrivalVersionRejected ||
            !interarrivalReservedFlagsRejected || !interarrivalCpuMetadataRejected || !interarrivalSampleRateRejected ||
            !interarrivalNominalRejected || !interarrivalCoreMaskRejected ||
            !ambiguousInterarrivalWithoutCoreRejected || !interarrivalCountMismatchRejected ||
            !interarrivalExtremaBucketMismatchRejected || !interarrivalMinimumRejected ||
            !version2ZeroMinimumRejected || !interarrivalDeviationRejected ||
            resetSeedInterarrival.State != "INCONCLUSIVE" || resetSeedInterarrival.PercentileBucket(500) is not null ||
            resetSeedInterarrival.ValidIntervalCount != 0 || resetSeedInterarrival.ObservedCoreMask != 0x02 ||
            zeroDeltaInterarrival.State != "INCONCLUSIVE" || zeroDeltaInterarrival.PercentileBucket(500) is not null ||
            !zeroDeltaInterarrival.Ambiguous ||
            !legacyZeroDeltaInterarrivalIsInconclusive || version1MeasuredInterarrival.State != "MEASURED" ||
            !crossCoreInterarrival.CrossCoreObserved || crossCoreInterarrival.State != "INCONCLUSIVE" ||
            !saturatedInterarrival.Saturated || saturatedInterarrival.State != "INCONCLUSIVE" ||
            saturatedInterarrival.PercentileBucket(500) is not null ||
            maximalInterarrival.Saturated || maximalInterarrival.State != "MEASURED" || !interarrivalSaturationFlagRequired ||
            !interarrivalUnsupportedNotRun || !interarrivalMalformedFailsDiagnostic ||
            !interarrivalCrossCoreAndSaturationInconclusive || !interarrivalZeroDeltaIsInconclusive ||
            !legacyZeroDeltaInterarrivalIsInconclusive ||
            !interarrivalMeasuredEndPassesWithEmptyResetSnapshot ||
            !interarrivalDoesNotChangeAudioVerdict)
            throw new InvalidOperationException("HID callback interarrival report v1/v2 validation, percentile bounds, or optional diagnostic outcome rules failed.");

        var boundaryGoldenVectors = ReadCallbackBoundaryGoldenVectors();
        var boundaryPayload = boundaryGoldenVectors["measured"];
        var boundary = ParseHidCallbackBoundaryReport(boundaryPayload);
        var boundaryWithIdBytes = new byte[HidCallbackBoundaryReportLength];
        boundaryWithIdBytes[0] = HidCallbackBoundaryReportId;
        boundaryPayload.CopyTo(boundaryWithIdBytes, 1);
        var boundaryWithId = ParseHidCallbackBoundaryReport(boundaryWithIdBytes);
        var boundaryP50 = boundary.PercentileBucket(500);
        var boundaryP95 = boundary.PercentileBucket(950);
        var boundaryP99 = boundary.PercentileBucket(990);
        var boundaryLengthRejected = ThrowsIOException(() =>
            ParseHidCallbackBoundaryReport(boundaryPayload[..^1]));
        var boundaryReportIdRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryWithIdBytes.Clone();
            invalid[0] = HidPerformanceReportId;
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundaryVersionRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryPayload.Clone();
            invalid[0] = 2;
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundaryFlagsRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryPayload.Clone();
            invalid[1] |= 1 << 2;
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundaryCpuRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryPayload.Clone();
            BinaryPrimitives.WriteUInt16LittleEndian(invalid.AsSpan(2, 2), 0);
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundarySampleRateRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(4, 4), 44_100);
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundaryNominalRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(8, 4), 239_999);
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundaryCountMismatchRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(12, 4), 999);
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundaryErrorCountRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(16, 4), 9);
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundaryExtremaBucketRejected = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryPayload.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(28, 4), 0);
            BinaryPrimitives.WriteUInt32LittleEndian(invalid.AsSpan(32, 4), 2);
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundarySaturationFlagRequired = ThrowsIOException(() =>
        {
            var invalid = (byte[])boundaryGoldenVectors["saturated"].Clone();
            invalid[1] &= unchecked((byte)~HidCallbackBoundarySaturatedFlag);
            _ = ParseHidCallbackBoundaryReport(invalid);
        });
        var boundaryResetRace = ParseHidCallbackBoundaryReport(boundaryGoldenVectors["reset-race"]);
        var boundaryLifecycleRace = ParseHidCallbackBoundaryReport(boundaryGoldenVectors["lifecycle-race"]);
        var boundaryGenerationAfterValid = ParseHidCallbackBoundaryReport(boundaryGoldenVectors["generation-after-valid"]);
        var boundaryWrap = ParseHidCallbackBoundaryReport(boundaryGoldenVectors["wrap"]);
        var boundaryCrossCore = ParseHidCallbackBoundaryReport(boundaryGoldenVectors["cross-core"]);
        var boundaryZeroDelta = ParseHidCallbackBoundaryReport(boundaryGoldenVectors["zero-delta"]);
        var boundarySaturated = ParseHidCallbackBoundaryReport(boundaryGoldenVectors["saturated"]);
        var unsupportedBoundaryRead = new HidCallbackBoundaryReadResult(
            "UNSUPPORTED", "INCONCLUSIVE", null, "Report 5 is not exposed.");
        var malformedBoundaryRead = new HidCallbackBoundaryReadResult(
            "PRESENT_BUT_INVALID", "FAIL", null, "Report 5 failed validation.");
        var measuredBoundaryRead = new HidCallbackBoundaryReadResult(
            "SUPPORTED", boundary.State, boundary, null);
        var zeroFilledBoundaryResponse = new byte[HidCallbackBoundaryReportLength];
        var idPreservedZeroPayloadBoundaryResponse = new byte[HidCallbackBoundaryReportLength];
        idPreservedZeroPayloadBoundaryResponse[0] = HidCallbackBoundaryReportId;
        var zeroFilledUnsupportedBoundaryIsNotRun =
            IsUnadvertisedCallbackBoundaryResponse(zeroFilledBoundaryResponse) &&
            IsUnadvertisedCallbackBoundaryResponse(idPreservedZeroPayloadBoundaryResponse) &&
            !IsUnadvertisedCallbackBoundaryResponse(boundaryWithIdBytes) &&
            EvaluateCallbackBoundarySnapshotOutcome(new HidCallbackBoundaryReadResult(
                "UNSUPPORTED", "INCONCLUSIVE", null, "No report data.")) == "NOT-RUN";
        var boundaryOptionalNotRun = EvaluateCallbackBoundarySnapshotOutcome(unsupportedBoundaryRead) == "NOT-RUN";
        var boundaryMalformedFailsDiagnostic = EvaluateCallbackBoundarySnapshotOutcome(malformedBoundaryRead) == "FAIL";
        var boundaryDoesNotChangeAudioVerdict = CombineOutcomes("PASS", "PASS", true) == "PASS" &&
            boundaryOptionalNotRun && boundaryMalformedFailsDiagnostic && zeroFilledUnsupportedBoundaryIsNotRun;
        var boundaryReportsEqual = CallbackBoundaryReportsEqual(boundary, boundaryWithId);
        if (!boundaryReportsEqual || boundary.State != "MEASURED" || boundary.ValidSampleCount != 8 ||
            boundary.ErrorReturnCount != 2 || boundary.MinimumElapsedCycles != 24_000 ||
            boundary.MaximumElapsedCycles != 480_001 ||
            boundaryP50 is not { BucketIndex: 3, UpperBoundNominalPermilleInclusive: 750, UpperBoundCyclesInclusive: 180_000 } ||
            boundaryP95 is not { BucketIndex: 7, UpperBoundNominalPermilleInclusive: null, LowerBoundCyclesExclusive: 480_000 } ||
            boundaryP99 is not { BucketIndex: 7, UpperBoundCyclesInclusive: null } ||
            boundaryLengthRejected == false || boundaryReportIdRejected == false ||
            boundaryVersionRejected == false || boundaryFlagsRejected == false ||
            boundaryCpuRejected == false || boundarySampleRateRejected == false ||
            boundaryNominalRejected == false || boundaryCountMismatchRejected == false ||
            boundaryErrorCountRejected == false || boundaryExtremaBucketRejected == false ||
            boundarySaturationFlagRequired == false ||
            boundaryResetRace.State != "INCONCLUSIVE" || boundaryLifecycleRace.State != "INCONCLUSIVE" ||
            boundaryGenerationAfterValid.State != "INCONCLUSIVE" ||
            !boundaryGenerationAfterValid.GenerationMismatchObserved || boundaryGenerationAfterValid.ValidSampleCount != 1 ||
            boundaryWrap.State != "MEASURED" || boundaryWrap.MinimumElapsedCycles != 336 ||
            boundaryWrap.ErrorReturnCount != 1 || !boundaryCrossCore.CrossCoreObserved ||
            boundaryCrossCore.State != "INCONCLUSIVE" || !boundaryZeroDelta.Ambiguous ||
            boundaryZeroDelta.State != "INCONCLUSIVE" || !boundarySaturated.Saturated ||
            boundarySaturated.PercentileBucket(500) is not null || !boundaryOptionalNotRun ||
            !boundaryMalformedFailsDiagnostic || !zeroFilledUnsupportedBoundaryIsNotRun ||
            !boundaryDoesNotChangeAudioVerdict)
            throw new InvalidOperationException("HID callback-boundary report layout, arithmetic, error count, optional outcome, or invalid-report checks failed.");

        Console.WriteLine(JsonSerializer.Serialize(new
        {
            outcome = "PASS",
            hardwareAccessed = false,
            deterministicPattern = true,
                processorReferences = new { waveshaper = true, delay = true, delayImpulseTapsAt0And120ms = true },
            controlReferences = new { swap = true, leftToBoth = true, rightToBoth = true, monoSum = true, gain50 = true, mute = true },
            pcmProviderBytesMatchReference = true,
                playbackProviderReadInstrumentation = provider.DiagnosticReadCalls == 1 &&
                    provider.DiagnosticFramesReturned == ProbeFrames && provider.DiagnosticShortReadCalls == 0,
            correlationExpectedOffsetFrames = captureLeadFrames,
            correlationMeasuredOffsetFrames = alignment.CapturedFrameOffset,
            correlation = alignment.Correlation,
            digitalIdentityMismatchSamples = integrity.MismatchSamples,
            zeroClockDriftPpm = drift.EstimatedRelativeDriftPpm,
            exclusiveWasapiCaptureService = new
            {
                exclusivePathUsesGetBufferLease = true,
                emptyGetBufferResultTerminatesDrain = emptyPacketDisposition == CapturePacketDisposition.Empty,
                positiveFrameCountIsServiced = packetDisposition == CapturePacketDisposition.PacketAvailable,
                negativeFrameCountRejected = invalidPacketDisposition == CapturePacketDisposition.Invalid,
                bufferErrorWaitsForNextEvent = retryableBufferError,
                deviceInvalidationIsNotMasked = invalidatedDeviceIsFatal,
            },
            hidFirmwareModesAccepted = allFirmwareModesAccepted,
            hidCallbackInterarrival = new
            {
                validPayloadAndReportIdAccepted = interarrivalReportsEqual,
                sharedNativeGoldenVectorsConsumed = interarrivalGoldenVectors.Count == 5,
                version1MeasuredSnapshotAccepted = version1MeasuredInterarrival.State == "MEASURED",
                payloadLengthBytes = HidCallbackInterarrivalPayloadLength,
                reportLengthWithIdBytes = HidCallbackInterarrivalReportLength,
                sampleRateHz = interarrival.SampleRateHz,
                cpuMHz = interarrival.CpuMHz,
                nominalIntervalCycles = interarrival.NominalIntervalCycles,
                validIntervalCount = interarrival.ValidIntervalCount,
                p50UpperBoundCycles = interarrivalP50?.UpperBoundCyclesInclusive,
                p95UpperBoundCycles = interarrivalP95?.UpperBoundCyclesInclusive,
                p99BucketIsOpenEnded = interarrivalP99 is { BucketIndex: 7, UpperBoundCyclesInclusive: null },
                saturatedReportSuppressesPercentiles = saturatedInterarrival.PercentileBucket(500) is null,
                maximalObservedIntervalIsNotAssumedSaturated = !maximalInterarrival.Saturated,
                unsupportedIsNotRun = interarrivalUnsupportedNotRun,
                malformedIsDiagnosticFail = interarrivalMalformedFailsDiagnostic,
                crossCoreOrSaturationIsInconclusive = interarrivalCrossCoreAndSaturationInconclusive,
                zeroModuloDeltaIsInconclusive = interarrivalZeroDeltaIsInconclusive,
                legacyVersion1ZeroDeltaIsInconclusive = legacyZeroDeltaInterarrivalIsInconclusive,
                emptyResetBaselineCanPassWithMeasuredEnd = interarrivalMeasuredEndPassesWithEmptyResetSnapshot,
                optionalTelemetryDoesNotChangeAudioVerdict = interarrivalDoesNotChangeAudioVerdict,
                allChecksPassed = true,
            },
            hidCallbackBoundary = new
            {
                validPayloadAndReportIdAccepted = boundaryReportsEqual,
                sharedNativeGoldenVectorsConsumed = boundaryGoldenVectors.Count == 8,
                validSamples = boundary.ValidSampleCount,
                errorReturns = boundary.ErrorReturnCount,
                p50UpperBoundCycles = boundaryP50?.UpperBoundCyclesInclusive,
                p95BucketIsOpenEnded = boundaryP95 is { BucketIndex: 7, UpperBoundCyclesInclusive: null },
                singleCcountWrapAccepted = boundaryWrap.State == "MEASURED" && boundaryWrap.MinimumElapsedCycles == 336,
                resetAndLifecycleRaceSamplesDiscarded = boundaryResetRace.ValidSampleCount == 0 && boundaryLifecycleRace.ValidSampleCount == 0,
                generationRaceAfterValidSampleIsInconclusive = boundaryGenerationAfterValid.State == "INCONCLUSIVE" &&
                    boundaryGenerationAfterValid.GenerationMismatchObserved && boundaryGenerationAfterValid.ValidSampleCount == 1,
                zeroDeltaAndCrossCoreAreInconclusive = boundaryZeroDelta.State == "INCONCLUSIVE" && boundaryCrossCore.State == "INCONCLUSIVE",
                saturationSuppressesPercentiles = boundarySaturated.PercentileBucket(500) is null,
                unsupportedIsNotRun = boundaryOptionalNotRun,
                allZeroUnsupportedResponseIsNotRun = zeroFilledUnsupportedBoundaryIsNotRun,
                malformedIsDiagnosticFail = boundaryMalformedFailsDiagnostic,
                optionalTelemetryDoesNotChangeAudioVerdict = boundaryDoesNotChangeAudioVerdict,
                allChecksPassed = true,
            },
            negativeChecks = new
            {
                corruptPcmRejected = corruptIntegrity.MismatchSamples > 0,
                channelSwapRejected = Math.Abs(swappedAlignment.Correlation) < MinimumAlignmentCorrelation || swappedIntegrity.MismatchSamples > 0,
                truncatedCaptureRejected = true,
                insufficientCaptureRejected = tooShortOutcome == "FAIL",
                partialFrameCaptureRejected = true,
                insertedFrameRejected = true,
                droppedFrameRejected = true,
                duplicatedFrameRejected = true,
                silenceRejected = true,
                staleAcknowledgementRejected = !IsFreshAcknowledgement(staleAck, statusBaseline, 11),
                unappliedAcknowledgementRejected = !IsFreshAcknowledgement(unappliedAck, statusBaseline, 11),
                failedControlAckRejected = failedControlOutcome == "FAIL",
                unavailableControlAckNotRun = notRunWithoutAck == "NOT-RUN",
                zeroLengthCaptureCallbacksDoNotCreatePositionFaults = emptyCallbackContinuity.Gaps == 0 && emptyCallbackContinuity.Overlaps == 0,
                realCapturePositionGapsAndOverlapsDetected = brokenPositionContinuity.Gaps == 1 && brokenPositionContinuity.Overlaps == 1,
                deterministicGeneratedNoiseReferenceVerified = generatedNoiseIntegrity.MismatchSamples == 0,
                corruptedGeneratedNoiseRejected = corruptedGeneratedNoiseIntegrity.MismatchSamples > 0,
                freshHidStatusRequiredForCaptureCounters = IsFreshStatusAt(freshTimedStatus, statusBaseline, timingStartQpc + 1_000_000),
                staleHidStatusRejectedForCaptureCounters = !IsFreshStatusAt(freshTimedStatus, statusBaseline, timingStartQpc + 6_000_000),
                continuousCaptureStatusSequenceRequired = HasContinuousHidSamples(statusBaseline, continuousCaptureStatuses,
                    timingStartQpc, timingStartQpc + 2_500_000),
                missingCaptureStatusIntervalRejected = !HasContinuousHidSamples(statusBaseline, gappedCaptureStatuses,
                    timingStartQpc, timingStartQpc + 6_500_000),
                wrongDeviceSelectionRejected = !SelectionFlowMatches(DataFlow.Capture, DataFlow.Render),
                startupSteadyStopBoundaryAndPostPlaybackCountersSeparated = true,
                prePlaybackAndPlaybackStartCounterIntervalsSeparated = true,
                exclusiveCaptureHistogramCoversLongPacketIntervals = true,
                steadyStateCounterFaultDetected = HasSteadyStateUsbFault(counterTiming),
                incompleteCounterAttributionDoesNotBecomeSteadyFault = !HasSteadyStateUsbFault(sparseTiming),
                devicePositionAlignedCaptureComparisonVerified = true,
                incompleteClockDriftCoverageMarkedPartial = partialClockDriftReported,
                incompleteActiveSignalTailRejected = incompleteTailOutcome == "FAIL",
                activeSilentPacketRejectedButWarmupSilenceExcluded = silentFlagClassification,
                strictRoundtripRejectsDeadlineMissesGetBufferErrorsAndActiveSilence = !strictRejectsServiceFaults,
                boundedCallbackTenThousandEventWindowVerified = eventWindowIndicesCorrect,
                captureMmcssPriorityOptionsMapToAvrtValues = true,
                eventWaitTimeoutAloneIsInconclusive = ApplyEventWaitObservation("PASS", 1) == "INCONCLUSIVE",
                droppedCaptureFramesRemainReportedAsPositionGaps = true,
                missingSourceFrameWithContinuousDevicePositionsRejected = hiddenDropIntegrity.MismatchSamples > 0,
                sparseHidSamplesMakeCounterTimingIncomplete = sparseTiming.State == "INCOMPLETE",
                hidStatusOffsetsAndOptionalReportIdVerified = true,
                hidPerformanceReportOffsetsAndOptionalReportIdVerified = true,
                malformedHidStatusRejected = malformedStatusRejected,
                unsupportedHidStatusVersionRejected = unsupportedStatusVersionRejected,
                malformedHidPerformanceRejected = malformedPerformanceRejected,
                unsupportedHidPerformanceVersionRejected = unsupportedPerformanceVersionRejected,
                invalidHidPerformanceCoreMaskRejected = invalidPerformanceCoreMaskRejected,
                crossCoreCycleCounterFlagInvalidatesSample = crossCoreCycleCounterFlagAccepted,
                preupdateObservationSaturationFlagAccepted = preupdateObservationSaturationFlagAccepted,
                serviceBudgetSaturationFlagAccepted = serviceBudgetSaturationFlagAccepted,
                cumulativeCounterSaturationMakesSampleInconclusive = saturatedCountersMakeSampleIncomplete,
                unsaturatedHistogramOverflowRejected = unsaturatedHistogramOverflowRejected,
                saturationFlagWithoutSaturatedCounterRejected = saturationFlagWithoutSaturatedCounterRejected,
                inconsistentHidPerformanceCountersRejected = impossiblePerformanceCountersRejected,
                unsupportedFirmwareModeRejected = unsupportedModeRejected,
                malformedCallbackInterarrivalLengthRejected = interarrivalLengthRejected,
                wrongCallbackInterarrivalReportIdRejected = interarrivalReportIdRejected,
                unsupportedCallbackInterarrivalVersionRejected = interarrivalVersionRejected,
                reservedCallbackInterarrivalFlagsRejected = interarrivalReservedFlagsRejected,
                invalidCallbackInterarrivalMetadataRejected = interarrivalCpuMetadataRejected &&
                    interarrivalSampleRateRejected && interarrivalNominalRejected && interarrivalCoreMaskRejected,
                ambiguousCallbackInterarrivalRequiresObservedCore = ambiguousInterarrivalWithoutCoreRejected,
                callbackInterarrivalHistogramSumAndExtremaValidated = interarrivalCountMismatchRejected &&
                    interarrivalExtremaBucketMismatchRejected && interarrivalMinimumRejected && interarrivalDeviationRejected,
                version2ZeroMinimumRejectedWithoutAmbiguityFlag = version2ZeroMinimumRejected,
                callbackInterarrivalSaturationFlagValidated = interarrivalSaturationFlagRequired,
                saturatedCallbackInterarrivalPercentilesSuppressed = saturatedInterarrival.PercentileBucket(500) is null,
                naturallyMaximalCallbackInterarrivalDoesNotImplySaturation = !maximalInterarrival.Saturated,
                optionalCallbackInterarrivalIsNotRun = interarrivalUnsupportedNotRun,
                malformedCallbackInterarrivalIsDiagnosticFail = interarrivalMalformedFailsDiagnostic,
                crossCoreOrSaturatedCallbackInterarrivalIsInconclusive = interarrivalCrossCoreAndSaturationInconclusive,
                optionalCallbackInterarrivalDoesNotChangeAudioVerdict = interarrivalDoesNotChangeAudioVerdict,
                generatedCaptureStrictDurationAndFaultGates = generatedCaptureGatePass &&
                    generatedCaptureGateAllowsBoundaryOnlyCounters && generatedCaptureGateRejectsSteadyCounterFault &&
                    generatedCaptureGateMakesIncompleteCounterTimingInconclusive &&
                    generatedCaptureGateRejects95Percent && generatedCaptureGateRejectsSilentAndPacketFaults &&
                    generatedCaptureGateRejectsDeadlineMisses && generatedCaptureGateRejectsBufferErrors &&
                    generatedCaptureGateRequiresExactReference && generatedCaptureGateTreatsWaitTimeoutAsInconclusive,
            },
        }, JsonOptions));
        return 0;
    }

    private static int ReadStatus(Dictionary<string, string> options)
    {
        var hid = OpenHid(Option(options, "hid-id"));
        using var hidStream = hid.Stream;
        var status = ReadFreshStatus(hidStream, TimeSpan.FromSeconds(3));
        var callbackInterarrival = ReadHidCallbackInterarrival(hid.Device, hidStream);
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            outcome = "PASS",
            status = status.ToObject(),
            callbackInterarrival = new
            {
                outcome = EvaluateCallbackInterarrivalSnapshotOutcome(callbackInterarrival),
                report = callbackInterarrival.ToObject(),
                verdictScope = "Optional diagnostic telemetry only; this outcome does not change report 3 status.",
            },
        }, JsonOptions));
        return 0;
    }

    private static int ReadPerformance(Dictionary<string, string> options)
    {
        var hid = OpenHid(Option(options, "hid-id"));
        using var hidStream = hid.Stream;
        var callbackInterarrival = ReadHidCallbackInterarrival(hid.Device, hidStream);
        var callbackInterarrivalOutcome = EvaluateCallbackInterarrivalSnapshotOutcome(callbackInterarrival);
        var callbackBoundary = ReadHidCallbackBoundary(hid.Device, hidStream);
        var callbackBoundaryOutcome = EvaluateCallbackBoundarySnapshotOutcome(callbackBoundary);
        var featureLength = hid.Device.GetMaxFeatureReportLength();
        if (featureLength < HidPerformancePayloadLength + 1)
        {
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                outcome = "NOT-RUN",
                reason = "The selected HID interface does not advertise the TRN-01 callback performance Feature report (ID 3, 60-byte payload).",
                featureReportLength = featureLength,
                callbackInterarrival = new
                {
                    outcome = callbackInterarrivalOutcome,
                    report = callbackInterarrival.ToObject(),
                },
                callbackBoundary = new
                {
                    outcome = callbackBoundaryOutcome,
                    report = callbackBoundary.ToObject(),
                },
            }, JsonOptions));
            return 4;
        }

        var report = new byte[featureLength];
        report[0] = HidPerformanceReportId;
        hidStream.GetFeature(report);
        var performance = ParseHidPerformanceReport(report);
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            outcome = performance.HasCompleteCycleMeasurements ? "PASS" : "INCONCLUSIVE",
            className = "DEVICE_REPORTED_CALLBACK_METRICS",
            performance = performance.ToObject(),
            callbackInterarrival = new
            {
                outcome = callbackInterarrivalOutcome,
                report = callbackInterarrival.ToObject(),
                verdictScope = "Optional report 4 callback interarrival telemetry is reported separately and does not change the report 3 performance outcome.",
            },
            callbackBoundary = new
            {
                outcome = callbackBoundaryOutcome,
                report = callbackBoundary.ToObject(),
                verdictScope = "Optional report 5 caller-boundary elapsed-time telemetry is reported separately and does not change the report 3 performance outcome.",
            },
            interpretation = "The reported callback service values are elapsed core cycles from callback entry through PCM processing completion, plus a partial callback-to-metrics-lock-entry observation. They include preemption by interrupts or higher-priority tasks and are not exclusive CPU cycles attributable to this callback. The profile pins the UAC microphone task to core 1 so CCOUNT deltas use one per-core counter. A cross-core flag makes cycle measurements incomplete and the command INCONCLUSIVE. The pre-update observation ends immediately after metrics-lock entry; it does not measure counter updates, later histogram/accounting work, critical-section exit, or the rest of callback return. Host WASAPI service time and confirmed on-wire USB delivery are separate measurements.",
        }, JsonOptions));
        return performance.HasCompleteCycleMeasurements ? 0 : 4;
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
                    "waveshaper" => 2,
                    "delay" => 3,
                    "synth" => 4,
                    _ => throw new ArgumentException("mode value must be generated, identity, waveshaper, delay, or synth"),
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
        HidStatus baseline;
        try { baseline = ReadFreshStatus(hidStream, TimeSpan.FromMilliseconds(HidAckTimeoutMs)); }
        catch (Exception ex)
        {
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                outcome = "NOT-RUN",
                command = action,
                value = Option(options, "value"),
                acknowledgement = new { fresh = false, commandSent = false, errorType = ex.GetType().Name },
            }, JsonOptions));
            return 4;
        }
        HidStatus status;
        try { status = SendAcknowledgedCommand(hidStream, baseline, command, value, TimeSpan.FromMilliseconds(HidAckTimeoutMs)); }
        catch (Exception ex)
        {
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                outcome = "FAIL",
                command = action,
                value = Option(options, "value"),
                acknowledgement = new { sequence = NextSequence(baseline.CommandSequence), fresh = false, commandAttempted = true, errorType = ex.GetType().Name },
                baseline = baseline.ToObject(),
            }, JsonOptions));
            return 3;
        }
        var stateMatches = CommandStateMatches(status, command, value);
        var outcome = stateMatches ? "PASS" : "FAIL";
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            outcome,
            command = action,
            value = Option(options, "value"),
            acknowledgement = new { sequence = status.AppliedSequence, statusSequence = status.StatusSequence, fresh = true, stateMatches },
            status = status.ToObject(),
        }, JsonOptions));
        return stateMatches ? 0 : 3;
    }

    private static async Task<int> CaptureGenerated(Dictionary<string, string> options)
    {
        var captureId = Required(options, "capture-id");
        var signalName = (Option(options, "signal") ?? "synth").ToLowerInvariant();
        var modeValue = signalName switch
        {
            "noise" => (byte)0,
            "synth" => (byte)4,
            _ => throw new ArgumentException("signal must be noise or synth"),
        };
        var seconds = ParseInt(Option(options, "seconds") ?? "5", 1, MaximumRunSeconds, "seconds");
        var bufferMs = ParseInt(Option(options, "buffer-ms") ?? "40", 1, 2000, "buffer-ms");
        var rawCaptureDefault = signalName == "noise" ? "true" : "false";
        var rawCapture = (Option(options, "raw-capture") ?? rawCaptureDefault).ToLowerInvariant() switch
        {
            "false" => false,
            "true" => true,
            _ => throw new ArgumentException("raw-capture must be true or false"),
        };
        var outputDirectory = Path.GetFullPath(Option(options, "outdir") ?? Path.Combine("captures", $"generated-{DateTimeOffset.UtcNow:yyyyMMdd-HHmmss-fff}"));
        Directory.CreateDirectory(outputDirectory);

        using var enumerator = new MMDeviceEnumerator();
        using var captureDevice = enumerator.GetDevice(captureId);
        if (!SelectionFlowMatches(captureDevice.DataFlow, DataFlow.Capture))
            return WriteCaptureNotRun(outputDirectory, "Selected MMDevice endpoint is not a capture endpoint.", "FAIL");
        var hid = OpenHid(Option(options, "hid-id"));
        using var hidStream = hid.Stream;
        var association = SameContainer(GetAudioContainerId(captureDevice), GetHidContainerId(hid.Device.DevicePath));
        if (association == false)
            return WriteCaptureNotRun(outputDirectory, "Selected capture endpoint and diagnostic HID interface belong to different PnP containers.", "NOT-RUN");

        HidStatus armed;
        try
        {
            armed = ReadFreshStatus(hidStream, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            armed = SendAcknowledgedCommand(hidStream, armed, 1, modeValue, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            if (!CommandStateMatches(armed, 1, modeValue)) throw new InvalidDataException("Fresh acknowledgement did not report the requested generator mode.");
            armed = SendAcknowledgedCommand(hidStream, armed, 2, 0, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            armed = SendAcknowledgedCommand(hidStream, armed, 3, 100, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            armed = SendAcknowledgedCommand(hidStream, armed, 4, 0, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            armed = SendAcknowledgedCommand(hidStream, armed, 5, 0, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
        }
        catch (Exception ex)
        {
            return WriteCaptureNotRun(outputDirectory, $"Generator arming failed before recording ({ex.GetType().Name}).", "NOT-RUN");
        }

        var callbackInterarrivalStart = ReadHidCallbackInterarrival(hid.Device, hidStream);
        var callbackInterarrivalStartQpc = QpcNow100ns();

        var requestedFormat = new WaveFormat(SampleRate, BitsPerSample, Channels);
        var captureCapacity = checked((seconds + 2) * SampleRate * BlockAlign);
        using var captureBytes = new MemoryStream(captureCapacity);
        using var rawCaptureBytes = new MemoryStream(captureCapacity);
        var captureBlocks = new List<CaptureBlock>(checked((seconds + 2) * 1000 + 512));
        long fileFrames = 0;
        long rawBytes = 0;
        long unalignedBytes = 0;
        var discontinuityBlocks = 0;
        var timestampErrorBlocks = 0;
        var silentFlagBlocks = 0;
        Exception? recordingError = null;
        var timedStatusSamples = new List<TimedHidStatus>();
        var statusSampleGate = new object();
        using var statusStop = new CancellationTokenSource();
        string? statusPollingError = null;
        var stopped = new TaskCompletionSource<Exception?>(TaskCreationOptions.RunContinuationsAsynchronously);
        using var recorder = new ExclusiveEventWasapiCapture(captureDevice, requestedFormat, bufferMs, rawCapture);
        recorder.DataAvailable += (data, flags, devicePosition, qpcPosition) =>
        {
            var alignedLength = data.Length - data.Length % recorder.WaveFormat.BlockAlign;
            var frames = alignedLength / recorder.WaveFormat.BlockAlign;
            var rawStart = rawBytes;
            var frameStart = fileFrames;
            var unaligned = data.Length - alignedLength;
            captureBlocks.Add(new CaptureBlock(frameStart, rawStart, devicePosition, frames, data.Length,
                unaligned, qpcPosition, (int)flags));
            rawCaptureBytes.Write(data);
            captureBytes.Write(data[..alignedLength]);
            rawBytes += data.Length;
            fileFrames += frames;
            unalignedBytes += unaligned;
            if ((flags & AudioClientBufferFlags.DataDiscontinuity) != 0) discontinuityBlocks++;
            if ((flags & AudioClientBufferFlags.TimestampError) != 0) timestampErrorBlocks++;
            if ((flags & AudioClientBufferFlags.Silent) != 0) silentFlagBlocks++;
        };
        recorder.RecordingStopped += error => stopped.TrySetResult(error);
        var captureStartedQpc = 0L;
        var captureStopQpc = 0L;
        var armedStatusQpc = QpcNow100ns();
        var statusPollingTask = Task.Run(() => PollDeviceStatus(hidStream, armed, timedStatusSamples,
            statusSampleGate, statusStop.Token, error => statusPollingError = error));
        try
        {
            recorder.StartRecording();
            captureStartedQpc = recorder.CaptureStartedQpc100ns;
            await Task.Delay(TimeSpan.FromSeconds(seconds));
            captureStopQpc = QpcNow100ns();
            recorder.StopRecording();
            recordingError = await stopped.Task.WaitAsync(TimeSpan.FromSeconds(5));
        }
        catch (Exception ex)
        {
            recordingError = ex;
            try { recorder.StopRecording(); } catch { }
        }
        if (captureStopQpc == 0) captureStopQpc = QpcNow100ns();

        await Task.Delay(120);
        statusStop.Cancel();
        await statusPollingTask;
        TimedHidStatus[] statusSamples;
        lock (statusSampleGate) statusSamples = timedStatusSamples.ToArray();
        var counterSamples = statusSamples.Where(sample => sample.Qpc100ns <= captureStopQpc).ToArray();
        var counterSampleIndex = counterSamples.Length - 1;
        var hasFreshCounterSample = counterSampleIndex >= 0;
        var counterSample = hasFreshCounterSample ? counterSamples[counterSampleIndex] : default;
        var finalStatusAgeMs = hasFreshCounterSample
            ? Math.Max(0, (captureStopQpc - counterSample.Qpc100ns) / 10_000.0)
            : (double?)null;
        var finalFresh = IsFreshStatusAt(hasFreshCounterSample ? counterSample : null, armed, captureStopQpc) &&
            HasContinuousHidSamples(armed, counterSamples, armedStatusQpc, captureStopQpc) &&
            statusPollingError is null;
        var final = hasFreshCounterSample ? counterSample.Status : armed;
        var callbackInterarrivalEnd = ReadHidCallbackInterarrival(hid.Device, hidStream);
        var callbackInterarrivalEndQpc = QpcNow100ns();
        var callbackInterarrivalOutcome = EvaluateCallbackInterarrivalTelemetryOutcome(
            callbackInterarrivalStart, callbackInterarrivalEnd);
        const double captureStartupBoundarySeconds = 0.1;
        var statusCounterTiming = SplitStatusCounterDeltas(armed, statusSamples, armedStatusQpc,
            captureStartedQpc, captureStopQpc, captureStartupBoundarySeconds);
        var counterTimingAvailable = statusCounterTiming.State == "MEASURED_FROM_CUMULATIVE_HID_STATUS_INTERVALS" &&
            statusPollingError is null;
        var steadyStateCounterFault = HasSteadyStateUsbFault(statusCounterTiming);

        var pcm = captureBytes.ToArray();
        var rawPcm = rawCaptureBytes.ToArray();
        var captureFormat = recorder.WaveFormat;
        var exactFormat = IsExactPcm16Stereo48k(captureFormat);
        var capturedFrames = exactFormat ? pcm.Length / BlockAlign : pcm.Length / Math.Max(1, captureFormat.BlockAlign);
        var rmsPeak = MeasurePcmLevel(pcm, captureFormat);
        var requestedFrames = (long)seconds * SampleRate;
        var captureFrameCountTolerance = Math.Min((long)bufferMs * SampleRate / 1_000, SampleRate / 100);
        var minimumRequiredFrames = Math.Max(0, requestedFrames - captureFrameCountTolerance);
        var enoughFrames = capturedFrames >= minimumRequiredFrames;
        var positionContinuity = MeasureCaptureDevicePositionContinuity(captureBlocks);
        var positionGaps = positionContinuity.Gaps;
        var positionOverlaps = positionContinuity.Overlaps;
        GeneratedNoiseIntegrityResult? deterministicNoise = signalName == "noise"
            ? CompareDeterministicGeneratedNoise(pcm, SampleRate / 2)
            : null;
        var generatedFrameDelta = unchecked(final.GeneratedFrames - armed.GeneratedFrames);
        var captureFrameDelta = unchecked(final.CaptureFrames - armed.CaptureFrames);
        var expectedFrameDelta = Math.Max(generatedFrameDelta, captureFrameDelta);
        var counterFrameTolerance = Math.Max(2 * bufferMs * SampleRate / 1000, 1024);
        var firmwareFrameCountMatchesCapture = Math.Abs((long)expectedFrameDelta - capturedFrames) <= counterFrameTolerance;
        var packetFault = positionGaps != 0 || positionOverlaps != 0 || unalignedBytes != 0 ||
            discontinuityBlocks != 0 || timestampErrorBlocks != 0 || silentFlagBlocks != 0;
        var signalPresent = rmsPeak.NonzeroSamples > capturedFrames && rmsPeak.PeakLsb >= 512 && rmsPeak.RmsLsb >= 128;
        var deterministicNoisePass = deterministicNoise is null ||
            (deterministicNoise.Value.AlignmentState == "ALIGNED" && deterministicNoise.Value.MismatchSamples == 0);
        var getBufferErrorCount = recorder.GetBufferErrorCount;
        var hostServiceDeadlineMisses = recorder.HostServiceDeadlineMissCount;
        var outcome = EvaluateGeneratedCaptureOutcome(new GeneratedCaptureVerdictInput(
            exactFormat, association, capturedFrames, minimumRequiredFrames, recordingError is not null, finalFresh,
            recorder.EventWaitTimeoutCount != 0, packetFault, signalPresent, counterTimingAvailable,
            !steadyStateCounterFault,
            firmwareFrameCountMatchesCapture, deterministicNoisePass, hostServiceDeadlineMisses, getBufferErrorCount));
        var qualificationReasons = new List<string>();
        if (!exactFormat) qualificationReasons.Add("The capture format was not stereo PCM16 at 48 kHz.");
        if (association == false) qualificationReasons.Add("The selected capture endpoint and diagnostic HID interface belong to different PnP containers.");
        else if (association is null) qualificationReasons.Add("The capture endpoint and diagnostic HID interface could not be associated.");
        if (!enoughFrames) qualificationReasons.Add($"The capture contained {capturedFrames} frames; {minimumRequiredFrames} were required.");
        if (recordingError is not null) qualificationReasons.Add("WASAPI recording stopped with an error.");
        if (!finalFresh) qualificationReasons.Add("Fresh, continuous HID status was unavailable through the capture stop boundary.");
        if (recorder.EventWaitTimeoutCount > 0) qualificationReasons.Add("One or more WASAPI event waits timed out.");
        if (packetFault) qualificationReasons.Add("Capture packet metadata contains a position, alignment, discontinuity, timestamp, or silent-packet fault.");
        if (!signalPresent) qualificationReasons.Add("Captured PCM did not meet the non-silent signal thresholds.");
        if (!counterTimingAvailable) qualificationReasons.Add("Firmware counter increments could not be attributed to startup, steady-state, and stop phases." +
            (statusCounterTiming.Issues.Length == 0 ? string.Empty : " " + string.Join(" ", statusCounterTiming.Issues)));
        if (steadyStateCounterFault) qualificationReasons.Add("Firmware reports a nonzero steady-state underflow, drop, malformed-byte, or stale-frame count.");
        if (!firmwareFrameCountMatchesCapture) qualificationReasons.Add("Firmware and host capture frame counts differ beyond the configured buffer tolerance.");
        if (!deterministicNoisePass) qualificationReasons.Add("Captured deterministic noise does not match its PCM reference.");
        if (hostServiceDeadlineMisses > 0) qualificationReasons.Add("The host capture service missed one or more deadlines.");
        if (getBufferErrorCount > 0) qualificationReasons.Add("WASAPI GetBuffer reported one or more buffer errors.");
        object? frequency = signalName == "synth" ? new
        {
            leftHz = EstimateSineFrequency(pcm, captureFormat, 0.25, 0.20, 0),
            rightHz = EstimateSineFrequency(pcm, captureFormat, 0.25, 0.20, 1),
        } : null;

        var rawPath = Path.Combine(outputDirectory, "recording-capture.raw");
        var wavPath = Path.Combine(outputDirectory, "recording-capture.wav");
        var blocksPath = Path.Combine(outputDirectory, "capture-blocks.json");
        var resultPath = Path.Combine(outputDirectory, "result.json");
        await File.WriteAllBytesAsync(rawPath, rawPcm);
        if (exactFormat && pcm.Length % BlockAlign == 0) WritePcm16Wave(wavPath, pcm, SampleRate, Channels);
        var metadata = new { schema = "trn01-capture-blocks-v1", sampleRate = captureFormat.SampleRate,
            channels = captureFormat.Channels, blockAlign = captureFormat.BlockAlign, blocks = captureBlocks };
        await File.WriteAllTextAsync(blocksPath, JsonSerializer.Serialize(metadata, JsonOptions));
        var result = new
        {
            schema = "trn01-generated-capture-v1", outcome, qualificationReasons, signal = signalName,
            firmwareMode = modeValue, requestedDurationSeconds = seconds, requestedBufferMs = bufferMs,
            captureStartedQpc100ns = captureStartedQpc, rawCaptureModeRequested = rawCapture,
            deviceAssociation = new { method = "PnP ContainerId comparison for selected capture endpoint and diagnostic HID interface.",
                captureAndHidSameContainer = association.HasValue ? association.Value.ToString().ToUpperInvariant() : "UNKNOWN" },
            format = FormatInfo(captureFormat), exactFormat,
            capture = new { frames = capturedFrames, requestedFrames, requiredMinimumFrames = minimumRequiredFrames,
                frameCountToleranceFrames = captureFrameCountTolerance,
                rawBytes = rawPcm.Length, alignedBytes = pcm.Length, unalignedBytes, blocks = captureBlocks.Count,
                emptyDataCallbacks = captureBlocks.Count(block => block.Frames == 0),
                positionGaps, positionOverlaps, discontinuityBlocks, timestampErrorBlocks, silentFlagBlocks,
                eventWaitTimeouts = recorder.EventWaitTimeoutCount,
                exclusiveCaptureService = recorder.ServiceMetricsToObject(), enoughFrames },
            deterministicSignalIntegrity = deterministicNoise is null ? null : new
            {
                signal = "TRN-01 deterministic stereo xorshift PCM reference",
                state = deterministicNoise.Value.AlignmentState,
                capturedFrameOffset = deterministicNoise.Value.CapturedFrameOffset,
                comparedFrames = deterministicNoise.Value.ComparedFrames,
                comparedSamples = deterministicNoise.Value.ComparedSamples,
                exactSamples = deterministicNoise.Value.ExactSamples,
                mismatchSamples = deterministicNoise.Value.MismatchSamples,
                maxAbsErrorLsb = deterministicNoise.Value.MaxAbsErrorLsb,
                rmsErrorLsb = deterministicNoise.Value.RmsErrorLsb,
            },
            signalAnalysis = new { rmsLsb = rmsPeak.RmsLsb, peakLsb = rmsPeak.PeakLsb,
                nonzeroSamples = rmsPeak.NonzeroSamples, zeroCrossingFrequencyHz = frequency },
            firmware = new { armed = armed.ToObject(), final = final.ToObject(), finalStatusFresh = finalFresh,
                counterTimingAvailable,
                steadyStateCountersClean = !steadyStateCounterFault,
                counterTiming = statusCounterTiming.ToCaptureObject(captureStartedQpc, captureStopQpc),
                generatedFrames = generatedFrameDelta,
                captureFrames = captureFrameDelta,
                counterFrameTolerance,
                firmwareFrameCountMatchesCapture,
                statusAgeAtCaptureStopMs = finalStatusAgeMs,
                statusSequenceContinuousThroughCaptureStop = HasContinuousHidSamples(armed, counterSamples,
                    armedStatusQpc, captureStopQpc),
                statusPollingError,
                statusSamples = statusSamples.Select(sample => new
                {
                    qpc100ns = sample.Qpc100ns,
                    status = sample.Status.ToObject(),
                }).ToArray(),
                underflowFrames = unchecked(final.UnderflowFrames - armed.UnderflowFrames),
                droppedFrames = unchecked(final.DroppedFrames - armed.DroppedFrames),
                staleFrames = unchecked(final.StaleFrames - armed.StaleFrames) },
            callbackInterarrivalTelemetry = new
            {
                outcome = callbackInterarrivalOutcome,
                startAfterCounterReset = callbackInterarrivalStart.ToTimedObject(callbackInterarrivalStartQpc),
                endAfterStreamStop = callbackInterarrivalEnd.ToTimedObject(callbackInterarrivalEndQpc),
                verdictScope = "Diagnostic telemetry only. This outcome does not change generated-capture PCM or transport qualification.",
            },
            recordingError = recordingError is null ? null : new { type = recordingError.GetType().Name, hresult = $"0x{recordingError.HResult:X8}" },
            artifacts = new { captureRaw = "recording-capture.raw", captureWave = exactFormat ? "recording-capture.wav" : null,
                captureBlocks = "capture-blocks.json", pcmSha256 = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(pcm)).ToLowerInvariant() }
        };
        await File.WriteAllTextAsync(resultPath, JsonSerializer.Serialize(result, JsonOptions));
        Console.WriteLine(JsonSerializer.Serialize(new { outcome, qualificationReasons, signal = signalName, format = FormatInfo(captureFormat),
            capturedFrames, rmsLsb = rmsPeak.RmsLsb, peakLsb = rmsPeak.PeakLsb,
            zeroCrossingFrequencyHz = frequency, generatedFrames = generatedFrameDelta,
            captureFrames = captureFrameDelta, firmwareFrameCountMatchesCapture,
            callbackInterarrivalOutcome,
            finalStatusAgeMsAtCaptureStop = finalStatusAgeMs,
            counterTimingAvailable, steadyStateCountersClean = !steadyStateCounterFault,
            positionGaps, positionOverlaps, discontinuityBlocks, eventWaitTimeouts = recorder.EventWaitTimeoutCount,
            evidenceDirectoryName = Path.GetFileName(outputDirectory) }, JsonOptions));
        return OutcomeExitCode(outcome);
    }

    private static int WriteCaptureNotRun(string outputDirectory, string reason, string outcome)
    {
        var code = outcome == "FAIL" ? 3 : 4;
        File.WriteAllText(Path.Combine(outputDirectory, "result.json"), JsonSerializer.Serialize(
            new { schema = "trn01-generated-capture-v1", outcome, exitCode = code, reasons = new[] { reason } }, JsonOptions));
        Console.WriteLine(JsonSerializer.Serialize(new { outcome, reasons = new[] { reason } }, JsonOptions));
        return code;
    }

    private static (double RmsLsb, int PeakLsb, long NonzeroSamples) MeasurePcmLevel(byte[] pcm, WaveFormat format)
    {
        if (!IsExactPcm16Stereo48k(format) || pcm.Length % BlockAlign != 0) return (0, 0, 0);
        long nonzero = 0;
        long sumSquares = 0;
        var peak = 0;
        for (var offset = 0; offset < pcm.Length; offset += sizeof(short))
        {
            var sample = BinaryPrimitives.ReadInt16LittleEndian(pcm.AsSpan(offset, sizeof(short)));
            var magnitude = Math.Abs((int)sample);
            if (sample != 0) nonzero++;
            sumSquares += (long)sample * sample;
            if (magnitude > peak) peak = magnitude;
        }
        var totalSamples = pcm.Length / sizeof(short);
        return (totalSamples == 0 ? 0 : Math.Sqrt(sumSquares / (double)totalSamples), peak, nonzero);
    }

    private static double? EstimateSineFrequency(byte[] pcm, WaveFormat format, double startSeconds, double durationSeconds, int channel)
    {
        if (!IsExactPcm16Stereo48k(format) || channel is < 0 or >= Channels) return null;
        var frames = pcm.Length / BlockAlign;
        var start = Math.Clamp((int)(startSeconds * SampleRate), 1, Math.Max(1, frames - 2));
        var end = Math.Min(frames, start + (int)(durationSeconds * SampleRate));
        if (end - start < 1000) return null;
        var previous = BinaryPrimitives.ReadInt16LittleEndian(pcm.AsSpan(start * BlockAlign + channel * sizeof(short), sizeof(short)));
        var crossings = 0;
        for (var frame = start + 1; frame < end; frame++)
        {
            var current = BinaryPrimitives.ReadInt16LittleEndian(pcm.AsSpan(frame * BlockAlign + channel * sizeof(short), sizeof(short)));
            if ((previous < 0 && current >= 0) || (previous >= 0 && current < 0)) crossings++;
            previous = current;
        }
        return crossings * SampleRate / (2.0 * (end - start));
    }

    private static async Task<int> RunQualification(Dictionary<string, string> options, bool stress)
    {
        var renderId = Required(options, "render-id");
        var captureId = Required(options, "capture-id");
        var rawCapture = Option(options, "raw-capture")?.ToLowerInvariant() switch
        {
            null or "false" => false,
            "true" => true,
            _ => throw new ArgumentException("raw-capture must be true or false"),
        };
        var shareModeText = (Option(options, "mode") ?? "shared").ToLowerInvariant();
        var shareMode = shareModeText switch
        {
            "shared" => AudioClientShareMode.Shared,
            "exclusive" => AudioClientShareMode.Exclusive,
            _ => throw new ArgumentException("mode must be shared or exclusive"),
        };
        var bufferMs = ParseInt(Option(options, "buffer-ms") ?? "40", 1, 2000, "buffer-ms");
        var captureMmcssPriority = ParseMmcssRelativePriority(Option(options, "capture-mmcss-priority"));
        var seconds = ParseInt(Option(options, "seconds") ?? (stress ? "120" : "8"), 2, MaximumRunSeconds, "seconds");
        var renderTailGuardMs = ParseInt(Option(options, "render-tail-ms") ?? "100", 0, 2000, "render-tail-ms");
        var deviceModeName = (Option(options, "device-mode") ?? "identity").ToLowerInvariant();
        var routeName = (Option(options, "route") ?? "identity").ToLowerInvariant();
        var routeValue = routeName switch
        {
            "identity" => 0,
            "swap" => 1,
            "left-to-both" => 2,
            "right-to-both" => 3,
            "mono-sum" => 4,
            _ => throw new ArgumentException("route must be identity, swap, left-to-both, right-to-both, or mono-sum"),
        };
        var gainLevel = ParseInt(Option(options, "gain") ?? "100", 0, 100, "gain");
        var muted = (Option(options, "mute") ?? "off").ToLowerInvariant() switch
        {
            "off" or "false" or "0" => false,
            "on" or "true" or "1" => true,
            _ => throw new ArgumentException("mute must be on or off"),
        };
        var deviceModeValue = deviceModeName switch
        {
            "identity" => (byte)1,
            "waveshaper" => (byte)2,
            "delay" => (byte)3,
            _ => throw new ArgumentException("device-mode must be identity, waveshaper, or delay"),
        };
        var referenceName = deviceModeName switch
        {
            "identity" => "bit-exact PCM identity",
            "waveshaper" => "TRN-01 rational soft clipper",
            "delay" => "TRN-01 120 ms stereo echo (25% feedback, 75/25 dry/wet)",
            _ => throw new InvalidOperationException("Unreachable device processing mode."),
        };
        var outputDirectory = Path.GetFullPath(Option(options, "outdir") ?? Path.Combine("captures", DateTimeOffset.UtcNow.ToString("yyyyMMdd-HHmmss-fff")));
        Directory.CreateDirectory(outputDirectory);
        var runStartedUtc = DateTimeOffset.UtcNow;

        using var enumerator = new MMDeviceEnumerator();
        using var renderDevice = enumerator.GetDevice(renderId);
        using var captureDevice = enumerator.GetDevice(captureId);
        if (!SelectionFlowMatches(renderDevice.DataFlow, DataFlow.Render) || !SelectionFlowMatches(captureDevice.DataFlow, DataFlow.Capture))
            return WriteNotRun(outputDirectory, stress, "Selected MMDevice endpoint flow does not match its render-id/capture-id option.", "NOT-RUN", 4);

        var renderEndpointVolume = EndpointVolumeSnapshot(renderDevice);
        var captureEndpointVolume = EndpointVolumeSnapshot(captureDevice);

        var hid = OpenHid(Option(options, "hid-id"));
        using var hidStream = hid.Stream;

        var renderContainer = GetAudioContainerId(renderDevice);
        var captureContainer = GetAudioContainerId(captureDevice);
        var hidContainer = GetHidContainerId(hid.Device.DevicePath);
        var association = new DeviceAssociation(
            SameContainer(renderContainer, hidContainer),
            SameContainer(captureContainer, hidContainer),
            SameContainer(renderContainer, captureContainer));
        if (association.RenderWithHid == false || association.CaptureWithHid == false || association.RenderWithCapture == false)
            return WriteNotRun(outputDirectory, stress, "Selected audio endpoint and diagnostic HID interfaces resolve to different present PnP containers.", "NOT-RUN", 4, association);

        HidStatus armedStatus;
        try
        {
            armedStatus = ReadFreshStatus(hidStream, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            armedStatus = SendAcknowledgedCommand(hidStream, armedStatus, 1, deviceModeValue, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            if (!CommandStateMatches(armedStatus, 1, deviceModeValue)) throw new InvalidDataException("Fresh command acknowledgement did not report the requested processing mode.");
            armedStatus = SendAcknowledgedCommand(hidStream, armedStatus, 2, (byte)routeValue, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            if (!CommandStateMatches(armedStatus, 2, (byte)routeValue)) throw new InvalidDataException("Fresh acknowledgement did not report the requested channel route.");
            armedStatus = SendAcknowledgedCommand(hidStream, armedStatus, 3, (byte)gainLevel, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            if (!CommandStateMatches(armedStatus, 3, (byte)gainLevel)) throw new InvalidDataException("Fresh acknowledgement did not report the requested gain.");
            armedStatus = SendAcknowledgedCommand(hidStream, armedStatus, 4, muted ? (byte)1 : (byte)0, TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            if (!CommandStateMatches(armedStatus, 4, muted ? (byte)1 : (byte)0)) throw new InvalidDataException("Fresh acknowledgement did not report the requested mute state.");
        }
        catch (Exception ex)
        {
            return WriteNotRun(outputDirectory, stress, $"HID command arming failed before streaming ({ex.GetType().Name}).", "NOT-RUN", 4, association);
        }

        var waveFormat = new WaveFormat(SampleRate, BitsPerSample, Channels);
        var testFrames = checked((seconds + 2) * SampleRate);
        var pattern = BuildPattern(testFrames);
        var processedPattern = ApplyDeviceProcessingReference(pattern, deviceModeName);
        var expectedPattern = ApplyDeviceOutputControlsReference(processedPattern, routeValue, gainLevel, muted);
        var source = new BufferedPatternProvider(waveFormat, pattern);
        var captureCapacity = checked((seconds + 2) * SampleRate * BlockAlign);
        var captureBytes = new MemoryStream(captureCapacity);
        var rawCaptureBytes = new MemoryStream(captureCapacity);
        var captureBlocks = new List<CaptureBlock>(checked((seconds + 2) * 1000 + 512));
        long captureFileFrames = 0;
        long captureFileRawBytes = 0;
        long captureGaps = 0;
        long captureOverlaps = 0;
        long captureUnalignedBytes = 0;
        var discontinuityFlagBlocks = 0;
        var timestampErrorFlagBlocks = 0;
        var silentFlagBlocks = 0;
        var timedStatusSamples = new List<TimedHidStatus>();
        var statusSampleGate = new object();
        using var statusStop = new CancellationTokenSource();
        string? statusPollingError = null;
        Exception? recordingError = null;
        var stopSignal = new TaskCompletionSource<Exception?>(TaskCreationOptions.RunContinuationsAsynchronously);

        var recorderBuilder = new WasapiRecorderBuilder()
            .WithDevice(captureDevice)
            .WithFormat(waveFormat)
            .WithBufferLength(bufferMs)
            .WithMmcssThreadPriority("Pro Audio");
        if (shareMode == AudioClientShareMode.Shared)
        {
            recorderBuilder.WithSharedMode();
            if (rawCapture) recorderBuilder.WithRawMode();
        }
        using var recorder = shareMode == AudioClientShareMode.Shared ? recorderBuilder.Build() : null;
        using var exclusiveRecorder = shareMode == AudioClientShareMode.Exclusive
            ? new ExclusiveEventWasapiCapture(captureDevice, waveFormat, bufferMs, rawCapture, captureMmcssPriority.Priority)
            : null;

        var captureClientFormat = recorder?.WaveFormat ?? exclusiveRecorder!.WaveFormat;
        if (recorder is not null) recorder.RecordingStopped += (_, e) => stopSignal.TrySetResult(e.Exception);
        if (exclusiveRecorder is not null) exclusiveRecorder.RecordingStopped += ex => stopSignal.TrySetResult(ex);
        void OnCaptureData(ReadOnlySpan<byte> data, AudioClientBufferFlags flags, long devicePosition, long qpcPosition)
        {
            if (data.Length == 0) return;
            var callbackBlockAlign = Math.Max(1, captureClientFormat.BlockAlign);
            var alignedBytes = data.Length - (data.Length % callbackBlockAlign);
            var frames = alignedBytes / callbackBlockAlign;
            if (captureBlocks.Count > 0)
            {
                var previous = captureBlocks[^1];
                var delta = devicePosition - (previous.DevicePosition + previous.Frames);
                if (delta > 0) captureGaps += delta;
                else if (delta < 0) captureOverlaps += -delta;
            }
            var rawFileByteStart = captureFileRawBytes;
            var rawFrameStart = captureFileFrames;
            var unalignedBytes = data.Length - alignedBytes;
            captureBlocks.Add(new CaptureBlock(rawFrameStart, rawFileByteStart, devicePosition, frames, data.Length, unalignedBytes,
                qpcPosition, (int)flags));
            rawCaptureBytes.Write(data);
            captureBytes.Write(data[..alignedBytes]);
            captureFileRawBytes += data.Length;
            captureFileFrames += frames;
            captureUnalignedBytes += unalignedBytes;
            if ((flags & AudioClientBufferFlags.DataDiscontinuity) != 0) discontinuityFlagBlocks++;
            if ((flags & AudioClientBufferFlags.TimestampError) != 0) timestampErrorFlagBlocks++;
            if ((flags & AudioClientBufferFlags.Silent) != 0) silentFlagBlocks++;
        }
        if (recorder is not null) recorder.DataAvailable += OnCaptureData;
        if (exclusiveRecorder is not null) exclusiveRecorder.DataAvailable += OnCaptureData;

        using var player = new WasapiPlayerBuilder()
            .WithDevice(renderDevice)
            .WithLatency(bufferMs)
            .WithMmcssThreadPriority("Pro Audio")
            .ApplyPlayerShareMode(shareMode)
            .Build();
        player.Init(source);

        var outputClientFormat = player.OutputWaveFormat;
        var playbackSessionVolume = PlayerSessionVolumeSnapshot(player);
        var exactFormat = IsExactPcm16Stereo48k(outputClientFormat) && IsExactPcm16Stereo48k(captureClientFormat);
        var playbackTimeline = new List<PlaybackPosition>();
        var timer = new Stopwatch();

        // Reset and establish the cumulative-counter baseline only after the WASAPI
        // clients are initialized. This prevents setup time from turning ordinary
        // startup counters into an unattributed steady-state failure.
        try
        {
            armedStatus = SendAcknowledgedCommand(hidStream, armedStatus, 5, 0,
                TimeSpan.FromMilliseconds(HidAckTimeoutMs));
            if (!CommandStateMatches(armedStatus, 5, 0))
                throw new InvalidDataException("Fresh reset acknowledgement was not valid.");
        }
        catch (Exception ex)
        {
            return WriteNotRun(outputDirectory, stress,
                $"HID diagnostic-counter baseline failed before streaming ({ex.GetType().Name}).", "NOT-RUN", 4, association);
        }
        var callbackInterarrivalStart = ReadHidCallbackInterarrival(hid.Device, hidStream);
        var callbackInterarrivalStartQpc = QpcNow100ns();
        var armedStatusQpc = QpcNow100ns();
        var statusPollingTask = Task.Run(() => PollDeviceStatus(hidStream, armedStatus,
            timedStatusSamples, statusSampleGate, statusStop.Token, error => statusPollingError = error));
        if (recorder is not null) recorder.StartRecording();
        if (exclusiveRecorder is not null) exclusiveRecorder.StartRecording();
        var captureStartObservedQpc = exclusiveRecorder?.CaptureStartedQpc100ns ?? QpcNow100ns();
        var playCallQpc = QpcNow100ns();
        source.StartDiagnostics(playCallQpc, bufferMs);
        player.Play();
        timer.Start();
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
        timer.Stop();
        // Keep the render endpoint active beyond the compared signal window. Calling
        // Stop at the exact window boundary can flush queued WASAPI audio and create
        // a false tail mismatch (or a real transport underrun at the test edge).
        if (renderTailGuardMs > 0)
            await Task.Delay(renderTailGuardMs);
        var playbackStopQpc = QpcNow100ns();
        player.Stop();
        var captureTailDrainMs = Math.Max(100, bufferMs);
        await Task.Delay(captureTailDrainMs);
        try
        {
            if (recorder is not null) recorder.StopRecording();
            if (exclusiveRecorder is not null) exclusiveRecorder.StopRecording();
        }
        catch (Exception ex) { recordingError = ex; }
        try { recordingError ??= await stopSignal.Task.WaitAsync(TimeSpan.FromSeconds(5)); }
        catch (TimeoutException) { recordingError ??= new TimeoutException("WASAPI capture stop callback did not arrive within 5 seconds."); }
        await positionTask;
        await Task.Delay(120);
        statusStop.Cancel();
        await statusPollingTask;
        var renderedBytes = 0L;
        try { renderedBytes = player.GetPosition(); } catch { }
        HidStatus deviceStatus;
        var finalStatusFresh = true;
        long finalStatusQpc;
        try
        {
            deviceStatus = ReadStatusAfter(hidStream, armedStatus, TimeSpan.FromSeconds(3));
            finalStatusQpc = QpcNow100ns();
        }
        catch
        {
            deviceStatus = armedStatus;
            finalStatusQpc = QpcNow100ns();
            finalStatusFresh = false;
        }
        var callbackInterarrivalEnd = ReadHidCallbackInterarrival(hid.Device, hidStream);
        var callbackInterarrivalEndQpc = QpcNow100ns();
        var callbackInterarrivalOutcome = EvaluateCallbackInterarrivalTelemetryOutcome(
            callbackInterarrivalStart, callbackInterarrivalEnd);

        byte[] captureCopy;
        byte[] rawCaptureCopy;
        CaptureBlock[] blocksCopy;
        PlaybackPosition[] timelineCopy;
        TimedHidStatus[] statusSamplesCopy;
        captureCopy = captureBytes.ToArray();
        rawCaptureCopy = rawCaptureBytes.ToArray();
        blocksCopy = captureBlocks.ToArray();
        lock (playbackTimeline) timelineCopy = playbackTimeline.ToArray();
        lock (statusSampleGate) statusSamplesCopy = timedStatusSamples.ToArray();
        if (finalStatusFresh && (statusSamplesCopy.Length == 0 ||
            statusSamplesCopy[^1].Status.StatusSequence != deviceStatus.StatusSequence))
            statusSamplesCopy = statusSamplesCopy.Append(new TimedHidStatus(finalStatusQpc, deviceStatus)).ToArray();

        var capturePath = Path.Combine(outputDirectory, "recording-capture.wav");
        var sourcePath = Path.Combine(outputDirectory, "playback-source.wav");
        var sourceRawPath = Path.Combine(outputDirectory, "playback-source.raw");
        var rawCapturePath = Path.Combine(outputDirectory, "recording-capture.raw");
        if (CanWriteWave(captureClientFormat) && captureCopy.Length % Math.Max(1, captureClientFormat.BlockAlign) == 0)
            WriteWave(capturePath, captureCopy, captureClientFormat);
        else
            capturePath = string.Empty;
        await File.WriteAllBytesAsync(rawCapturePath, rawCaptureCopy);
        var sourcePcm = ToPcmBytes(pattern);
        await File.WriteAllBytesAsync(sourceRawPath, sourcePcm);
        WritePcm16Wave(sourcePath, sourcePcm, SampleRate, Channels);

        var correlation = muted ? new CorrelationResult(0, 0) :
            exactFormat ? FindCorrelation(expectedPattern, captureCopy) : new CorrelationResult(-1, 0);
        var alignmentValid = muted ? exactFormat :
            correlation.CapturedFrameOffset >= 0 && Math.Abs(correlation.Correlation) >= MinimumAlignmentCorrelation;
        var alignedCaptureOffset = muted ? 0 : alignmentValid ? correlation.CapturedFrameOffset : -1;
        var clockDrift = muted
            ? ClockDriftResult.Unavailable("Intentional mute has no signal for sample-correlation clock-drift estimation.")
            : alignmentValid
                ? EstimateClockDrift(expectedPattern, captureCopy, alignedCaptureOffset, seconds, blocksCopy, correlation.Correlation)
                : ClockDriftResult.Unavailable("Identity alignment was not available.");
        var sequentialFileIntegrity = muted
            ? CompareAllCaptureFramesToSilence(captureCopy)
            : CompareAlignedSamples(expectedPattern, captureCopy, alignedCaptureOffset);
        var activeSourceFrames = (long)seconds * SampleRate;
        var integrity = muted ? sequentialFileIntegrity : alignmentValid
            ? CompareAlignedCaptureBlocks(expectedPattern, captureCopy, blocksCopy, clockDrift.Points, activeSourceFrames)
            : sequentialFileIntegrity;
        var captureQpc = !muted && alignmentValid && exactFormat ? EstimateCaptureQpc(correlation.CapturedFrameOffset, blocksCopy) : null;
        var signalStartOutputFrame = (long)Math.Round(WarmupFrames * outputClientFormat.SampleRate / (double)SampleRate);
        var renderQpc = !muted && alignmentValid ? EstimatePlaybackQpc(signalStartOutputFrame, timelineCopy) : null;
        var latencyEstimateMs = captureQpc.HasValue && renderQpc.HasValue
            ? (captureQpc.Value - renderQpc.Value) / 10_000.0
            : (double?)null;

        var minimumComparedFrames = Math.Max(ProbeFrames, (long)seconds * SampleRate - WarmupFrames);
        var captureFrameCount = exactFormat ? captureCopy.Length / BlockAlign : captureCopy.Length / Math.Max(1, captureClientFormat.BlockAlign);
        var statusCounterTiming = SplitStatusCounterDeltas(armedStatus, statusSamplesCopy, armedStatusQpc, playCallQpc,
            playbackStopQpc, WarmupFrames / (double)SampleRate);
        var counterTimingAvailable = statusCounterTiming.State == "MEASURED_FROM_CUMULATIVE_HID_STATUS_INTERVALS";
        var badUsbCounters = HasSteadyStateUsbFault(statusCounterTiming);
        var captureDiscontinuities = captureGaps > 0 || captureOverlaps > 0 || captureUnalignedBytes > 0 || discontinuityFlagBlocks > 0 || timestampErrorFlagBlocks > 0;
        var captureEventWaitTimeouts = exclusiveRecorder?.EventWaitTimeoutCount ?? 0;
        var captureServiceDeadlineMisses = exclusiveRecorder?.HostServiceDeadlineMissCount ?? 0;
        var captureGetBufferErrors = exclusiveRecorder?.GetBufferErrorCount ?? 0;
        var activeSilentFlagBlocks = !muted && alignmentValid && exactFormat
            ? CountFlaggedCaptureBlocksInActiveSource(blocksCopy, clockDrift.Points, activeSourceFrames,
                (int)AudioClientBufferFlags.Silent)
            : 0;
        var captureOutcome = EvaluateCaptureOutcome(exactFormat, alignmentValid, integrity.ComparedFrames, minimumComparedFrames,
            muted ? 1.0 : correlation.Correlation, integrity, recordingError is not null,
            captureDiscontinuities || badUsbCounters || integrity.UnalignedCaptureBlocks > 0,
            captureServiceDeadlineMisses, captureGetBufferErrors, activeSilentFlagBlocks);
        if (captureOutcome == "PASS" && (!counterTimingAvailable || !string.IsNullOrEmpty(statusPollingError)))
            captureOutcome = "INCONCLUSIVE";
        captureOutcome = ApplyEventWaitObservation(captureOutcome, captureEventWaitTimeouts);
        var overallOutcome = CombineOutcomes(captureOutcome, association.Overall, finalStatusFresh);
        var controlStateMatches = deviceStatus.Mode == deviceModeValue && deviceStatus.Route == routeValue &&
            deviceStatus.GainLevel == gainLevel && deviceStatus.Muted == (muted ? 1 : 0);
        if (!controlStateMatches) overallOutcome = "FAIL";
        var reasons = new List<string>();
        if (!controlStateMatches) reasons.Add("Final fresh HID status does not match the requested mode, route, gain, or mute state.");
        if (!exactFormat) reasons.Add("The negotiated render or capture format is not exactly stereo PCM16 at 48 kHz; exact identity comparison was not valid.");
        if (!alignmentValid) reasons.Add("No usable initial stereo PCM correlation was found.");
        if (integrity.ComparedFrames < minimumComparedFrames) reasons.Add($"Only {integrity.ComparedFrames} aligned frames were compared; at least {minimumComparedFrames} were required.");
        if (integrity.MismatchSamples > 0) reasons.Add($"The {deviceModeName} PCM reference had {integrity.MismatchSamples} mismatched scalar samples.");
        if (integrity.UnalignedCaptureBlocks > 0) reasons.Add($"{integrity.UnalignedCaptureBlocks} capture blocks could not be aligned to the deterministic PCM fingerprint; {integrity.UnalignedCaptureFrames} frames remain unverified.");
        if (recordingError is not null) reasons.Add("WASAPI recording stopped with an error.");
        if (captureDiscontinuities) reasons.Add("Capture packet metadata reports a discontinuity, device-position gap/overlap, timestamp error, or non-frame-aligned data.");
        if (badUsbCounters) reasons.Add("Firmware reports nonzero steady-state underflow, stale, dropped, or malformed playback counters; startup and stop-boundary counts are reported separately.");
        if (!counterTimingAvailable && (deviceStatus.UnderflowFrames > 0 || deviceStatus.DroppedFrames > 0 ||
            deviceStatus.InvalidBytes > 0 || deviceStatus.StaleFrames > 0))
            reasons.Add("Cumulative firmware counters are nonzero but their increments could not be attributed to playback phases; this is INCONCLUSIVE unless PCM integrity or capture metadata independently failed.");
        if (captureEventWaitTimeouts > 0) reasons.Add("One or more WASAPI event waits timed out. Packet continuity and exact PCM comparison are retained; timeout alone is not treated as proof of lost audio.");
        if (activeSilentFlagBlocks > 0) reasons.Add($"{activeSilentFlagBlocks} WASAPI silent-flagged capture blocks overlapped the active deterministic source interval.");
        if (captureServiceDeadlineMisses > 0) reasons.Add($"Exclusive WASAPI capture service missed {captureServiceDeadlineMisses} packet deadline(s).");
        if (captureGetBufferErrors > 0) reasons.Add($"Exclusive WASAPI GetBuffer reported {captureGetBufferErrors} recoverable buffer error(s).");
        if (!string.IsNullOrEmpty(statusPollingError)) reasons.Add("Timed HID diagnostic sampling had a read error; cumulative counters remain available, but playback-edge versus steady-state attribution is incomplete.");
        if (!counterTimingAvailable) reasons.Add("Timed HID reports did not provide continuous, sufficiently dense startup/playback/post-stop counter attribution." +
            (statusCounterTiming.Issues.Length == 0 ? string.Empty : " " + string.Join(" ", statusCounterTiming.Issues)));
        if (!finalStatusFresh) reasons.Add("The final HID status did not advance after streaming; final diagnostic counters are stale.");
        if (association.Overall == "INCONCLUSIVE") reasons.Add("PnP container association could not be established for every selected audio/HID interface.");

        var result = new
        {
            schema = "trn01-qualification-v2",
            outcome = overallOutcome,
            exitCode = OutcomeExitCode(overallOutcome),
            reasons,
            startedUtc = runStartedUtc,
            host = new { os = Environment.OSVersion.VersionString, runtime = Environment.Version.ToString() },
            operation = stress ? "sustained" : "roundtrip",
            requestedDurationSeconds = seconds,
            deviceMode = deviceModeName,
            deviceControls = new { route = routeName, gainLevel, muted },
            processingReference = $"{referenceName}; route={routeName}; gain={gainLevel}; muted={muted}",
            renderTailGuardMs,
            playbackRunDurationMs = checked(seconds * 1000 + renderTailGuardMs),
            windowsShareMode = shareMode.ToString(),
            requestedBufferMs = bufferMs,
            captureTailDrainMs,
            captureStartObservedQpc100ns = captureStartObservedQpc,
            captureStartObservationSemantics = exclusiveRecorder is not null
                ? "Host QPC sampled immediately after the exclusive IAudioClient.Start() call succeeded."
                : "Host QPC sampled after NAudio StartRecording returned; its background capture-thread start is not directly observed.",
            windowsAudio = new
            {
                captureRawModeRequested = rawCapture,
                captureSynchronization = "event",
                exclusiveCaptureEventWaitTimeouts = captureEventWaitTimeouts,
                renderEndpointVolumeAtOpen = renderEndpointVolume,
                captureEndpointVolumeAtOpen = captureEndpointVolume,
                playbackSessionVolumeAfterInit = playbackSessionVolume,
            },
            deviceAssociation = association.ToObject(),
            checks = new
            {
                deviceAssociation = association.Overall,
                exactRequestedFormat = exactFormat ? "PASS" : "INCONCLUSIVE",
                captureIntegrity = captureOutcome,
                finalHidStatusFresh = finalStatusFresh,
                controlStateMatches,
            },
            render = new
            {
                streamFormat = FormatInfo(outputClientFormat),
                exactRequestedFormat = IsExactPcm16Stereo48k(outputClientFormat),
                providerReadDiagnostics = source.DiagnosticsToObject(playCallQpc),
            },
            capture = new
            {
                streamFormat = FormatInfo(captureClientFormat),
                exactRequestedFormat = IsExactPcm16Stereo48k(captureClientFormat),
                frames = captureFrameCount,
                alignedPcmBytes = captureCopy.Length,
                rawCaptureBytes = rawCaptureCopy.Length,
                unalignedBytes = captureUnalignedBytes,
                devicePositionGaps = captureGaps,
                devicePositionOverlaps = captureOverlaps,
                blocks = blocksCopy.Length,
                dataDiscontinuityFlagBlocks = discontinuityFlagBlocks,
                timestampErrorFlagBlocks = timestampErrorFlagBlocks,
                silentFlagBlocks = silentFlagBlocks,
                activeSilentFlagBlocks,
                exclusiveCaptureServiceQualification = new
                {
                    metricsAvailable = exclusiveRecorder is not null,
                    hostServiceDeadlineMisses = captureServiceDeadlineMisses,
                    getBufferErrors = captureGetBufferErrors,
                    semantics = "Strict PASS rejects packet deadlines and GetBuffer errors on the direct exclusive capture path. Silent flags are rejected when their device-position interval overlaps the aligned active reference interval."
                },
                exclusiveCaptureService = exclusiveRecorder?.ServiceMetricsToObject(),
                minimumComparedFrames = minimumComparedFrames,
                enoughFramesForRequestedComparison = integrity.ComparedFrames >= minimumComparedFrames,
                alignedComparedDurationSeconds = integrity.ComparedFrames / (double)SampleRate,
            },
            usbHid = new
            {
                statusProtocolVersion = deviceStatus.Version,
                armed = armedStatus.ToObject(),
                final = deviceStatus.ToObject(),
                finalStatusFresh,
                timedSamples = statusSamplesCopy.Select(s => new
                {
                    elapsedAfterPlaybackStartMs = (s.Qpc100ns - playCallQpc) / 10_000.0,
                    status = s.Status.ToObject(),
                }).ToArray(),
                counterTiming = statusCounterTiming,
                pollingError = statusPollingError,
            },
            callbackInterarrivalTelemetry = new
            {
                outcome = callbackInterarrivalOutcome,
                startAfterCounterReset = callbackInterarrivalStart.ToTimedObject(callbackInterarrivalStartQpc),
                endAfterStreamStop = callbackInterarrivalEnd.ToTimedObject(callbackInterarrivalEndQpc),
                verdictScope = "Diagnostic telemetry only. This outcome does not change the roundtrip or sustained PCM qualification verdict.",
            },
            alignment = new
            {
                method = muted ? "Intentional mute: every captured PCM sample checked for zero while firmware playback/capture counters and stream continuity prove active duplex" :
                    $"{ProbeFrames}-frame stereo PCM sample correlation; source starts at {WarmupFrames} frames ({WarmupFrames * 1000.0 / SampleRate:F2} ms) after playback stream position zero",
                state = muted ? "MUTED_SILENCE_CHECK" : alignmentValid ? "ALIGNED" : "LOW_CORRELATION_OR_NOT_FOUND",
                capturedFrameOffset = muted ? (long?)null : correlation.CapturedFrameOffset,
                correlation = muted ? (double?)null : correlation.Correlation,
                minimumAcceptedCorrelation = MinimumAlignmentCorrelation,
                clockDrift = clockDrift.ToObject(),
                expectedPcmSampleIntegrity = integrity,
                digitalIdentitySampleIntegrity = deviceModeName == "identity" && routeValue == 0 && gainLevel == 100 && !muted
                    ? integrity : (SampleIntegrityResult?)null,
                sequentialFileIdentityComparison = muted ? (SampleIntegrityResult?)null : sequentialFileIntegrity,
                muteSilenceIntegrity = muted ? integrity : (SampleIntegrityResult?)null,
                exactFormatMatch = exactFormat,
                estimatedSignalStartOutputFrame = signalStartOutputFrame,
                renderedBytes = renderedBytes,
                playbackPositionSamples = timelineCopy.Length,
                playbackPlayInvocationQpc100ns = playCallQpc,
                playbackStopInvocationQpc100ns = playbackStopQpc,
                playbackPlayInvocationTimestampSemantics = "Host QPC sampled immediately before calling player.Play(); it is not a hardware presentation timestamp.",
                hostSideLatencyEstimate = new
                {
                    state = latencyEstimateMs.HasValue ? "HOST_SIDE_ESTIMATE_NOT_HARDWARE_LATENCY" : "UNAVAILABLE",
                    estimatedRoundtripMs = latencyEstimateMs,
                    source = "Capture packet QPC position minus a linear interpolation between host-poll timestamps around the WASAPI playback audio-clock position at the generated signal start.",
                    limitations = new[]
                    {
                        "The playback QPC values are sampled immediately after GetPosition polling calls and are not hardware presentation timestamps.",
                        "Capture QPC values are WASAPI packet timestamps; host, driver, Windows Audio Engine and endpoint buffering contribute to the estimate.",
                        "This is not USB frame time, firmware-only latency, or a calibrated acoustic/electrical roundtrip measurement.",
                    },
                },
            },
            discontinuities = new
            {
                usbPlaybackFrames = deviceStatus.PlaybackFrames,
                usbCaptureFrames = deviceStatus.CaptureFrames,
                usbLoopbackUnderflowFrames = deviceStatus.UnderflowFrames,
                usbPlaybackDroppedFrames = deviceStatus.DroppedFrames,
                usbMalformedBytes = deviceStatus.InvalidBytes,
                usbStaleFrames = deviceStatus.StaleFrames,
                startupCounterDeltas = statusCounterTiming.Startup.ToObject(),
                startupBoundaryCounterDeltas = statusCounterTiming.StartupBoundary.ToObject(),
                steadyStateCounterDeltas = statusCounterTiming.SteadyState.ToObject(),
                playbackStopBoundaryCounterDeltas = statusCounterTiming.PlaybackStopBoundary.ToObject(),
                postPlaybackCounterDeltas = statusCounterTiming.PostPlayback.ToObject(),
                captureDevicePositionGapFrames = captureGaps,
                captureDevicePositionOverlapFrames = captureOverlaps,
                captureDataDiscontinuityFlagBlocks = discontinuityFlagBlocks,
                captureTimestampErrorFlagBlocks = timestampErrorFlagBlocks,
                captureUnalignedBytes = captureUnalignedBytes,
            },
            recordingError = recordingError is null ? null : new { type = recordingError.GetType().Name, hresult = $"0x{recordingError.HResult:X8}" },
            artifacts = new
            {
                playbackSource = Path.GetFileName(sourcePath),
                playbackSourceRaw = Path.GetFileName(sourceRawPath),
                recordingCapture = string.IsNullOrEmpty(capturePath) ? null : Path.GetFileName(capturePath),
                recordingCaptureRaw = Path.GetFileName(rawCapturePath),
                captureBlockMetadata = "capture-blocks.json",
                playbackSha256 = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(sourcePath))).ToLowerInvariant(),
                playbackPcmSha256 = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(sourceRawPath))).ToLowerInvariant(),
                captureSha256 = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(rawCapturePath))).ToLowerInvariant(),
            },
        };
        var metadata = new
        {
            schema = "trn01-capture-blocks-v1",
            sampleRate = captureClientFormat.SampleRate,
            channels = captureClientFormat.Channels,
            blockAlign = captureClientFormat.BlockAlign,
            note = "Per-callback metadata. DevicePosition and QpcPosition100ns are the values reported by the WASAPI capture callback; flags are retained both numerically and by NAudio enum name.",
            blocks = blocksCopy,
        };
        await File.WriteAllTextAsync(Path.Combine(outputDirectory, "capture-blocks.json"), JsonSerializer.Serialize(metadata, JsonOptions));
        var jsonPath = Path.Combine(outputDirectory, "result.json");
        await File.WriteAllTextAsync(jsonPath, JsonSerializer.Serialize(result, JsonOptions));
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            outcome = overallOutcome,
            operation = stress ? "sustained" : "roundtrip",
            durationSeconds = seconds,
            deviceMode = deviceModeName,
            route = routeName,
            gainLevel,
            muted,
            mode = shareMode.ToString(),
            requestedBufferMs = bufferMs,
            renderTailGuardMs,
            deviceAssociation = association.Overall,
            exactFormat,
            comparedFrames = integrity.ComparedFrames,
            comparedSeconds = integrity.ComparedFrames / (double)SampleRate,
            mismatchSamples = integrity.MismatchSamples,
            maxErrorLsb = integrity.MaxAbsErrorLsb,
            captureDevicePositionGaps = captureGaps,
            captureDevicePositionOverlaps = captureOverlaps,
            firmwareCounters = new
            {
                timing = statusCounterTiming.State,
                samples = statusCounterTiming.Samples,
                steadyUnderflow = statusCounterTiming.SteadyState.UnderflowFrames,
                steadyStaleFrames = statusCounterTiming.SteadyState.StaleFrames,
                playbackStopBoundaryUnderflow = statusCounterTiming.PlaybackStopBoundary.UnderflowFrames,
                postPlaybackUnderflow = statusCounterTiming.PostPlayback.UnderflowFrames,
            },
            exclusiveCaptureEventWaitTimeouts = captureEventWaitTimeouts,
            hostSideLatencyEstimateMs = latencyEstimateMs,
            hostSideLatencySemantics = "Estimate only; includes Windows/driver/endpoint buffering and is not USB frame timing or firmware latency.",
            reasons,
            evidenceDirectoryName = Path.GetFileName(Path.GetFullPath(outputDirectory).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)),
        }, JsonOptions));
        return OutcomeExitCode(overallOutcome);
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

    private static short[] ApplyDeviceProcessingReference(short[] source, string deviceMode)
    {
        if (deviceMode == "identity") return source;
        var expected = (short[])source.Clone();
        if (deviceMode == "waveshaper")
        {
            for (var i = 0; i < expected.Length; i++) expected[i] = SoftClipReference(expected[i]);
        }
        else if (deviceMode == "delay")
        {
            const int delayFrames = 5760;
            var delay = new short[delayFrames * Channels];
            for (var frame = 0; frame < expected.Length / Channels; frame++)
            {
                var index = frame * Channels;
                var delayIndex = (frame % delayFrames) * Channels;
                for (var channel = 0; channel < Channels; channel++)
                {
                    var input = expected[index + channel];
                    var delayed = delay[delayIndex + channel];
                    expected[index + channel] = SaturateToInt16((3 * (int)input + delayed) / 4);
                    delay[delayIndex + channel] = SaturateToInt16((int)input + delayed / 4);
                }
            }
        }
        return expected;
    }

    private static short[] ApplyDeviceOutputControlsReference(short[] source, int route, int gainLevel, bool muted)
    {
        var output = (short[])source.Clone();
        if (muted)
        {
            Array.Clear(output);
            return output;
        }
        var gainQ16 = gainLevel >= 100
            ? 65_536u
            : checked((uint)Math.Round(65_536.0 * Math.Pow(10.0, (-50.0 + gainLevel * 0.5) / 20.0), MidpointRounding.AwayFromZero));
        for (var frame = 0; frame < output.Length / Channels; frame++)
        {
            var index = frame * Channels;
            var left = output[index];
            var right = output[index + 1];
            switch (route)
            {
                case 1: (left, right) = (right, left); break;
                case 2: right = left; break;
                case 3: left = right; break;
                case 4: left = right = (short)(((int)left + right) / 2); break;
                case 0: break;
                default: throw new ArgumentOutOfRangeException(nameof(route));
            }
            output[index] = GainSampleReference(left, gainQ16);
            output[index + 1] = GainSampleReference(right, gainQ16);
        }
        return output;
    }

    private static short GainSampleReference(short sample, uint gainQ16)
    {
        if (gainQ16 == 65_536u) return sample;
        var product = (long)sample * gainQ16;
        var magnitude = Math.Abs(product);
        var scaled = (magnitude + (1L << 15)) >> 16;
        if (product < 0) scaled = -scaled;
        return (short)Math.Clamp(scaled, short.MinValue, short.MaxValue);
    }

    private static short SoftClipReference(short sample)
    {
        var magnitude = Math.Abs((int)sample);
        var index = magnitude >> 7;
        if (index >= 256)
        {
            var saturated = SoftClipTable[256];
            return sample < 0 ? (short)-saturated : saturated;
        }
        var fraction = magnitude & 0x7f;
        var first = (int)SoftClipTable[index];
        var difference = (int)SoftClipTable[index + 1] - first;
        var bias = difference < 0 ? -64 : 64;
        var output = (short)(first + (difference * fraction + bias) / 128);
        return sample < 0 ? (short)-output : output;
    }

    private static short SoftClipTableValue(int magnitude)
    {
        var magnitude64 = (long)magnitude;
        const long scaleSquared = 32768L * 32768L;
        var magnitudeSquared = magnitude64 * magnitude64;
        var numerator = magnitude64 * (27 * scaleSquared + magnitudeSquared);
        var denominator = 27 * scaleSquared + 9 * magnitudeSquared;
        var rounded = (numerator + denominator / 2) / denominator;
        return checked((short)rounded);
    }

    private static short SaturateToInt16(int value) => (short)Math.Clamp(value, short.MinValue, short.MaxValue);

    private delegate void CaptureDataHandler(ReadOnlySpan<byte> data, AudioClientBufferFlags flags,
        long devicePosition, long qpcPosition);

    /// <summary>
    /// NAudio 3.3.0's exclusive recorder uses hnsPeriodicity=0 even when event sync is selected,
    /// which Windows rejects for exclusive event-driven capture. This small capture loop uses the
    /// public AudioClient API and supplies equal buffer and period durations as required by WASAPI.
    /// </summary>
    private sealed class ExclusiveEventWasapiCapture : IDisposable
    {
        private const uint BufferSizeNotAligned = 0x88890019;
        private const long ReferenceTimeUnitsPerSecond = 10_000_000;
        private static readonly long[] HistogramUpperBoundsMicroseconds =
            [10, 25, 50, 100, 250, 500, 1_000, 2_500, 5_000, 10_000, 20_000, 40_000, 60_000, 80_000, 160_000, 320_000];
        private readonly string _deviceId;
        private readonly int _bufferMilliseconds;
        private readonly bool _rawMode;
        private EventWaitHandle? _frameEvent;
        private Thread? _captureThread;
        private volatile bool _stopping;
        private readonly TaskCompletionSource<long> _started = new(TaskCreationOptions.RunContinuationsAsynchronously);
        private readonly long[] _serviceTimeHistogram = new long[HistogramUpperBoundsMicroseconds.Length + 1];
        private readonly long[] _packetArrivalHistogram = new long[HistogramUpperBoundsMicroseconds.Length + 1];
        private readonly long[] _eventWaitDurationHistogram = new long[HistogramUpperBoundsMicroseconds.Length + 1];
        private readonly long[] _eventLoopIntervalHistogram = new long[HistogramUpperBoundsMicroseconds.Length + 1];
        private long _mmcssRegistered;
        private long _mmcssPriorityApplied;
        private long _mmcssPriorityWin32Error;
        private readonly int? _mmcssRelativePriority;
        private long _eventWaitTimeouts;
        private long _eventWaitCount;
        private long _eventSignalReturnCount;
        private long _eventWaitLongerThanPeriodCount;
        private long _eventLoopLongerThanPeriodCount;
        private long _maxEventWaitMicroseconds;
        private long _maxEventLoopIntervalMicroseconds;
        private long _lastEventLoopReturnTicks;
        private readonly EventWaitWindowSample[] _eventWaitWindowSamples = new EventWaitWindowSample[CriticalEventWindowSampleCount];
        private long _previousWindowDrainEndTicks;
        private long _windowLastPacketDevicePosition = -1;
        private long _windowLastPacketFrames;
        private long _bufferEmptyCount;
        private long _bufferErrorCount;
        private long _packetCount;
        private long _deadlineMissCount;
        private long _maxServiceMicroseconds;
        private long _maxPacketArrivalMicroseconds;
        private long _lastPacketQpc100ns;
        private long _negotiatedBufferFrames;
        private long _bufferSizeAlignmentRetries;

        public WaveFormat WaveFormat { get; }
        public long CaptureStartedQpc100ns => _started.Task.IsCompletedSuccessfully ? _started.Task.Result : 0;
        public long EventWaitTimeoutCount => Interlocked.Read(ref _eventWaitTimeouts);
        public long GetBufferErrorCount => Interlocked.Read(ref _bufferErrorCount);
        public long HostServiceDeadlineMissCount => Interlocked.Read(ref _deadlineMissCount);
        public event CaptureDataHandler? DataAvailable;
        public event Action<Exception?>? RecordingStopped;

        public ExclusiveEventWasapiCapture(MMDevice device, WaveFormat format, int bufferMilliseconds, bool rawMode,
            int? mmcssRelativePriority = null)
        {
            _deviceId = device.ID;
            WaveFormat = format;
            _bufferMilliseconds = bufferMilliseconds;
            _rawMode = rawMode;
            _mmcssRelativePriority = mmcssRelativePriority;
        }

        public void StartRecording()
        {
            if (_captureThread is not null) throw new InvalidOperationException("Exclusive capture has already been started.");
            _frameEvent = new EventWaitHandle(false, EventResetMode.AutoReset);
            _captureThread = new Thread(CaptureThread)
            {
                IsBackground = true,
                Name = "TRN-01 exclusive WASAPI capture",
            };
            _captureThread.SetApartmentState(ApartmentState.MTA);
            _captureThread.Start();
            try
            {
                _started.Task.WaitAsync(TimeSpan.FromSeconds(5)).GetAwaiter().GetResult();
            }
            catch
            {
                _stopping = true;
                try { _frameEvent.Set(); } catch (ObjectDisposedException) { }
                _captureThread.Join();
                throw;
            }
        }

        public void StopRecording()
        {
            _stopping = true;
            try { _frameEvent?.Set(); } catch (ObjectDisposedException) { }
        }

        private AudioClient InitializeExclusiveEventClient(MMDevice device, AudioClient client, long duration)
        {
            if (_rawMode) client.SetClientProperties(AudioStreamCategory.Other, AudioClientStreamOptions.Raw);
            try
            {
                client.Initialize(AudioClientShareMode.Exclusive, AudioClientStreamFlags.EventCallback,
                    duration, duration, WaveFormat, Guid.Empty);
            }
            catch (COMException ex) when (unchecked((uint)ex.HResult) == BufferSizeNotAligned)
            {
                // Windows requires a fresh IAudioClient after this alignment result. GetBufferSize
                // supplies the next aligned frame count; retry with that exact duration and period.
                Interlocked.Increment(ref _bufferSizeAlignmentRetries);
                var alignedFrames = client.BufferSize;
                client.Dispose();
                client = device.CreateAudioClient();
                if (_rawMode) client.SetClientProperties(AudioStreamCategory.Other, AudioClientStreamOptions.Raw);
                var alignedDuration = checked((long)Math.Round(
                    alignedFrames * (double)ReferenceTimeUnitsPerSecond / WaveFormat.SampleRate,
                    MidpointRounding.AwayFromZero));
                client.Initialize(AudioClientShareMode.Exclusive, AudioClientStreamFlags.EventCallback,
                    alignedDuration, alignedDuration, WaveFormat, Guid.Empty);
            }
            return client;
        }

        private void CaptureThread()
        {
            Exception? failure = null;
            var taskIndex = 0u;
            var mmcssHandle = AvSetMmThreadCharacteristicsW("Pro Audio", ref taskIndex);
            Interlocked.Exchange(ref _mmcssRegistered, mmcssHandle != IntPtr.Zero ? 1 : 0);
            if (_mmcssRelativePriority is int mmcssPriority)
            {
                var priorityApplied = mmcssHandle != IntPtr.Zero && AvSetMmThreadPriority(mmcssHandle, mmcssPriority);
                Interlocked.Exchange(ref _mmcssPriorityApplied, priorityApplied ? 1 : 0);
                Interlocked.Exchange(ref _mmcssPriorityWin32Error, priorityApplied ? 0 : Marshal.GetLastWin32Error());
            }
            MMDeviceEnumerator? enumerator = null;
            MMDevice? device = null;
            AudioClient? client = null;
            AudioCaptureClient? capture = null;
            try
            {
                enumerator = new MMDeviceEnumerator();
                device = enumerator.GetDevice(_deviceId);
                client = device.CreateAudioClient();
                var duration = checked((long)_bufferMilliseconds * ReferenceTimeUnitsPerSecond / 1000);
                client = InitializeExclusiveEventClient(device, client, duration);
                Interlocked.Exchange(ref _negotiatedBufferFrames, client.BufferSize);
                var silenceBuffer = new byte[checked(client.BufferSize * WaveFormat.BlockAlign)];
                var frameEvent = _frameEvent ?? throw new InvalidOperationException("WASAPI event is unavailable.");
                client.SetEventHandle(frameEvent.SafeWaitHandle.DangerousGetHandle());
                capture = client.AudioCaptureClient;
                client.Start();
                var eventLoopStartTicks = Stopwatch.GetTimestamp();
                _started.TrySetResult(QpcNow100ns());
                while (true)
                {
                    var waitStartTicks = Stopwatch.GetTimestamp();
                    var signaled = frameEvent.WaitOne(3 * _bufferMilliseconds);
                    var waitReturnTicks = Stopwatch.GetTimestamp();
                    var waitTicks = waitReturnTicks - waitStartTicks;
                    var waitUs = Math.Max(0, (long)Math.Round(waitTicks * 1_000_000.0 / Stopwatch.Frequency));
                    var eventIndex = Interlocked.Increment(ref _eventWaitCount);
                    var eventWindowSlot = CriticalEventWindowSlot(eventIndex);
                    var afterPriorDrainToWaitStartUs = eventWindowSlot >= 0 && _previousWindowDrainEndTicks > 0
                        ? Math.Max(0, (long)Math.Round(
                            (waitStartTicks - _previousWindowDrainEndTicks) * 1_000_000.0 / Stopwatch.Frequency))
                        : -1;
                    if (eventWindowSlot >= 0)
                    {
                        _windowLastPacketDevicePosition = -1;
                        _windowLastPacketFrames = 0;
                    }
                    if (signaled) Interlocked.Increment(ref _eventSignalReturnCount);
                    RecordHistogram(_eventWaitDurationHistogram, waitUs);
                    UpdateMaximum(ref _maxEventWaitMicroseconds, waitUs);
                    var longPeriodThresholdUs = _bufferMilliseconds * 1_500L;
                    if (waitUs > longPeriodThresholdUs)
                        Interlocked.Increment(ref _eventWaitLongerThanPeriodCount);
                    var previousReturnTicks = Interlocked.Exchange(ref _lastEventLoopReturnTicks, waitReturnTicks);
                    long loopUs = 0;
                    if (previousReturnTicks > 0 && waitReturnTicks >= previousReturnTicks)
                    {
                        var loopTicks = waitReturnTicks - previousReturnTicks;
                        loopUs = Math.Max(0, (long)Math.Round(loopTicks * 1_000_000.0 / Stopwatch.Frequency));
                        RecordHistogram(_eventLoopIntervalHistogram, loopUs);
                        UpdateMaximum(ref _maxEventLoopIntervalMicroseconds, loopUs);
                        if (loopUs > longPeriodThresholdUs)
                            Interlocked.Increment(ref _eventLoopLongerThanPeriodCount);
                    }
                    if (!signaled && !_stopping) Interlocked.Increment(ref _eventWaitTimeouts);
                    var packetCountBeforeDrain = eventWindowSlot >= 0 ? Interlocked.Read(ref _packetCount) : 0;
                    var emptyDrainCountBefore = eventWindowSlot >= 0 ? Interlocked.Read(ref _bufferEmptyCount) : 0;
                    ReadAvailablePackets(capture, silenceBuffer, eventWindowSlot >= 0);
                    if (eventWindowSlot >= 0)
                    {
                        var drainEndTicks = Stopwatch.GetTimestamp();
                        var packetDrainPassUs = Math.Max(0, (long)Math.Round(
                            (drainEndTicks - waitReturnTicks) * 1_000_000.0 / Stopwatch.Frequency));
                        var packetCountAfterDrain = Interlocked.Read(ref _packetCount);
                        var emptyDrainCountAfter = Interlocked.Read(ref _bufferEmptyCount);
                        var elapsedUs = Math.Max(0, (long)Math.Round(
                            (waitReturnTicks - eventLoopStartTicks) * 1_000_000.0 / Stopwatch.Frequency));
                        _eventWaitWindowSamples[eventWindowSlot] = new EventWaitWindowSample(
                            eventIndex, signaled, elapsedUs, waitUs, loopUs,
                            afterPriorDrainToWaitStartUs, packetDrainPassUs,
                            packetCountAfterDrain - packetCountBeforeDrain,
                            emptyDrainCountAfter - emptyDrainCountBefore,
                            _windowLastPacketDevicePosition, _windowLastPacketFrames);
                        _previousWindowDrainEndTicks = drainEndTicks;
                    }
                    if (_stopping) break;
                }
            }
            catch (Exception ex)
            {
                failure = ex;
                _started.TrySetException(ex);
            }
            finally
            {
                if (!_started.Task.IsCompleted)
                    _started.TrySetException(failure ?? new InvalidOperationException("Exclusive capture stopped before WASAPI start completed."));
                try { client?.Stop(); } catch { }
                try { client?.Reset(); } catch { }
                capture?.Dispose();
                client?.Dispose();
                device?.Dispose();
                enumerator?.Dispose();
                if (mmcssHandle != IntPtr.Zero) AvRevertMmThreadCharacteristics(mmcssHandle);
                RecordingStopped?.Invoke(failure);
            }
        }

        private void ReadAvailablePackets(AudioCaptureClient capture, byte[] silenceBuffer, bool retainWindowPacketPosition)
        {
            while (true)
            {
                var serviceStart = Stopwatch.GetTimestamp();
                CaptureBufferLease lease;
                try
                {
                    lease = capture.GetBufferLease(WaveFormat.BlockAlign);
                }
                catch (CoreAudioException ex) when (IsRetryableCaptureBufferError(ex.HResult))
                {
                    Interlocked.Increment(ref _bufferErrorCount);
                    break;
                }

                var servicedFrames = lease.FrameCount;
                using (lease)
                {
                    var packetDisposition = ClassifyCapturePacket(servicedFrames);
                    if (packetDisposition == CapturePacketDisposition.Empty)
                    {
                        Interlocked.Increment(ref _bufferEmptyCount);
                        break;
                    }
                    if (packetDisposition == CapturePacketDisposition.Invalid)
                        throw new InvalidDataException($"WASAPI returned invalid packet frame count {servicedFrames}.");

                    var packetLength = lease.Buffer.Length;
                    if (packetLength > silenceBuffer.Length)
                        throw new InvalidDataException($"WASAPI packet {packetLength} exceeds the preallocated silent packet buffer {silenceBuffer.Length}.");
                    if (retainWindowPacketPosition)
                    {
                        _windowLastPacketDevicePosition = lease.DevicePosition;
                        _windowLastPacketFrames = servicedFrames;
                    }
                    var qpcPosition = lease.QPCPosition;
                    if (qpcPosition > 0)
                    {
                        var previousQpc = Interlocked.Exchange(ref _lastPacketQpc100ns, qpcPosition);
                        if (previousQpc > 0 && qpcPosition >= previousQpc)
                        {
                            var intervalUs = (qpcPosition - previousQpc) / 10;
                            RecordHistogram(_packetArrivalHistogram, intervalUs);
                            UpdateMaximum(ref _maxPacketArrivalMicroseconds, intervalUs);
                        }
                    }

                    if ((lease.Flags & AudioClientBufferFlags.Silent) != 0)
                        DataAvailable?.Invoke(silenceBuffer.AsSpan(0, packetLength), lease.Flags, lease.DevicePosition, qpcPosition);
                    else
                        DataAvailable?.Invoke(lease.Buffer, lease.Flags, lease.DevicePosition, qpcPosition);

                    Interlocked.Increment(ref _packetCount);
                }

                var serviceTicks = Stopwatch.GetTimestamp() - serviceStart;
                var serviceUs = Math.Max(0, (long)Math.Round(serviceTicks * 1_000_000.0 / Stopwatch.Frequency));
                RecordHistogram(_serviceTimeHistogram, serviceUs);
                UpdateMaximum(ref _maxServiceMicroseconds, serviceUs);
                if (serviceTicks * (long)WaveFormat.SampleRate > (long)servicedFrames * Stopwatch.Frequency)
                    Interlocked.Increment(ref _deadlineMissCount);
            }
        }

        private static void RecordHistogram(long[] histogram, long valueMicroseconds)
        {
            var bucket = 0;
            while (bucket < HistogramUpperBoundsMicroseconds.Length && valueMicroseconds > HistogramUpperBoundsMicroseconds[bucket])
                bucket++;
            Interlocked.Increment(ref histogram[bucket]);
        }

        private static void UpdateMaximum(ref long maximum, long value)
        {
            var current = Interlocked.Read(ref maximum);
            while (value > current)
            {
                var observed = Interlocked.CompareExchange(ref maximum, value, current);
                if (observed == current) return;
                current = observed;
            }
        }

        private static long PercentileUpperBound(long[] histogram, long count, double percentile)
        {
            if (count == 0) return 0;
            var target = (long)Math.Ceiling(count * percentile);
            long seen = 0;
            for (var i = 0; i < histogram.Length; i++)
            {
                seen += Interlocked.Read(ref histogram[i]);
                if (seen >= target)
                    return i < HistogramUpperBoundsMicroseconds.Length ? HistogramUpperBoundsMicroseconds[i] : -1;
            }
            return -1;
        }

        private object HistogramToObject(long[] histogram)
        {
            long count = 0;
            for (var i = 0; i < histogram.Length; i++) count += Interlocked.Read(ref histogram[i]);
            return new
            {
                samples = count,
                p50UpperBoundUs = PercentileUpperBound(histogram, count, 0.50),
                p95UpperBoundUs = PercentileUpperBound(histogram, count, 0.95),
                p99UpperBoundUs = PercentileUpperBound(histogram, count, 0.99),
                over10msSamples = CountOver10Milliseconds(histogram),
            };
        }

        private static long CountOver10Milliseconds(long[] histogram)
        {
            var tenMillisecondBucket = Array.IndexOf(HistogramUpperBoundsMicroseconds, 10_000);
            if (tenMillisecondBucket < 0 || histogram.Length != HistogramUpperBoundsMicroseconds.Length + 1)
                throw new InvalidOperationException("WASAPI histogram does not match its bucket definitions.");
            long count = 0;
            for (var i = tenMillisecondBucket + 1; i < histogram.Length; i++)
                count += Interlocked.Read(ref histogram[i]);
            return count;
        }

        internal static bool HistogramRangeSelfCheck()
        {
            var histogram = new long[HistogramUpperBoundsMicroseconds.Length + 1];
            histogram[Array.IndexOf(HistogramUpperBoundsMicroseconds, 10_000)] = 2;
            histogram[Array.IndexOf(HistogramUpperBoundsMicroseconds, 20_000)] = 3;
            histogram[^1] = 5;
            return PercentileUpperBound(histogram, 10, 0.50) == 20_000 &&
                PercentileUpperBound(histogram, 10, 0.95) == -1 &&
                CountOver10Milliseconds(histogram) == 8;
        }

        public object ServiceMetricsToObject() => new
        {
            contract = "exclusive IAudioCaptureClient.GetBuffer/ReleaseBuffer drain; no GetNextPacketSize",
            captureComApartment = "MTA; client created, initialized, started, serviced and released on the capture thread",
            mmcssRequested = "Pro Audio",
            mmcssRegistered = Interlocked.Read(ref _mmcssRegistered) != 0,
            mmcssRelativePriorityRequested = MmcssRelativePriorityName(_mmcssRelativePriority),
            mmcssRelativePriorityApplied = _mmcssRelativePriority is null ? (bool?)null : Interlocked.Read(ref _mmcssPriorityApplied) != 0,
            mmcssRelativePriorityWin32Error = Interlocked.Read(ref _mmcssPriorityWin32Error),
            requestedBufferMs = _bufferMilliseconds,
            negotiatedBufferFrames = Interlocked.Read(ref _negotiatedBufferFrames),
            negotiatedBufferMs = Interlocked.Read(ref _negotiatedBufferFrames) * 1000.0 / WaveFormat.SampleRate,
            bufferSizeAlignmentRetries = Interlocked.Read(ref _bufferSizeAlignmentRetries),
            eventWaitTimeouts = EventWaitTimeoutCount,
            eventWaitTiming = new
            {
                waitCalls = Interlocked.Read(ref _eventWaitCount),
                signalReturns = Interlocked.Read(ref _eventSignalReturnCount),
                longerThan1_5RequestedPeriodCount = Interlocked.Read(ref _eventWaitLongerThanPeriodCount),
                maxWaitElapsedUs = Interlocked.Read(ref _maxEventWaitMicroseconds),
                waitElapsed = HistogramToObject(_eventWaitDurationHistogram),
                semantics = "QPC time spent inside WaitOne; includes blocking and thread wake/scheduling delay, not a USB transfer timestamp.",
            },
            eventLoopReturnInterval = new
            {
                intervals = Math.Max(0, Interlocked.Read(ref _eventWaitCount) - 1),
                longerThan1_5RequestedPeriodCount = Interlocked.Read(ref _eventLoopLongerThanPeriodCount),
                maxObservedUs = Interlocked.Read(ref _maxEventLoopIntervalMicroseconds),
                distribution = HistogramToObject(_eventLoopIntervalHistogram),
                semantics = "QPC interval between successive WaitOne returns; includes intervening packet-drain work and scheduling delay, not an endpoint packet interval.",
            },
            criticalEventWaitWindow = new
            {
                firstWaitIndex = CriticalEventWindowFirstWaitIndex,
                lastWaitIndex = CriticalEventWindowFirstWaitIndex + CriticalEventWindowSampleCount - 1,
                samples = _eventWaitWindowSamples.Where(sample => sample.WaitIndex != 0).ToArray(),
                semantics = "Bounded host trace around WaitOne index 10,000. afterPriorDrainToWaitStartUs measures host-thread time after the previous packet drain ended and before this WaitOne began; packetDrainPassUs measures time from this WaitOne return through the next drain end. It also records WaitOne elapsed time, inter-return interval, per-pass packet/empty-drain counts, and the last serviced WASAPI device position. These are host-side timings, not USB bus timestamps; compare device positions to capture-block metadata.",
            },
            zeroFrameDrainEndCount = Interlocked.Read(ref _bufferEmptyCount),
            getBufferErrorCount = Interlocked.Read(ref _bufferErrorCount),
            packetsServiced = Interlocked.Read(ref _packetCount),
            hostServiceDeadlineMisses = Interlocked.Read(ref _deadlineMissCount),
            hostPacketServiceTime = new
            {
                maxObservedUs = Interlocked.Read(ref _maxServiceMicroseconds),
                distribution = HistogramToObject(_serviceTimeHistogram),
            },
            packetQpcInterarrival = new
            {
                maxObservedUs = Interlocked.Read(ref _maxPacketArrivalMicroseconds),
                distribution = HistogramToObject(_packetArrivalHistogram),
            },
        };

        public void Dispose()
        {
            StopRecording();
            _captureThread?.Join();
            _frameEvent?.Dispose();
            _frameEvent = null;
        }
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

    private static SampleIntegrityResult CompareAllCaptureFramesToSilence(byte[] capture)
    {
        var comparedSamples = capture.Length / sizeof(short);
        var comparedFrames = comparedSamples / Channels;
        var exactSamples = 0L;
        long sumSquaredError = 0;
        var maxAbsError = 0;
        for (var offset = 0; offset + sizeof(short) <= capture.Length; offset += sizeof(short))
        {
            var sample = (short)(capture[offset] | (capture[offset + 1] << 8));
            var error = Math.Abs((int)sample);
            if (error == 0) exactSamples++;
            sumSquaredError += (long)error * error;
            if (error > maxAbsError) maxAbsError = error;
        }
        return new SampleIntegrityResult(comparedFrames, comparedSamples, exactSamples,
            comparedSamples - exactSamples, maxAbsError,
            comparedSamples == 0 ? null : Math.Sqrt(sumSquaredError / (double)comparedSamples),
            0, 0, 0);
    }

    private static SampleIntegrityResult CompareAlignedSamples(short[] source, byte[] capture, long capturedFrameOffset)
    {
        var captureFrames = capture.Length / BlockAlign;
        if (capturedFrameOffset < 0 || capturedFrameOffset >= captureFrames)
            return new SampleIntegrityResult(0, 0, 0, 0, 0, null, Math.Max(0, source.Length / Channels - WarmupFrames), Math.Max(0, captureFrames), capturedFrameOffset);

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
        return new SampleIntegrityResult(
            comparedFrames,
            comparedSamples,
            exactSamples,
            comparedSamples - exactSamples,
            maxAbsError,
            comparedSamples == 0 ? null : Math.Sqrt(sumSquaredError / (double)comparedSamples),
            availableSourceFrames - comparedFrames,
            captureFrames - capturedFrameOffset - comparedFrames,
            capturedFrameOffset);
    }

    private static SampleIntegrityResult CompareAlignedCaptureBlocks(short[] source, byte[] capture,
        CaptureBlock[] blocks, ClockDriftPoint[] anchors, long activeSourceFrames)
    {
        var captureFrames = capture.Length / BlockAlign;
        if (blocks.Length == 0 || anchors.Length == 0)
            return new SampleIntegrityResult(0, 0, 0, 0, 0, null,
                Math.Max(0, activeSourceFrames - WarmupFrames), captureFrames, -1,
                captureFrames, 0, blocks.Length);

        long comparedFrames = 0;
        long comparedSamples = 0;
        long exactSamples = 0;
        long sumSquaredError = 0;
        long unalignedCaptureFrames = 0;
        var alignedBlocks = 0;
        var unalignedBlocks = 0;
        var maxAbsError = 0;
        var firstCaptureFrame = -1L;
        var firstAnchor = anchors[0];

        foreach (var block in blocks)
        {
            if (block.DevicePosition + block.Frames <= firstAnchor.CapturedDevicePosition) continue;
            var startOffsetInBlock = (int)Math.Max(0, firstAnchor.CapturedDevicePosition - block.DevicePosition);
            var blockStartFileFrame = block.FileFrameStart + startOffsetInBlock;
            var blockStartDevicePosition = block.DevicePosition + startOffsetInBlock;
            var expectedSourceStart = firstAnchor.SourceFrame + (blockStartDevicePosition - firstAnchor.CapturedDevicePosition);
            var blockFramesInCapture = (int)Math.Max(0, Math.Min(block.Frames - startOffsetInBlock, captureFrames - blockStartFileFrame));
            if (blockFramesInCapture <= 0) continue;
            alignedBlocks++;
            for (var frameInBlock = 0; frameInBlock < blockFramesInCapture; frameInBlock++)
            {
                var fileFrame = blockStartFileFrame + frameInBlock;
                if (fileFrame < 0 || fileFrame >= captureFrames) continue;
                // Device positions define the only permitted mapping after the first
                // correlation anchor. Never re-correlate each callback independently:
                // doing so can hide an inserted, dropped, or duplicated source frame.
                var expectedSourceFrame = expectedSourceStart + frameInBlock;
                if (expectedSourceFrame < WarmupFrames || expectedSourceFrame >= activeSourceFrames ||
                    expectedSourceFrame >= source.Length / Channels) continue;

                if (firstCaptureFrame < 0) firstCaptureFrame = fileFrame;
                comparedFrames++;
                for (var channel = 0; channel < Channels; channel++)
                {
                    var expected = source[checked((int)(expectedSourceFrame * Channels + channel))];
                    var byteIndex = checked((int)(fileFrame * BlockAlign + channel * sizeof(short)));
                    var actual = (short)(capture[byteIndex] | (capture[byteIndex + 1] << 8));
                    var error = Math.Abs((int)actual - expected);
                    comparedSamples++;
                    if (error == 0) exactSamples++;
                    sumSquaredError += (long)error * error;
                    if (error > maxAbsError) maxAbsError = error;
                }
            }
        }

        return new SampleIntegrityResult(
            comparedFrames,
            comparedSamples,
            exactSamples,
            comparedSamples - exactSamples,
            maxAbsError,
            comparedSamples == 0 ? null : Math.Sqrt(sumSquaredError / (double)comparedSamples),
            Math.Max(0, activeSourceFrames - WarmupFrames - comparedFrames),
            Math.Max(0, captureFrames - comparedFrames),
            firstCaptureFrame,
            unalignedCaptureFrames,
            alignedBlocks,
            unalignedBlocks);
    }

    private static ClockDriftResult EstimateClockDrift(short[] source, byte[] capture, long initialCaptureOffset,
        int requestedSeconds, CaptureBlock[]? blocks = null, double initialCorrelation = 1)
    {
        var captureFrames = capture.Length / BlockAlign;
        if (initialCaptureOffset < 0 || initialCaptureOffset >= captureFrames)
            return ClockDriftResult.Unavailable("No initial PCM correlation was found.", requestedSeconds);

        long initialDevicePosition;
        if (blocks is { Length: > 0 })
        {
            var initialBlock = FindBlockForFileFrame(blocks, initialCaptureOffset);
            if (initialBlock is null)
                return ClockDriftResult.Unavailable("Initial correlated frame has no matching WASAPI device-position metadata.", requestedSeconds);
            initialDevicePosition = initialBlock.Value.DevicePosition + (initialCaptureOffset - initialBlock.Value.FileFrameStart);
        }
        else
        {
            initialDevicePosition = initialCaptureOffset;
        }

        var points = new List<ClockDriftPoint>();
        var initialSourceFrame = WarmupFrames;
        points.Add(new ClockDriftPoint(0, initialSourceFrame, initialCaptureOffset, initialDevicePosition, 0, initialCorrelation));
        var priorDevicePosition = initialDevicePosition;
        for (var elapsed = ClockProbeIntervalSeconds; elapsed < requestedSeconds; elapsed += ClockProbeIntervalSeconds)
        {
            var sourceStartFrame = WarmupFrames + elapsed * SampleRate;
            if (sourceStartFrame + ProbeFrames > source.Length / Channels) break;

            var centerDevicePosition = priorDevicePosition + SampleRate * ClockProbeIntervalSeconds;
            var bestRawOffset = -1L;
            var bestDevicePosition = 0L;
            var bestCorrelation = double.NegativeInfinity;
            for (var devicePosition = centerDevicePosition - ClockProbeSearchRadiusFrames;
                 devicePosition <= centerDevicePosition + ClockProbeSearchRadiusFrames;
                 devicePosition++)
            {
                long rawOffset;
                if (blocks is { Length: > 0 })
                {
                    if (!TryMapDeviceWindowToFileFrame(blocks, devicePosition, ProbeFrames, out rawOffset)) continue;
                }
                else
                {
                    rawOffset = devicePosition;
                }
                if (rawOffset < 0 || rawOffset + ProbeFrames > captureFrames) continue;

                var normalized = CorrelateAt(source, capture, sourceStartFrame, (int)rawOffset, 1);
                if (bestRawOffset < 0 || Math.Abs(normalized) > Math.Abs(bestCorrelation))
                {
                    bestRawOffset = rawOffset;
                    bestDevicePosition = devicePosition;
                    bestCorrelation = normalized;
                }
            }
            if (bestRawOffset < 0 || Math.Abs(bestCorrelation) < MinimumAlignmentCorrelation) break;

            var delta = bestDevicePosition - (initialDevicePosition + elapsed * SampleRate);
            points.Add(new ClockDriftPoint(elapsed, sourceStartFrame, bestRawOffset, bestDevicePosition, delta, bestCorrelation));
            priorDevicePosition = bestDevicePosition;
        }

        const string method = "One 512-frame correlation window per second, searched by WASAPI device position; the search compensates for capture-file gaps and uses a ±128-frame drift window.";
        var partialReason = points.Count < requestedSeconds
            ? $"Only {points.Count} of {requestedSeconds} requested one-second correlation points were available; the observed prefix ends at {points[^1].ElapsedSeconds} s. The reported slope, if present, does not describe the full run."
            : null;
        if (points.Count < 2)
            return new ClockDriftResult("PARTIAL_MEASUREMENT", method, null, points.ToArray(),
                partialReason ?? "Fewer than two correlation windows were available.", requestedSeconds);

        var meanX = points.Average(p => (double)p.ElapsedSeconds);
        var meanY = points.Average(p => (double)p.DeltaFramesFromNominal);
        var numerator = points.Sum(p => (p.ElapsedSeconds - meanX) * (p.DeltaFramesFromNominal - meanY));
        var denominator = points.Sum(p => Math.Pow(p.ElapsedSeconds - meanX, 2));
        var slopeFramesPerSecond = denominator == 0 ? 0 : numerator / denominator;
        return new ClockDriftResult(partialReason is null ? "MEASURED_FROM_PCM_CORRELATION" : "PARTIAL_MEASUREMENT",
            method, slopeFramesPerSecond, points.ToArray(), partialReason, requestedSeconds);
    }

    private static CaptureBlock? FindBlockForFileFrame(CaptureBlock[] blocks, long fileFrame)
    {
        foreach (var block in blocks)
        {
            var withinBlock = fileFrame - block.FileFrameStart;
            if (withinBlock >= 0 && withinBlock < block.Frames) return block;
        }
        return null;
    }

    private static bool TryMapDeviceWindowToFileFrame(CaptureBlock[] blocks, long devicePosition,
        int windowFrames, out long fileFrame)
    {
        fileFrame = -1;
        if (windowFrames <= 0) return false;
        var startBlock = FindBlockForDevicePosition(blocks, devicePosition);
        var endBlock = FindBlockForDevicePosition(blocks, devicePosition + windowFrames - 1);
        if (startBlock is null || endBlock is null) return false;
        var start = startBlock.Value.FileFrameStart + (devicePosition - startBlock.Value.DevicePosition);
        var end = endBlock.Value.FileFrameStart + (devicePosition + windowFrames - 1 - endBlock.Value.DevicePosition);
        if (end - start != windowFrames - 1) return false;
        fileFrame = start;
        return true;
    }

    private static CaptureBlock? FindBlockForDevicePosition(CaptureBlock[] blocks, long devicePosition)
    {
        foreach (var block in blocks)
        {
            var withinBlock = devicePosition - block.DevicePosition;
            if (withinBlock >= 0 && withinBlock < block.Frames) return block;
        }
        return null;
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

    private static byte[] SwapStereoFrames(byte[] pcm)
    {
        var result = (byte[])pcm.Clone();
        var completeBytes = result.Length - result.Length % BlockAlign;
        for (var offset = 0; offset < completeBytes; offset += BlockAlign)
        {
            (result[offset], result[offset + 2]) = (result[offset + 2], result[offset]);
            (result[offset + 1], result[offset + 3]) = (result[offset + 3], result[offset + 1]);
        }
        return result;
    }

    private static byte[] InsertStereoFrame(byte[] pcm, int frameIndex, bool duplicatePrevious)
    {
        var completeFrames = pcm.Length / BlockAlign;
        frameIndex = Math.Clamp(frameIndex, 0, completeFrames);
        var result = new byte[checked(pcm.Length + BlockAlign)];
        var byteIndex = frameIndex * BlockAlign;
        Array.Copy(pcm, 0, result, 0, byteIndex);
        if (duplicatePrevious && frameIndex > 0)
            Array.Copy(pcm, byteIndex - BlockAlign, result, byteIndex, BlockAlign);
        Array.Copy(pcm, byteIndex, result, byteIndex + BlockAlign, pcm.Length - byteIndex);
        return result;
    }

    private static byte[] DeleteStereoFrame(byte[] pcm, int frameIndex)
    {
        var completeFrames = pcm.Length / BlockAlign;
        if (frameIndex < 0 || frameIndex >= completeFrames) throw new ArgumentOutOfRangeException(nameof(frameIndex));
        var byteIndex = frameIndex * BlockAlign;
        var result = new byte[pcm.Length - BlockAlign];
        Array.Copy(pcm, 0, result, 0, byteIndex);
        Array.Copy(pcm, byteIndex + BlockAlign, result, byteIndex, pcm.Length - byteIndex - BlockAlign);
        return result;
    }

    private static bool HasIncompleteStereoFrame(byte[] pcm) => pcm.Length % BlockAlign != 0;

    private static bool ThrowsIOException(Action action)
    {
        try { action(); return false; }
        catch (IOException) { return true; }
    }

    private static byte[] BuildTestHidStatusPayload()
    {
        var bytes = new byte[HidStatusPayloadLength];
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(0, 4), 0x12345678);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(4, 4), 0x23456789);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(8, 4), 3);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(12, 4), 4);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(16, 4), 5);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(20, 4), 6);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(24, 4), 7);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(28, 2), 8);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(30, 2), 9);
        bytes[32] = 1;
        bytes[33] = 0;
        bytes[34] = 100;
        bytes[35] = 0;
        bytes[36] = 0x0D;
        bytes[37] = 2;
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(38, 2), 0x1234);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(40, 2), 0x2345);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(42, 2), 0x3456);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(44, 2), 0x4567);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(46, 2), 0x5678);
        return bytes;
    }

    private static byte[] BuildTestHidPerformancePayload()
    {
        var bytes = new byte[HidPerformancePayloadLength];
        bytes[0] = 1;
        bytes[1] = 1;
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(2, 2), 240);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(4, 4), SampleRate);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(8, 4), 8);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(12, 4), 384);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(16, 4), 120_000);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(20, 4), 1);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(24, 2), 1_800);
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(26, 2), 320);
        uint[] histogram = [1, 1, 1, 0, 2, 2, 1, 0];
        for (var i = 0; i < histogram.Length; i++)
            BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(28 + i * 4, 4), histogram[i]);
        return bytes;
    }

    private static Dictionary<string, byte[]> ReadCallbackInterarrivalGoldenVectors()
    {
        var path = Path.Combine(AppContext.BaseDirectory, "callback-interarrival-golden.txt");
        if (!File.Exists(path))
            throw new InvalidOperationException($"The shared callback interarrival golden vectors are missing: {path}.");

        var vectors = new Dictionary<string, byte[]>(StringComparer.Ordinal);
        foreach (var line in File.ReadAllLines(path))
        {
            if (string.IsNullOrWhiteSpace(line)) continue;
            var separator = line.IndexOf('=');
            if (separator <= 0 || separator == line.Length - 1)
                throw new InvalidDataException("The callback interarrival golden-vector file contains a malformed line.");
            var name = line[..separator];
            var payload = Convert.FromHexString(line[(separator + 1)..]);
            if (payload.Length != HidCallbackInterarrivalPayloadLength || !vectors.TryAdd(name, payload))
                throw new InvalidDataException($"The callback interarrival golden vector '{name}' has an invalid length or duplicate name.");
        }

        string[] expectedNames = ["measured", "reset-seed", "zero-delta", "cross-core", "saturated"];
        if (vectors.Count != expectedNames.Length || expectedNames.Any(name => !vectors.ContainsKey(name)))
            throw new InvalidDataException("The shared callback interarrival golden vectors do not contain the expected case set.");
        return vectors;
    }

    private static Dictionary<string, byte[]> ReadCallbackBoundaryGoldenVectors()
    {
        var path = Path.Combine(AppContext.BaseDirectory, "callback-boundary-golden.txt");
        if (!File.Exists(path))
            throw new InvalidOperationException($"The shared callback-boundary golden vectors are missing: {path}.");

        var vectors = new Dictionary<string, byte[]>(StringComparer.Ordinal);
        foreach (var line in File.ReadAllLines(path))
        {
            if (string.IsNullOrWhiteSpace(line)) continue;
            var separator = line.IndexOf('=');
            if (separator <= 0 || separator == line.Length - 1)
                throw new InvalidDataException("The callback-boundary golden-vector file contains a malformed line.");
            var name = line[..separator];
            var payload = Convert.FromHexString(line[(separator + 1)..]);
            if (payload.Length != HidCallbackBoundaryPayloadLength || !vectors.TryAdd(name, payload))
                throw new InvalidDataException($"The callback-boundary golden vector '{name}' has an invalid length or duplicate name.");
        }

        string[] expectedNames = ["measured", "reset-race", "lifecycle-race", "generation-after-valid", "wrap", "cross-core", "zero-delta", "saturated"];
        if (vectors.Count != expectedNames.Length || expectedNames.Any(name => !vectors.ContainsKey(name)))
            throw new InvalidDataException("The shared callback-boundary golden vectors do not contain the expected case set.");
        return vectors;
    }

    private static byte[] BuildLegacyZeroDeltaPayload()
    {
        var bytes = new byte[HidCallbackInterarrivalPayloadLength];
        bytes[0] = HidCallbackInterarrivalPreviousVersion;
        bytes[1] = 1; // core 0 observed; version 1 had no explicit ambiguity flag
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(2, 2), 240);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(4, 4), HidCallbackInterarrivalSampleRateHz);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(8, 4), 240_000);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(12, 4), 2);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(20, 4), 240_000);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(24, 4), 240_000);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(28, 4), 1);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(28 + 3 * 4, 4), 1);
        return bytes;
    }

    private static byte[] BuildMaximalHidCallbackInterarrivalPayload()
    {
        var bytes = new byte[HidCallbackInterarrivalPayloadLength];
        bytes[0] = HidCallbackInterarrivalVersion;
        bytes[1] = 1;
        BinaryPrimitives.WriteUInt16LittleEndian(bytes.AsSpan(2, 2), 240);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(4, 4), HidCallbackInterarrivalSampleRateHz);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(8, 4), 240_000);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(12, 4), 1_000);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(16, 4), uint.MaxValue);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(20, 4), uint.MaxValue);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(24, 4), uint.MaxValue - 240_000);
        BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(56, 4), 1_000);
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
            throw new IOException("Could not open the selected HID interface.");
        stream.ReadTimeout = 3000;
        stream.WriteTimeout = 3000;
        return (device, stream);
    }

    private static HidStatus SendAcknowledgedCommand(HidStream stream, HidStatus baseline, byte command, byte value, TimeSpan timeout)
    {
        var sequence = NextSequence(baseline.CommandSequence);
        // Report ID 1 plus eight payload bytes: command, value, nonzero sequence LE, and four reserved zero bytes.
        var report = new byte[9];
        report[0] = HidCommandReportId;
        report[1] = command;
        report[2] = value;
        BinaryPrimitives.WriteUInt16LittleEndian(report.AsSpan(3, 2), sequence);
        stream.Write(report, 0, report.Length);

        var deadline = DateTime.UtcNow + timeout;
        while (DateTime.UtcNow < deadline)
        {
            var remaining = deadline - DateTime.UtcNow;
            HidStatus candidate;
            try { candidate = ReadHidStatus(stream, remaining); }
            catch (Exception ex) when (ex is TimeoutException or IOException)
            {
                throw new TimeoutException($"No fresh HID acknowledgement for command sequence {sequence} arrived within {timeout.TotalMilliseconds:0} ms; last report error type: {ex.GetType().Name}.", ex);
            }
            if (IsFreshAcknowledgement(candidate, baseline, sequence))
                return candidate;
        }
        throw new TimeoutException($"No fresh HID acknowledgement for command sequence {sequence} arrived within {timeout.TotalMilliseconds:0} ms.");
    }

    private static HidStatus ReadStatusAfter(HidStream stream, HidStatus baseline, TimeSpan timeout)
    {
        var deadline = DateTime.UtcNow + timeout;
        while (DateTime.UtcNow < deadline)
        {
            var candidate = ReadHidStatus(stream, deadline - DateTime.UtcNow);
            if (SequenceAdvanced(candidate.StatusSequence, baseline.StatusSequence)) return candidate;
        }
        throw new TimeoutException("No fresh HID status report arrived after streaming.");
    }

    private static HidStatus ReadFreshStatus(HidStream stream, TimeSpan timeout)
    {
        var baseline = ReadHidStatus(stream, timeout);
        return ReadStatusAfter(stream, baseline, timeout);
    }

    private static bool IsFreshAcknowledgement(HidStatus candidate, HidStatus baseline, ushort expectedSequence) =>
        SequenceAdvanced(candidate.StatusSequence, baseline.StatusSequence) &&
        candidate.CommandSequence == expectedSequence && candidate.AppliedSequence == expectedSequence;

    private static bool SequenceAdvanced(ushort candidate, ushort baseline) =>
        unchecked((short)(ushort)(candidate - baseline)) > 0;

    private static bool IsFreshStatusAt(TimedHidStatus? sample, HidStatus baseline, long observationQpc100ns,
        long maximumAge100ns = 5_000_000)
    {
        if (sample is not { } timed || timed.Qpc100ns > observationQpc100ns ||
            observationQpc100ns - timed.Qpc100ns > maximumAge100ns)
            return false;
        return SequenceAdvanced(timed.Status.StatusSequence, baseline.StatusSequence);
    }

    private static bool HasContinuousHidSamples(HidStatus baseline, IReadOnlyList<TimedHidStatus> samples,
        long baselineQpc100ns, long endQpc100ns, long maximumInterval100ns = 5_000_000)
    {
        if (baselineQpc100ns < 0 || endQpc100ns < baselineQpc100ns) return false;
        var previousQpc = baselineQpc100ns;
        var previousSequence = baseline.StatusSequence;
        foreach (var sample in samples)
        {
            if (sample.Qpc100ns < previousQpc || sample.Qpc100ns - previousQpc > maximumInterval100ns ||
                !SequenceAdvanced(sample.Status.StatusSequence, previousSequence))
                return false;
            previousQpc = sample.Qpc100ns;
            previousSequence = sample.Status.StatusSequence;
        }
        return endQpc100ns - previousQpc <= maximumInterval100ns;
    }

    private static ushort NextSequence(ushort current)
    {
        var next = unchecked((ushort)(current + 1));
        return next == 0 ? (ushort)1 : next;
    }

    private static bool CommandStateMatches(HidStatus status, byte command, byte value) => command switch
    {
        1 => status.Mode == value,
        2 => status.Route == value,
        3 => status.GainLevel == value,
        4 => status.Muted == value,
        5 => true, // reset is acknowledged by sequence; counters can already advance after reset.
        _ => false,
    };

    private static HidStatus ReadHidStatus(HidStream stream, TimeSpan timeout)
    {
        var priorTimeout = stream.ReadTimeout;
        stream.ReadTimeout = Math.Max(1, checked((int)Math.Ceiling(timeout.TotalMilliseconds)));
        try
        {
            return ParseHidStatusReport(stream.Read());
        }
        finally { stream.ReadTimeout = priorTimeout; }
    }

    private static async Task PollDeviceStatus(HidStream stream, HidStatus baseline, List<TimedHidStatus> samples,
        object gate, CancellationToken cancellationToken, Action<string> reportError)
    {
        var lastSequence = baseline.StatusSequence;
        while (!cancellationToken.IsCancellationRequested)
        {
            try
            {
                var status = ReadHidStatus(stream, TimeSpan.FromMilliseconds(250));
                if (!SequenceAdvanced(status.StatusSequence, lastSequence)) continue;
                lastSequence = status.StatusSequence;
                lock (gate) samples.Add(new TimedHidStatus(QpcNow100ns(), status));
            }
            catch (TimeoutException)
            {
                // A late/missing report is reflected by sample spacing and final freshness checks.
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ObjectDisposedException)
            {
                if (!cancellationToken.IsCancellationRequested) reportError(ex.GetType().Name);
                return;
            }
            await Task.Yield();
        }
    }

    private static (long Gaps, long Overlaps) MeasureCaptureDevicePositionContinuity(
        IReadOnlyList<CaptureBlock> blocks)
    {
        long gaps = 0;
        long overlaps = 0;
        CaptureBlock? previousDataBlock = null;
        foreach (var block in blocks)
        {
            // WASAPI/NAudio may deliver an empty callback with a zero device position.
            // It has no sample interval and must not replace the preceding audio block.
            if (block.Frames <= 0) continue;
            if (previousDataBlock is { } previous)
            {
                var delta = block.DevicePosition - (previous.DevicePosition + previous.Frames);
                if (delta > 0) gaps += delta;
                else if (delta < 0) overlaps -= delta;
            }
            previousDataBlock = block;
        }
        return (gaps, overlaps);
    }

    private static GeneratedNoiseIntegrityResult CompareDeterministicGeneratedNoise(byte[] capturePcm,
        int maximumLeadingFrames)
    {
        var captureFrames = capturePcm.Length / BlockAlign;
        const int probeFrames = 256;
        if (capturePcm.Length % BlockAlign != 0 || captureFrames < probeFrames)
            return new GeneratedNoiseIntegrityResult("INSUFFICIENT_CAPTURE", -1, 0, 0, 0, 0, 0, null);

        var lastSearchOffset = Math.Min(Math.Max(0, maximumLeadingFrames), captureFrames - probeFrames);
        var capturedFrameOffset = -1;
        for (var offset = 0; offset <= lastSearchOffset; offset++)
        {
            uint leftState = 0x1ACEB00C;
            uint rightState = 0x91E10DA5;
            var matches = true;
            for (var frame = 0; frame < probeFrames; frame++)
            {
                var left = NextGeneratedSample(ref leftState);
                var right = NextGeneratedSample(ref rightState);
                var byteOffset = (offset + frame) * BlockAlign;
                if (BinaryPrimitives.ReadInt16LittleEndian(capturePcm.AsSpan(byteOffset, sizeof(short))) != left ||
                    BinaryPrimitives.ReadInt16LittleEndian(capturePcm.AsSpan(byteOffset + sizeof(short), sizeof(short))) != right)
                {
                    matches = false;
                    break;
                }
            }
            if (!matches) continue;
            capturedFrameOffset = offset;
            break;
        }

        if (capturedFrameOffset < 0)
            return new GeneratedNoiseIntegrityResult("UNMATCHED", -1, 0, 0, 0, 0, 0, null);

        uint expectedLeftState = 0x1ACEB00C;
        uint expectedRightState = 0x91E10DA5;
        long exactSamples = 0;
        long mismatchSamples = 0;
        long sumSquaredError = 0;
        var maxAbsError = 0;
        var comparedFrames = captureFrames - capturedFrameOffset;
        for (var frame = 0; frame < comparedFrames; frame++)
        {
            var expectedLeft = NextGeneratedSample(ref expectedLeftState);
            var expectedRight = NextGeneratedSample(ref expectedRightState);
            var byteOffset = (capturedFrameOffset + frame) * BlockAlign;
            var actualLeft = BinaryPrimitives.ReadInt16LittleEndian(capturePcm.AsSpan(byteOffset, sizeof(short)));
            var actualRight = BinaryPrimitives.ReadInt16LittleEndian(capturePcm.AsSpan(byteOffset + sizeof(short), sizeof(short)));
            Accumulate(expectedLeft, actualLeft, ref exactSamples, ref mismatchSamples, ref maxAbsError, ref sumSquaredError);
            Accumulate(expectedRight, actualRight, ref exactSamples, ref mismatchSamples, ref maxAbsError, ref sumSquaredError);
        }
        var comparedSamples = checked(comparedFrames * Channels);
        var rmsError = comparedSamples == 0 ? (double?)null : Math.Sqrt(sumSquaredError / (double)comparedSamples);
        return new GeneratedNoiseIntegrityResult("ALIGNED", capturedFrameOffset, comparedFrames,
            comparedSamples, exactSamples, mismatchSamples, maxAbsError, rmsError);
    }

    private static byte[] BuildDeterministicGeneratedNoise(int frames)
    {
        var pcm = new byte[checked(frames * BlockAlign)];
        uint leftState = 0x1ACEB00C;
        uint rightState = 0x91E10DA5;
        for (var frame = 0; frame < frames; frame++)
        {
            BinaryPrimitives.WriteInt16LittleEndian(pcm.AsSpan(frame * BlockAlign, sizeof(short)),
                NextGeneratedSample(ref leftState));
            BinaryPrimitives.WriteInt16LittleEndian(pcm.AsSpan(frame * BlockAlign + sizeof(short), sizeof(short)),
                NextGeneratedSample(ref rightState));
        }
        return pcm;
    }

    private static short NextGeneratedSample(ref uint state)
    {
        unchecked
        {
            state ^= state << 13;
            state ^= state >> 17;
            state ^= state << 5;
        }
        return (short)((short)(state >> 16) / 8);
    }

    private static void Accumulate(short expected, short actual, ref long exactSamples,
        ref long mismatchSamples, ref int maxAbsError, ref long sumSquaredError)
    {
        if (expected == actual) exactSamples++;
        else mismatchSamples++;
        var error = (int)actual - expected;
        var absoluteError = Math.Abs(error);
        if (absoluteError > maxAbsError) maxAbsError = absoluteError;
        sumSquaredError += (long)error * error;
    }

    private static StatusCounterTiming SplitStatusCounterDeltas(HidStatus baseline, TimedHidStatus[] samples,
        long baselineQpc100ns, long playbackStartQpc100ns, long playbackStopQpc100ns, double startupBoundarySeconds)
    {
        const long maximumStatusInterval100ns = 5_000_000; // 500 ms; device reports nominally every 100 ms.
        var prePlayback = CounterDeltas.Zero;
        var playbackStartBoundary = CounterDeltas.Zero;
        var startup = CounterDeltas.Zero;
        var startupBoundary = CounterDeltas.Zero;
        var steady = CounterDeltas.Zero;
        var playbackStopBoundary = CounterDeltas.Zero;
        var postPlayback = CounterDeltas.Zero;
        var issues = new List<string>();
        var previous = baseline;
        var previousQpc = baselineQpc100ns;
        var playbackStartBoundaryQpc = playbackStartQpc100ns;
        var startupBoundaryQpc = playbackStartQpc100ns + (long)Math.Round(startupBoundarySeconds * 10_000_000.0);
        foreach (var sample in samples)
        {
            var interval = sample.Qpc100ns - previousQpc;
            if (interval <= 0)
                issues.Add("HID status receive QPC values are not strictly increasing.");
            else if (interval > maximumStatusInterval100ns)
                issues.Add($"A HID status interval exceeded 500 ms ({interval / 10_000.0:F1} ms); cumulative counter attribution is incomplete.");
            var sequenceDelta = unchecked((ushort)(sample.Status.StatusSequence - previous.StatusSequence));
            if (sequenceDelta != 1)
                issues.Add($"HID status sequence advanced by {sequenceDelta} reports instead of one; one or more cumulative intervals are missing.");
            if (previousQpc < startupBoundaryQpc && sample.Qpc100ns >= playbackStopQpc100ns)
                issues.Add("One HID status interval spans both startup and playback-stop boundaries.");

            var delta = CounterDeltas.Between(previous, sample.Status);
            if (sample.Qpc100ns <= playbackStartQpc100ns)
                prePlayback += delta;
            else if (previousQpc < playbackStartBoundaryQpc)
                playbackStartBoundary += delta;
            else if (sample.Qpc100ns <= startupBoundaryQpc)
                startup += delta;
            else if (previousQpc < startupBoundaryQpc)
                startupBoundary += delta;
            else if (previousQpc < playbackStopQpc100ns && sample.Qpc100ns >= playbackStopQpc100ns)
                playbackStopBoundary += delta;
            else if (sample.Qpc100ns >= playbackStopQpc100ns)
                postPlayback += delta;
            else
                steady += delta;
            previous = sample.Status;
            previousQpc = sample.Qpc100ns;
        }

        var hasSteadyCoverage = samples.Any(sample => sample.Qpc100ns > startupBoundaryQpc &&
            sample.Qpc100ns < playbackStopQpc100ns);
        var hasPostPlaybackCoverage = samples.Any(sample => sample.Qpc100ns >= playbackStopQpc100ns);
        var timingAvailable = samples.Length >= 2 && hasSteadyCoverage && hasPostPlaybackCoverage && issues.Count == 0;
        return new StatusCounterTiming(
            timingAvailable ? "MEASURED_FROM_CUMULATIVE_HID_STATUS_INTERVALS" : "INCOMPLETE",
            samples.Length,
            startupBoundarySeconds,
            playbackStopQpc100ns,
            prePlayback,
            playbackStartBoundary,
            startup,
            startupBoundary,
            steady,
            playbackStopBoundary,
            postPlayback,
            issues.ToArray(),
            "Counter increments use HID status report host-receive QPC times. HID sequence continuity and maximum 500 ms spacing are required. Pre-playback samples, intervals crossing playback start, startup, intervals crossing the startup or playback-stop boundaries, steady state, and post-playback are kept in separate buckets. HID reports are periodic cumulative snapshots, not per-sample firmware timestamps.");
    }

    private static HidCallbackPerformance ParseHidPerformanceReport(byte[] report)
    {
        var start = report.Length == HidPerformancePayloadLength + 1 && report[0] == HidPerformanceReportId ? 1 : 0;
        if (report.Length - start != HidPerformancePayloadLength ||
            (start == 0 && report.Length == HidPerformancePayloadLength + 1))
            throw new IOException($"Invalid HID callback performance length or report ID: expected {HidPerformancePayloadLength} payload bytes, received {report.Length - start}.");

        var bytes = report.AsSpan(start);
        if (bytes[0] != 1)
            throw new IOException($"Unsupported HID callback performance version {bytes[0]}; expected version 1.");
        var coreAndFlags = bytes[1];
        var coreMask = (byte)(coreAndFlags & 0x03);
        var sampleFlags = (byte)(coreAndFlags & 0xF0);
        var cpuMhz = BinaryPrimitives.ReadUInt16LittleEndian(bytes[2..4]);
        var sampleRateHz = BinaryPrimitives.ReadUInt32LittleEndian(bytes[4..8]);
        var callbackCount = BinaryPrimitives.ReadUInt32LittleEndian(bytes[8..12]);
        var processedFrames = BinaryPrimitives.ReadUInt32LittleEndian(bytes[12..16]);
        var maxElapsedServiceCycles = BinaryPrimitives.ReadUInt32LittleEndian(bytes[16..20]);
        var deadlineMisses = BinaryPrimitives.ReadUInt32LittleEndian(bytes[20..24]);
        var maxUtilizationPermille = BinaryPrimitives.ReadUInt16LittleEndian(bytes[24..26]);
        var maxPreupdateObservationCycles = BinaryPrimitives.ReadUInt16LittleEndian(bytes[26..28]);
        var histogram = new uint[CallbackUtilizationBucketUpperBoundsPermille.Length];
        for (var i = 0; i < histogram.Length; i++)
            histogram[i] = BinaryPrimitives.ReadUInt32LittleEndian(bytes.Slice(28 + i * 4, 4));

        var histogramTotal = histogram.Aggregate(0UL, (total, value) => total + value);
        var cumulativeCountersSaturated = (sampleFlags & 0x10) != 0;
        var hasSaturatedCounter = callbackCount == uint.MaxValue || processedFrames == uint.MaxValue ||
            deadlineMisses == uint.MaxValue || histogram.Contains(uint.MaxValue);
        if ((coreAndFlags & ~0xF3) != 0 ||
            cpuMhz == 0 || sampleRateHz == 0 ||
            (callbackCount > 0 && coreMask == 0) ||
            deadlineMisses > callbackCount ||
            (cumulativeCountersSaturated && !hasSaturatedCounter) ||
            (!cumulativeCountersSaturated && histogramTotal > callbackCount) ||
            (callbackCount == 0 && (processedFrames != 0 || maxElapsedServiceCycles != 0 || deadlineMisses != 0 || histogramTotal != 0)))
            throw new IOException("HID callback performance report contains inconsistent counters or target metadata.");

        return new HidCallbackPerformance(coreMask, sampleFlags, cpuMhz, sampleRateHz, callbackCount,
            processedFrames, maxElapsedServiceCycles, deadlineMisses, maxUtilizationPermille,
            maxPreupdateObservationCycles, histogram);
    }

    private static int? GetCallbackUtilizationPercentileUpperBoundPermille(uint[] histogram, int percentile)
    {
        if (percentile is < 1 or > 100) throw new ArgumentOutOfRangeException(nameof(percentile));
        var total = histogram.Aggregate(0UL, (sum, count) => sum + count);
        if (total == 0) return null;
        var rank = (total * (uint)percentile + 99u) / 100u;
        ulong cumulative = 0;
        for (var i = 0; i < histogram.Length; i++)
        {
            cumulative += histogram[i];
            if (cumulative >= rank)
                return CallbackUtilizationBucketUpperBoundsPermille[i];
        }
        throw new IOException("HID callback performance histogram does not cover its own sample count.");
    }

    private static bool PerformanceReportsEqual(HidCallbackPerformance left, HidCallbackPerformance right) =>
        left.CoreMask == right.CoreMask && left.SampleFlags == right.SampleFlags &&
        left.CpuMhz == right.CpuMhz &&
        left.SampleRateHz == right.SampleRateHz && left.CallbackCount == right.CallbackCount &&
        left.ProcessedFrames == right.ProcessedFrames && left.MaxElapsedServiceCycles == right.MaxElapsedServiceCycles &&
        left.DeadlineMisses == right.DeadlineMisses &&
        left.MaxUtilizationPermille == right.MaxUtilizationPermille &&
        left.MaxPreupdateObservationCycles == right.MaxPreupdateObservationCycles &&
        left.UtilizationHistogram.AsSpan().SequenceEqual(right.UtilizationHistogram);

    private static HidCallbackInterarrivalReadResult ReadHidCallbackInterarrival(HidDevice device, HidStream stream)
    {
        int maximumFeatureReportLength;
        try { maximumFeatureReportLength = device.GetMaxFeatureReportLength(); }
        catch (Exception ex)
        {
            return new("UNAVAILABLE", "INCONCLUSIVE", null,
                $"Could not inspect HID Feature report capacity ({ex.GetType().Name}).");
        }

        if (maximumFeatureReportLength < HidCallbackInterarrivalReportLength)
            return new("UNSUPPORTED", "INCONCLUSIVE", null,
                $"The HID interface advertises a maximum Feature report length of {maximumFeatureReportLength} bytes; report 4 requires {HidCallbackInterarrivalReportLength} bytes including its report ID.");

        // HidSharp expects the Feature report ID in byte zero. Request exactly
        // report ID 4 plus its 60-byte payload.
        var report = new byte[HidCallbackInterarrivalReportLength];
        report[0] = HidCallbackInterarrivalReportId;
        try { stream.GetFeature(report); }
        catch (Exception ex)
        {
            return new("UNAVAILABLE", "INCONCLUSIVE", null,
                $"The optional report 4 Feature request was unavailable ({ex.GetType().Name}).");
        }

        try
        {
            var parsed = ParseHidCallbackInterarrivalReport(report);
            return new("SUPPORTED", parsed.State, parsed, null);
        }
        catch (IOException ex)
        {
            return new("PRESENT_BUT_INVALID", "INVALID", null, ex.Message);
        }
    }

    private static HidCallbackInterarrivalReport ParseHidCallbackInterarrivalReport(byte[] report)
    {
        int start;
        if (report.Length == HidCallbackInterarrivalReportLength)
        {
            if (report[0] != HidCallbackInterarrivalReportId)
                throw new IOException($"Invalid HID callback interarrival report ID {report[0]}; expected {HidCallbackInterarrivalReportId}.");
            start = 1;
        }
        else if (report.Length == HidCallbackInterarrivalPayloadLength)
        {
            start = 0;
        }
        else
        {
            throw new IOException($"Invalid HID callback interarrival report length {report.Length}; expected {HidCallbackInterarrivalPayloadLength} payload bytes or {HidCallbackInterarrivalReportLength} bytes including report ID.");
        }

        var bytes = report.AsSpan(start, HidCallbackInterarrivalPayloadLength);
        var version = bytes[0];
        if (version is not HidCallbackInterarrivalPreviousVersion and not HidCallbackInterarrivalVersion)
            throw new IOException($"Unsupported HID callback interarrival protocol version {version}; expected {HidCallbackInterarrivalPreviousVersion} or {HidCallbackInterarrivalVersion}.");

        var flags = bytes[1];
        var allowedFlags = version == HidCallbackInterarrivalPreviousVersion
            ? HidCallbackInterarrivalVersion1AllowedFlags : HidCallbackInterarrivalAllowedFlags;
        if ((flags & ~allowedFlags) != 0)
            throw new IOException($"HID callback interarrival report contains reserved flag bits 0x{flags & ~allowedFlags:X2}.");

        var cpuMHz = BinaryPrimitives.ReadUInt16LittleEndian(bytes[2..4]);
        var sampleRateHz = BinaryPrimitives.ReadUInt32LittleEndian(bytes[4..8]);
        var nominalIntervalCycles = BinaryPrimitives.ReadUInt32LittleEndian(bytes[8..12]);
        var validIntervalCount = BinaryPrimitives.ReadUInt32LittleEndian(bytes[12..16]);
        var minimumInterarrivalCycles = BinaryPrimitives.ReadUInt32LittleEndian(bytes[16..20]);
        var maximumInterarrivalCycles = BinaryPrimitives.ReadUInt32LittleEndian(bytes[20..24]);
        var maximumAbsoluteDeviationCycles = BinaryPrimitives.ReadUInt32LittleEndian(bytes[24..28]);
        var histogram = new uint[8];
        for (var index = 0; index < histogram.Length; index++)
            histogram[index] = BinaryPrimitives.ReadUInt32LittleEndian(bytes.Slice(28 + index * 4, 4));

        if (cpuMHz is 0 or > 1_000)
            throw new IOException($"HID callback interarrival CPU clock metadata is invalid: {cpuMHz} MHz.");
        if (sampleRateHz != HidCallbackInterarrivalSampleRateHz)
            throw new IOException($"HID callback interarrival sample rate {sampleRateHz} Hz does not match the TRN-01 evaluator rate {HidCallbackInterarrivalSampleRateHz} Hz.");
        var expectedNominalIntervalCycles = (uint)cpuMHz * 1_000u;
        if (nominalIntervalCycles != expectedNominalIntervalCycles)
            throw new IOException($"HID callback interarrival nominal interval {nominalIntervalCycles} cycles does not match the 1 ms interval at {cpuMHz} MHz ({expectedNominalIntervalCycles} cycles).");

        var coreMask = (byte)(flags & 0x03);
        var saturated = (flags & HidCallbackInterarrivalSaturatedFlag) != 0;
        var ambiguousFlag = (flags & HidCallbackInterarrivalAmbiguousFlag) != 0;
        if (ambiguousFlag && coreMask == 0)
            throw new IOException("HID callback interarrival ambiguity flag has no observed-core flag.");
        // Version 1 counted a zero modulo delta. Retain compatibility while recognizing
        // that sample as a possible full CCOUNT wrap instead of rejecting it as malformed.
        var legacyZeroDelta = version == HidCallbackInterarrivalPreviousVersion &&
            validIntervalCount > 0 && minimumInterarrivalCycles == 0;
        var saturatedValuePresent = validIntervalCount == uint.MaxValue || histogram.Any(value => value == uint.MaxValue);
        if (saturated != saturatedValuePresent)
            throw new IOException("HID callback interarrival saturation flag does not match the saturated interval-count or histogram counters.");

        var histogramTotal = histogram.Aggregate(0UL, (sum, count) => sum + count);
        if (validIntervalCount == 0)
        {
            if (histogramTotal != 0 || minimumInterarrivalCycles != 0 || maximumInterarrivalCycles != 0 ||
                maximumAbsoluteDeviationCycles != 0)
                throw new IOException("HID callback interarrival report has extrema or histogram samples but a zero valid interval count.");
        }
        else
        {
            if (coreMask == 0)
                throw new IOException("HID callback interarrival report has valid intervals but no observed-core flag.");
            if ((minimumInterarrivalCycles == 0 && !legacyZeroDelta) ||
                maximumInterarrivalCycles < minimumInterarrivalCycles)
                throw new IOException("HID callback interarrival minimum and maximum interval metadata are inconsistent.");
            if (histogramTotal == 0)
                throw new IOException("HID callback interarrival report has valid intervals but an empty histogram.");
            if (!saturated && histogramTotal != validIntervalCount)
                throw new IOException($"HID callback interarrival histogram total {histogramTotal} does not equal valid interval count {validIntervalCount}.");

            var expectedMaximumDeviation = Math.Max(
                Math.Abs((long)minimumInterarrivalCycles - nominalIntervalCycles),
                Math.Abs((long)maximumInterarrivalCycles - nominalIntervalCycles));
            if ((!saturated && maximumAbsoluteDeviationCycles != expectedMaximumDeviation) ||
                (saturated && maximumAbsoluteDeviationCycles < expectedMaximumDeviation))
                throw new IOException("HID callback interarrival maximum absolute deviation is inconsistent with the reported extrema and nominal interval.");

            if (!saturated)
            {
                var minimumBucket = CallbackInterarrivalBucketIndex(minimumInterarrivalCycles, nominalIntervalCycles);
                var maximumBucket = CallbackInterarrivalBucketIndex(maximumInterarrivalCycles, nominalIntervalCycles);
                if (histogram[minimumBucket] == 0 || histogram[maximumBucket] == 0)
                    throw new IOException("HID callback interarrival histogram does not contain the reported minimum or maximum interval bucket.");
            }
        }

        return new HidCallbackInterarrivalReport(version, flags, legacyZeroDelta, cpuMHz, sampleRateHz, nominalIntervalCycles,
            validIntervalCount, minimumInterarrivalCycles, maximumInterarrivalCycles,
            maximumAbsoluteDeviationCycles, histogram);
    }

    private static int CallbackInterarrivalBucketIndex(uint intervalCycles, uint nominalIntervalCycles)
    {
        for (var index = 0; index < CallbackInterarrivalBucketUpperBoundsPermille.Length; index++)
        {
            if ((ulong)intervalCycles * 1_000 <=
                (ulong)nominalIntervalCycles * CallbackInterarrivalBucketUpperBoundsPermille[index])
                return index;
        }
        return CallbackInterarrivalBucketUpperBoundsPermille.Length;
    }

    private static bool CallbackInterarrivalReportsEqual(HidCallbackInterarrivalReport left,
        HidCallbackInterarrivalReport right) =>
        left.Version == right.Version && left.Flags == right.Flags && left.LegacyZeroDelta == right.LegacyZeroDelta &&
        left.CpuMHz == right.CpuMHz && left.SampleRateHz == right.SampleRateHz &&
        left.NominalIntervalCycles == right.NominalIntervalCycles && left.ValidIntervalCount == right.ValidIntervalCount &&
        left.MinimumInterarrivalCycles == right.MinimumInterarrivalCycles &&
        left.MaximumInterarrivalCycles == right.MaximumInterarrivalCycles &&
        left.MaximumAbsoluteDeviationCycles == right.MaximumAbsoluteDeviationCycles &&
        left.Histogram.AsSpan().SequenceEqual(right.Histogram);

    private static string EvaluateCallbackInterarrivalTelemetryOutcome(
        HidCallbackInterarrivalReadResult start, HidCallbackInterarrivalReadResult end)
    {
        if (start.Availability == "PRESENT_BUT_INVALID" || end.Availability == "PRESENT_BUT_INVALID")
            return "FAIL";
        if (start.Availability != "SUPPORTED" || end.Availability != "SUPPORTED" ||
            start.Report is null || end.Report is null)
            return "NOT-RUN";
        if (start.Report.Saturated || start.Report.CrossCoreObserved || start.Report.Ambiguous)
            return "INCONCLUSIVE";
        return EvaluateCallbackInterarrivalSnapshotOutcome(end);
    }

    private static string EvaluateCallbackInterarrivalSnapshotOutcome(HidCallbackInterarrivalReadResult snapshot)
    {
        if (snapshot.Availability == "PRESENT_BUT_INVALID") return "FAIL";
        if (snapshot.Availability != "SUPPORTED" || snapshot.Report is null) return "NOT-RUN";
        return snapshot.Report.State == "MEASURED" ? "PASS" : "INCONCLUSIVE";
    }

    private static HidCallbackBoundaryReadResult ReadHidCallbackBoundary(HidDevice device, HidStream stream)
    {
        int maximumFeatureReportLength;
        try { maximumFeatureReportLength = device.GetMaxFeatureReportLength(); }
        catch (Exception ex)
        {
            return new("UNAVAILABLE", "INCONCLUSIVE", null,
                $"Could not inspect HID Feature report capacity ({ex.GetType().Name}).");
        }
        if (maximumFeatureReportLength < HidCallbackBoundaryReportLength)
            return new("UNSUPPORTED", "INCONCLUSIVE", null,
                $"The HID interface advertises a maximum Feature report length of {maximumFeatureReportLength} bytes; report 5 requires {HidCallbackBoundaryReportLength} bytes including its report ID.");

        var report = new byte[HidCallbackBoundaryReportLength];
        report[0] = HidCallbackBoundaryReportId;
        try { stream.GetFeature(report); }
        catch (Exception ex)
        {
            return new("UNAVAILABLE", "INCONCLUSIVE", null,
                $"The optional report 5 Feature request was unavailable ({ex.GetType().Name}).");
        }
        // Some HID stacks return a zero-filled buffer for an unadvertised report ID.
        if (IsUnadvertisedCallbackBoundaryResponse(report))
            return new("UNSUPPORTED", "INCONCLUSIVE", null,
                "Report 5 is not exposed by this firmware or returned no payload.");
        try
        {
            var parsed = ParseHidCallbackBoundaryReport(report);
            return new("SUPPORTED", parsed.State, parsed, null);
        }
        catch (IOException ex)
        {
            return new("PRESENT_BUT_INVALID", "FAIL", null, ex.Message);
        }
    }

    private static bool IsUnadvertisedCallbackBoundaryResponse(ReadOnlySpan<byte> report) =>
        report.Length == HidCallbackBoundaryReportLength &&
        (report.IndexOfAnyExcept((byte)0) < 0 ||
         (report[0] == HidCallbackBoundaryReportId && report[1..].IndexOfAnyExcept((byte)0) < 0));

    private static HidCallbackBoundaryReport ParseHidCallbackBoundaryReport(byte[] report)
    {
        int start;
        if (report.Length == HidCallbackBoundaryReportLength)
        {
            if (report[0] != HidCallbackBoundaryReportId)
                throw new IOException($"Invalid HID callback-boundary report ID {report[0]}; expected {HidCallbackBoundaryReportId}.");
            start = 1;
        }
        else if (report.Length == HidCallbackBoundaryPayloadLength)
        {
            start = 0;
        }
        else
        {
            throw new IOException($"Invalid HID callback-boundary report length {report.Length}; expected {HidCallbackBoundaryPayloadLength} payload bytes or {HidCallbackBoundaryReportLength} bytes including report ID.");
        }

        var bytes = report.AsSpan(start, HidCallbackBoundaryPayloadLength);
        var version = bytes[0];
        if (version != HidCallbackBoundaryVersion)
            throw new IOException($"Unsupported HID callback-boundary protocol version {version}; expected {HidCallbackBoundaryVersion}.");
        var flags = bytes[1];
        if ((flags & ~HidCallbackBoundaryAllowedFlags) != 0)
            throw new IOException($"HID callback-boundary report contains reserved flag bits 0x{flags & ~HidCallbackBoundaryAllowedFlags:X2}.");

        var cpuMHz = BinaryPrimitives.ReadUInt16LittleEndian(bytes[2..4]);
        var sampleRateHz = BinaryPrimitives.ReadUInt32LittleEndian(bytes[4..8]);
        var nominalIntervalCycles = BinaryPrimitives.ReadUInt32LittleEndian(bytes[8..12]);
        var validSampleCount = BinaryPrimitives.ReadUInt32LittleEndian(bytes[12..16]);
        var errorReturnCount = BinaryPrimitives.ReadUInt32LittleEndian(bytes[16..20]);
        var minimumElapsedCycles = BinaryPrimitives.ReadUInt32LittleEndian(bytes[20..24]);
        var maximumElapsedCycles = BinaryPrimitives.ReadUInt32LittleEndian(bytes[24..28]);
        var histogram = new uint[8];
        for (var index = 0; index < histogram.Length; index++)
            histogram[index] = BinaryPrimitives.ReadUInt32LittleEndian(bytes.Slice(28 + index * 4, 4));

        if (cpuMHz is 0 or > 1_000)
            throw new IOException($"HID callback-boundary CPU clock metadata is invalid: {cpuMHz} MHz.");
        if (sampleRateHz != HidCallbackBoundarySampleRateHz)
            throw new IOException($"HID callback-boundary sample rate {sampleRateHz} Hz does not match the TRN-01 evaluator rate {HidCallbackBoundarySampleRateHz} Hz.");
        var expectedNominalIntervalCycles = (uint)cpuMHz * 1_000u;
        if (nominalIntervalCycles != expectedNominalIntervalCycles)
            throw new IOException($"HID callback-boundary nominal interval {nominalIntervalCycles} cycles does not match the 1 ms interval at {cpuMHz} MHz ({expectedNominalIntervalCycles} cycles).");

        var coreMask = (byte)(flags & 0x03);
        var saturated = (flags & HidCallbackBoundarySaturatedFlag) != 0;
        var ambiguous = (flags & HidCallbackBoundaryAmbiguousFlag) != 0;
        var crossCore = (flags & HidCallbackBoundaryCrossCoreFlag) != 0;
        if (ambiguous && coreMask == 0)
            throw new IOException("HID callback-boundary ambiguity flag has no observed-core flag.");
        var saturatedValuePresent = validSampleCount == uint.MaxValue || errorReturnCount == uint.MaxValue ||
            histogram.Any(value => value == uint.MaxValue);
        if (saturated != saturatedValuePresent)
            throw new IOException("HID callback-boundary saturation flag does not match a saturated count or histogram field.");

        var histogramTotal = histogram.Aggregate(0UL, (sum, count) => sum + count);
        if (validSampleCount == 0)
        {
            if (errorReturnCount != 0 || histogramTotal != 0 || minimumElapsedCycles != 0 || maximumElapsedCycles != 0)
                throw new IOException("HID callback-boundary report has counts or extrema but zero valid samples.");
        }
        else
        {
            if (coreMask == 0)
                throw new IOException("HID callback-boundary report has valid samples but no observed-core flag.");
            if (minimumElapsedCycles == 0 || maximumElapsedCycles < minimumElapsedCycles)
                throw new IOException("HID callback-boundary minimum and maximum elapsed cycles are inconsistent.");
            if (errorReturnCount > validSampleCount)
                throw new IOException("HID callback-boundary error-return count exceeds the valid sample count.");
            if (histogramTotal == 0 || (!saturated && histogramTotal != validSampleCount))
                throw new IOException("HID callback-boundary histogram total does not match the valid sample count.");
            if (!saturated)
            {
                var minimumBucket = CallbackBoundaryBucketIndex(minimumElapsedCycles, nominalIntervalCycles);
                var maximumBucket = CallbackBoundaryBucketIndex(maximumElapsedCycles, nominalIntervalCycles);
                if (histogram[minimumBucket] == 0 || histogram[maximumBucket] == 0)
                    throw new IOException("HID callback-boundary histogram does not contain the reported minimum or maximum elapsed-time bucket.");
            }
        }

        return new HidCallbackBoundaryReport(version, flags, cpuMHz, sampleRateHz,
            nominalIntervalCycles, validSampleCount, errorReturnCount,
            minimumElapsedCycles, maximumElapsedCycles, histogram);
    }

    private static int CallbackBoundaryBucketIndex(uint elapsedCycles, uint nominalIntervalCycles)
    {
        for (var index = 0; index < CallbackBoundaryBucketUpperBoundsPermille.Length; index++)
        {
            if ((ulong)elapsedCycles * 1_000 <=
                (ulong)nominalIntervalCycles * CallbackBoundaryBucketUpperBoundsPermille[index])
                return index;
        }
        return CallbackBoundaryBucketUpperBoundsPermille.Length;
    }

    private static bool CallbackBoundaryReportsEqual(HidCallbackBoundaryReport left,
        HidCallbackBoundaryReport right) =>
        left.Version == right.Version && left.Flags == right.Flags && left.CpuMHz == right.CpuMHz &&
        left.SampleRateHz == right.SampleRateHz && left.NominalIntervalCycles == right.NominalIntervalCycles &&
        left.ValidSampleCount == right.ValidSampleCount && left.ErrorReturnCount == right.ErrorReturnCount &&
        left.MinimumElapsedCycles == right.MinimumElapsedCycles &&
        left.MaximumElapsedCycles == right.MaximumElapsedCycles &&
        left.Histogram.AsSpan().SequenceEqual(right.Histogram);

    private static string EvaluateCallbackBoundarySnapshotOutcome(HidCallbackBoundaryReadResult snapshot)
    {
        if (snapshot.Availability == "PRESENT_BUT_INVALID") return "FAIL";
        if (snapshot.Availability != "SUPPORTED" || snapshot.Report is null) return "NOT-RUN";
        return snapshot.Report.State;
    }

    private static HidStatus ParseHidStatusReport(byte[] report)
    {
        var start = report.Length == HidStatusPayloadLength + 1 && report[0] == HidStatusReportId ? 1 : 0;
        if (report.Length - start != HidStatusPayloadLength)
            throw new IOException($"Invalid HID status length or report ID: expected {HidStatusPayloadLength} payload bytes, received {report.Length - start}.");
        var bytes = report.AsSpan(start);
        if (bytes[37] != 2)
            throw new IOException($"Unsupported HID status protocol version {bytes[37]}; expected version 2.");
        var status = new HidStatus(
            BinaryPrimitives.ReadUInt32LittleEndian(bytes[0..4]),
            BinaryPrimitives.ReadUInt32LittleEndian(bytes[4..8]),
            BinaryPrimitives.ReadUInt32LittleEndian(bytes[8..12]),
            BinaryPrimitives.ReadUInt32LittleEndian(bytes[12..16]),
            BinaryPrimitives.ReadUInt32LittleEndian(bytes[16..20]),
            BinaryPrimitives.ReadUInt32LittleEndian(bytes[20..24]),
            BinaryPrimitives.ReadUInt32LittleEndian(bytes[24..28]),
            BinaryPrimitives.ReadUInt16LittleEndian(bytes[28..30]),
            BinaryPrimitives.ReadUInt16LittleEndian(bytes[30..32]),
            bytes[32], bytes[33], bytes[34], bytes[35], bytes[36], bytes[37],
            BinaryPrimitives.ReadUInt16LittleEndian(bytes[38..40]),
            BinaryPrimitives.ReadUInt16LittleEndian(bytes[40..42]),
            BinaryPrimitives.ReadUInt16LittleEndian(bytes[42..44]),
            BinaryPrimitives.ReadUInt16LittleEndian(bytes[44..46]),
            BinaryPrimitives.ReadUInt16LittleEndian(bytes[46..48]));
        if (status.Mode > 4 || status.Route > 4 || status.GainLevel > 100 || status.Muted > 1)
            throw new IOException("HID status contains an out-of-range control state.");
        return status;
    }

    private static Guid? GetAudioContainerId(MMDevice device)
    {
        try
        {
            // MMDevice.Properties returns its cached PropertyStore, which is owned and
            // disposed by MMDevice. Disposing it here also breaks later WASAPI setup
            // that reads the endpoint's FriendlyName from the same property store.
            var properties = device.Properties;
            return properties.TryGetValue<Guid>(DeviceContainerIdKey, out var containerId) ? containerId : null;
        }
        catch { return null; }
    }

    private static object EndpointVolumeSnapshot(MMDevice device)
    {
        try
        {
            var volume = device.AudioEndpointVolume;
            return new
            {
                state = "AVAILABLE",
                masterVolumeScalar = (double)volume.MasterVolumeLevelScalar,
                muted = volume.Mute,
            };
        }
        catch (Exception ex)
        {
            return new { state = "UNAVAILABLE", errorType = ex.GetType().Name };
        }
    }

    private static object PlayerSessionVolumeSnapshot(WasapiPlayer player)
    {
        try
        {
            return new
            {
                state = "AVAILABLE",
                volume = (double)player.Volume,
                muted = player.IsMuted,
            };
        }
        catch (Exception ex)
        {
            return new { state = "UNAVAILABLE", errorType = ex.GetType().Name };
        }
    }

    private static Guid? GetHidContainerId(string devicePath)
    {
        var interfaceGuid = HidInterfaceGuid;
        var set = SetupDiGetClassDevsW(ref interfaceGuid, null, IntPtr.Zero, DigcfPresent | DigcfDeviceInterface);
        if (set == new IntPtr(-1)) return null;
        try
        {
            for (uint index = 0; ; index++)
            {
                var interfaceData = new SpDeviceInterfaceData { Size = (uint)Marshal.SizeOf<SpDeviceInterfaceData>() };
                if (!SetupDiEnumDeviceInterfaces(set, IntPtr.Zero, ref interfaceGuid, index, ref interfaceData))
                {
                    if (Marshal.GetLastWin32Error() == ErrorNoMoreItems) break;
                    return null;
                }

                var devInfo = new SpDevInfoData { Size = (uint)Marshal.SizeOf<SpDevInfoData>() };
                _ = SetupDiGetDeviceInterfaceDetailW(set, ref interfaceData, IntPtr.Zero, 0, out var required, ref devInfo);
                if (required == 0) continue;
                var detail = Marshal.AllocHGlobal(checked((int)required));
                try
                {
                    Marshal.WriteInt32(detail, IntPtr.Size == 8 ? 8 : 6);
                    devInfo = new SpDevInfoData { Size = (uint)Marshal.SizeOf<SpDevInfoData>() };
                    if (!SetupDiGetDeviceInterfaceDetailW(set, ref interfaceData, detail, required, out _, ref devInfo)) continue;
                    var path = Marshal.PtrToStringUni(IntPtr.Add(detail, 4));
                    if (!string.Equals(path, devicePath, StringComparison.OrdinalIgnoreCase)) continue;

                    var instanceId = new StringBuilder(512);
                    if (!SetupDiGetDeviceInstanceIdW(set, ref devInfo, instanceId, instanceId.Capacity, out _)) return null;
                    if (CM_Locate_DevNodeW(out var devNode, instanceId.ToString(), CmLocateDevNodeNormal) != CrSuccess) return null;

                    uint propertyType;
                    uint size = 0;
                    var propertyKey = DevNodeContainerIdKey;
                    var firstResult = CM_Get_DevNode_PropertyW(devNode, ref propertyKey, out propertyType, IntPtr.Zero, ref size, 0);
                    if (firstResult != CrBufferSmall || size != 16) return null;
                    var value = Marshal.AllocHGlobal(16);
                    try
                    {
                        if (CM_Get_DevNode_PropertyW(devNode, ref propertyKey, out propertyType, value, ref size, 0) != CrSuccess ||
                            propertyType != DevPropTypeGuid || size != 16) return null;
                        var bytes = new byte[16];
                        Marshal.Copy(value, bytes, 0, bytes.Length);
                        return new Guid(bytes);
                    }
                    finally { Marshal.FreeHGlobal(value); }
                }
                finally { Marshal.FreeHGlobal(detail); }
            }
        }
        finally { SetupDiDestroyDeviceInfoList(set); }
        return null;
    }

    private static bool? SameContainer(Guid? left, Guid? right) => left.HasValue && right.HasValue ? left.Value == right.Value : null;

    private static int WriteNotRun(string outputDirectory, bool stress, string reason, string outcome, int exitCode, DeviceAssociation? association = null)
    {
        var result = new
        {
            schema = "trn01-qualification-v2",
            outcome,
            exitCode,
            operation = stress ? "sustained" : "roundtrip",
            startedUtc = DateTimeOffset.UtcNow,
            reasons = new[] { reason },
            deviceAssociation = association?.ToObject(),
            audioStreaming = "NOT-RUN",
            artifacts = new { playbackSource = (string?)null, recordingCapture = (string?)null, captureBlockMetadata = (string?)null },
        };
        var json = JsonSerializer.Serialize(result, JsonOptions);
        File.WriteAllText(Path.Combine(outputDirectory, "result.json"), json);
        Console.WriteLine(json);
        return exitCode;
    }

    private static int CountFlaggedCaptureBlocksInActiveSource(CaptureBlock[] blocks, ClockDriftPoint[] anchors,
        long activeSourceFrames, int flagMask)
    {
        if (blocks.Length == 0 || anchors.Length == 0 || activeSourceFrames <= WarmupFrames) return 0;
        var firstAnchor = anchors[0];
        var flaggedBlocks = 0;
        foreach (var block in blocks)
        {
            if ((block.FlagsNumeric & flagMask) == 0 || block.Frames <= 0 ||
                block.DevicePosition + block.Frames <= firstAnchor.CapturedDevicePosition)
                continue;
            var startOffset = (int)Math.Max(0, firstAnchor.CapturedDevicePosition - block.DevicePosition);
            var expectedSourceStart = firstAnchor.SourceFrame +
                (block.DevicePosition + startOffset - firstAnchor.CapturedDevicePosition);
            var expectedSourceEnd = expectedSourceStart + block.Frames - startOffset;
            if (expectedSourceStart < activeSourceFrames && expectedSourceEnd > WarmupFrames)
                flaggedBlocks++;
        }
        return flaggedBlocks;
    }

    private static int CriticalEventWindowSlot(long waitIndex)
    {
        var slot = waitIndex - CriticalEventWindowFirstWaitIndex;
        return slot >= 0 && slot < CriticalEventWindowSampleCount ? (int)slot : -1;
    }

    private static string EvaluateCaptureOutcome(bool exactFormat, bool aligned, long comparedFrames, long minimumComparedFrames,
        double correlation, SampleIntegrityResult integrity, bool recordingError, bool discontinuity,
        long hostServiceDeadlineMisses = 0, long getBufferErrors = 0, int activeSilentFlagBlocks = 0)
    {
        if (recordingError || discontinuity || hostServiceDeadlineMisses != 0 || getBufferErrors != 0 || activeSilentFlagBlocks != 0)
            return "FAIL";
        if (!exactFormat) return "INCONCLUSIVE";
        if (!aligned || Math.Abs(correlation) < MinimumAlignmentCorrelation ||
            comparedFrames < minimumComparedFrames || integrity.MismatchSamples != 0)
            return "FAIL";
        return "PASS";
    }

    private static string EvaluateGeneratedCaptureOutcome(GeneratedCaptureVerdictInput input)
    {
        if (!input.ExactFormat || input.Association is null || input.RecordingError || !input.FinalStatusFresh)
            return "INCONCLUSIVE";
        if (input.Association == false || input.CapturedFrames < input.MinimumRequiredFrames || input.PacketFault ||
            !input.SignalPresent || !input.FirmwareCountersClean || !input.FirmwareFrameCountMatches ||
            !input.DeterministicReferencePass || input.HostServiceDeadlineMisses != 0 || input.GetBufferErrors != 0)
            return "FAIL";
        return input.EventWaitTimedOut || !input.FirmwareCounterTimingAvailable ? "INCONCLUSIVE" : "PASS";
    }

    private static bool HasSteadyStateUsbFault(StatusCounterTiming timing) =>
        timing.State == "MEASURED_FROM_CUMULATIVE_HID_STATUS_INTERVALS" &&
        (timing.SteadyState.UnderflowFrames > 0 ||
         timing.SteadyState.DroppedFrames > 0 ||
         timing.SteadyState.InvalidBytes > 0 ||
         timing.SteadyState.StaleFrames > 0);

    private static string ApplyEventWaitObservation(string outcome, long eventWaitTimeouts) =>
        outcome == "PASS" && eventWaitTimeouts > 0 ? "INCONCLUSIVE" : outcome;

    private static string CombineOutcomes(string captureOutcome, string associationOutcome, bool finalStatusFresh)
    {
        if (captureOutcome == "FAIL" || associationOutcome == "FAIL" || !finalStatusFresh) return "FAIL";
        if (captureOutcome != "PASS" || associationOutcome != "PASS") return "INCONCLUSIVE";
        return "PASS";
    }

    private static int OutcomeExitCode(string outcome) => outcome switch
    {
        "PASS" => 0,
        "FAIL" => 3,
        "INCONCLUSIVE" or "NOT-RUN" => 4,
        _ => 1,
    };

    private static bool IsExactPcm16Stereo48k(WaveFormat format) =>
        format.SampleRate == SampleRate && format.Channels == Channels && format.BitsPerSample == BitsPerSample &&
        format.BlockAlign == BlockAlign && format.Encoding == WaveFormatEncoding.Pcm;

    private static bool SelectionFlowMatches(DataFlow selectedEndpointFlow, DataFlow requiredFlow) => selectedEndpointFlow == requiredFlow;

    private static bool CanWriteWave(WaveFormat format) =>
        format.Channels > 0 && format.SampleRate > 0 && format.BlockAlign > 0 && format.BitsPerSample > 0 &&
        format.Encoding is WaveFormatEncoding.Pcm or WaveFormatEncoding.IeeeFloat;

    private static void WriteWave(string path, byte[] data, WaveFormat format)
    {
        if (data.Length % format.BlockAlign != 0) throw new InvalidDataException("WAV data is not aligned to the negotiated format's block size.");
        using var stream = File.Create(path);
        using var writer = new BinaryWriter(stream);
        var formatCode = format.Encoding == WaveFormatEncoding.IeeeFloat ? (short)3 : (short)1;
        writer.Write("RIFF"u8);
        writer.Write(checked(36 + data.Length));
        writer.Write("WAVE"u8);
        writer.Write("fmt "u8);
        writer.Write(16);
        writer.Write(formatCode);
        writer.Write((short)format.Channels);
        writer.Write(format.SampleRate);
        writer.Write(format.AverageBytesPerSecond);
        writer.Write((short)format.BlockAlign);
        writer.Write((short)format.BitsPerSample);
        writer.Write("data"u8);
        writer.Write(data.Length);
        writer.Write(data);
    }

    private const uint DigcfPresent = 0x00000002;
    private const uint DigcfDeviceInterface = 0x00000010;
    private const int ErrorNoMoreItems = 259;
    private const uint CmLocateDevNodeNormal = 0;
    private const int CrSuccess = 0;
    private const int CrBufferSmall = 0x1A;
    private const uint DevPropTypeGuid = 0x0000000D;

    [DllImport("avrt.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "AvSetMmThreadCharacteristicsW")]
    private static extern IntPtr AvSetMmThreadCharacteristicsW(string taskName, ref uint taskIndex);

    [DllImport("avrt.dll", SetLastError = true, EntryPoint = "AvSetMmThreadPriority")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool AvSetMmThreadPriority(IntPtr avrtHandle, int priority);

    [DllImport("avrt.dll", SetLastError = true, EntryPoint = "AvRevertMmThreadCharacteristics")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool AvRevertMmThreadCharacteristics(IntPtr avrtHandle);

    [StructLayout(LayoutKind.Sequential)]
    private struct SpDeviceInterfaceData
    {
        public uint Size;
        public Guid InterfaceClassGuid;
        public uint Flags;
        public UIntPtr Reserved;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct SpDevInfoData
    {
        public uint Size;
        public Guid ClassGuid;
        public uint DevInst;
        public UIntPtr Reserved;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct DevPropKey(Guid formatId, uint propertyId)
    {
        public Guid FormatId = formatId;
        public uint PropertyId = propertyId;
    }

    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "SetupDiGetClassDevsW")]
    private static extern IntPtr SetupDiGetClassDevsW(ref Guid classGuid, string? enumerator, IntPtr hwndParent, uint flags);

    [DllImport("setupapi.dll", SetLastError = true, EntryPoint = "SetupDiEnumDeviceInterfaces")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetupDiEnumDeviceInterfaces(IntPtr deviceInfoSet, IntPtr deviceInfoData, ref Guid interfaceClassGuid, uint memberIndex, ref SpDeviceInterfaceData deviceInterfaceData);

    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "SetupDiGetDeviceInterfaceDetailW")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetupDiGetDeviceInterfaceDetailW(IntPtr deviceInfoSet, ref SpDeviceInterfaceData deviceInterfaceData, IntPtr detailData, uint detailDataSize, out uint requiredSize, ref SpDevInfoData deviceInfoData);

    [DllImport("setupapi.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetupDiDestroyDeviceInfoList(IntPtr deviceInfoSet);

    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "SetupDiGetDeviceInstanceIdW")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetupDiGetDeviceInstanceIdW(IntPtr deviceInfoSet, ref SpDevInfoData deviceInfoData, StringBuilder deviceInstanceId, int deviceInstanceIdSize, out int requiredSize);

    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode, EntryPoint = "CM_Locate_DevNodeW")]
    private static extern int CM_Locate_DevNodeW(out uint devInst, string deviceId, uint flags);

    [DllImport("cfgmgr32.dll", EntryPoint = "CM_Get_DevNode_PropertyW")]
    private static extern int CM_Get_DevNode_PropertyW(uint devInst, ref DevPropKey propertyKey, out uint propertyType, IntPtr propertyBuffer, ref uint propertyBufferSize, uint flags);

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

    private static (string Name, int? Priority) ParseMmcssRelativePriority(string? value) => value?.ToLowerInvariant() switch
    {
        null or "default" => ("default", null),
        "normal" => ("normal", 0),
        "high" => ("high", 1),
        "critical" => ("critical", 2),
        _ => throw new ArgumentException("capture-mmcss-priority must be default, normal, high, or critical"),
    };

    private static string MmcssRelativePriorityName(int? value) => value switch
    {
        null => "default",
        0 => "normal",
        1 => "high",
        2 => "critical",
        _ => $"unknown ({value})",
    };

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
        Console.WriteLine("  trn01-uac perf [--hid-id <exact HID path>]  (requires the optional metrics firmware profile)");
        Console.WriteLine("  trn01-uac control --action mode|route|gain|mute|reset [--value generated|identity|waveshaper|delay|synth|...] [--hid-id <exact HID path>]");
        Console.WriteLine("  trn01-uac capture --capture-id <MMDevice ID> --hid-id <exact HID path> [--signal noise|synth] [--seconds 5 (max 1800)] [--buffer-ms 40] [--raw-capture true|false (noise defaults true)] [--outdir captures/generated]");
        Console.WriteLine("  trn01-uac run --render-id <MMDevice ID> --capture-id <MMDevice ID> [--mode shared|exclusive] [--device-mode identity|waveshaper|delay] [--route identity|swap|left-to-both|right-to-both|mono-sum] [--gain 0..100] [--mute on|off] [--buffer-ms 40] [--capture-mmcss-priority default|normal|high|critical] [--seconds 8 (max 1800)] [--render-tail-ms 100] [--raw-capture true|false] [--outdir captures/run]");
        Console.WriteLine("  trn01-uac stress --render-id <MMDevice ID> --capture-id <MMDevice ID> [--mode shared|exclusive] [--device-mode identity|waveshaper|delay] [--route identity|swap|left-to-both|right-to-both|mono-sum] [--gain 0..100] [--mute on|off] [--buffer-ms 40] [--seconds 120 (max 1800)] [--render-tail-ms 100]");
        Console.WriteLine("Run uses the selected device-to-host capture endpoint, not Windows system loopback capture.");
    }

    private sealed class BufferedPatternProvider(WaveFormat waveFormat, short[] samples) : IWaveProvider
    {
        private const int ReadGapCapacity = 128;
        private static readonly double[] IntervalBucketUpperBoundsMs = [1, 2, 5, 10, 20, 30, 40, 50, 75, 100, 150, 250];
        private readonly long[] _intervalHistogram = new long[IntervalBucketUpperBoundsMs.Length + 1];
        private readonly PlaybackReadGap[] _longReadGaps = new PlaybackReadGap[ReadGapCapacity];
        private int _samplePosition;
        private int _tracking;
        private int _requestedBufferMs;
        private long _playbackStartQpc100ns;
        private long _longGapThresholdTicks;
        private long _lastReadStartTicks;
        private long _readCalls;
        private long _framesRequested;
        private long _framesReturned;
        private long _shortReadCalls;
        private long _interarrivalSamples;
        private long _maxInterarrivalTicks;
        private long _maxInterarrivalEndQpc100ns;
        private long _maxServiceTicks;
        private long _longReadGapCount;
        private int _storedReadGapCount;
        private int _samplePositionAtTrackingStart;

        public WaveFormat WaveFormat { get; } = waveFormat;
        public long DiagnosticReadCalls => Interlocked.Read(ref _readCalls);
        public long DiagnosticFramesReturned => Interlocked.Read(ref _framesReturned);
        public long DiagnosticShortReadCalls => Interlocked.Read(ref _shortReadCalls);

        public void StartDiagnostics(long playbackStartQpc100ns, int requestedBufferMs)
        {
            _requestedBufferMs = requestedBufferMs;
            _playbackStartQpc100ns = playbackStartQpc100ns;
            _longGapThresholdTicks = (long)Math.Ceiling(Stopwatch.Frequency * requestedBufferMs * 1.5 / 1_000.0);
            _samplePositionAtTrackingStart = _samplePosition;
            _lastReadStartTicks = 0;
            _readCalls = 0;
            _framesRequested = 0;
            _framesReturned = 0;
            _shortReadCalls = 0;
            _interarrivalSamples = 0;
            _maxInterarrivalTicks = 0;
            _maxInterarrivalEndQpc100ns = 0;
            _maxServiceTicks = 0;
            _longReadGapCount = 0;
            _storedReadGapCount = 0;
            Array.Clear(_intervalHistogram);
            Volatile.Write(ref _tracking, 1);
        }

        public int Read(Span<byte> buffer)
        {
            var started = Stopwatch.GetTimestamp();
            var availableBytes = (samples.Length - _samplePosition) * sizeof(short);
            var bytesToCopy = Math.Min(buffer.Length, availableBytes);
            bytesToCopy -= bytesToCopy % BlockAlign;
            var sampleCount = bytesToCopy / sizeof(short);
            for (var i = 0; i < sampleCount; i++)
                BinaryPrimitives.WriteInt16LittleEndian(buffer.Slice(i * 2, 2), samples[_samplePosition + i]);
            _samplePosition += sampleCount;
            RecordRead(started, buffer.Length, bytesToCopy);
            return bytesToCopy;
        }

        public int Read(byte[] buffer, int offset, int count)
        {
            var started = Stopwatch.GetTimestamp();
            var availableBytes = (samples.Length - _samplePosition) * sizeof(short);
            var bytesToCopy = Math.Min(count, availableBytes);
            bytesToCopy -= bytesToCopy % BlockAlign;
            var sampleCount = bytesToCopy / sizeof(short);
            for (var i = 0; i < sampleCount; i++)
                BinaryPrimitives.WriteInt16LittleEndian(buffer.AsSpan(offset + i * 2, 2), samples[_samplePosition + i]);
            _samplePosition += sampleCount;
            RecordRead(started, count, bytesToCopy);
            return bytesToCopy;
        }

        public object DiagnosticsToObject(long playbackStartQpc100ns)
        {
            var histogram = _intervalHistogram.Select((count, index) => new
            {
                upperBoundMs = index < IntervalBucketUpperBoundsMs.Length ? IntervalBucketUpperBoundsMs[index] : (double?)null,
                count,
            }).ToArray();
            return new
            {
                enabled = Volatile.Read(ref _tracking) != 0,
                requestedBufferMs = _requestedBufferMs,
                longReadGapThresholdMs = _requestedBufferMs * 1.5,
                sourceFramePositionAtTrackingStart = _samplePositionAtTrackingStart / Channels,
                readCalls = DiagnosticReadCalls,
                framesRequested = Interlocked.Read(ref _framesRequested),
                framesReturned = DiagnosticFramesReturned,
                shortReadCalls = DiagnosticShortReadCalls,
                interarrival = new
                {
                    samples = Interlocked.Read(ref _interarrivalSamples),
                    maxObservedMs = TicksToMilliseconds(Interlocked.Read(ref _maxInterarrivalTicks)),
                    maxObservedEndElapsedAfterPlaybackStartMs = _maxInterarrivalEndQpc100ns == 0
                        ? (double?)null : (_maxInterarrivalEndQpc100ns - playbackStartQpc100ns) / 10_000.0,
                    p50UpperBoundMs = PercentileUpperBoundMs(0.50),
                    p95UpperBoundMs = PercentileUpperBoundMs(0.95),
                    p99UpperBoundMs = PercentileUpperBoundMs(0.99),
                    histogram,
                    intervalsAboveThreshold = Interlocked.Read(ref _longReadGapCount),
                    retainedIntervalLimit = ReadGapCapacity,
                    retainedIntervals = _longReadGaps.Take(Math.Min(_storedReadGapCount, ReadGapCapacity)).ToArray(),
                },
                serviceTime = new { maxObservedUs = TicksToMilliseconds(Interlocked.Read(ref _maxServiceTicks)) * 1_000.0 },
                semantics = "IWaveProvider.Read call timing measured on the WASAPI render provider thread. Long intervals indicate delayed requests to the host PCM source, not confirmed USB OUT endpoint scheduling or on-wire packet arrival.",
            };
        }

        private void RecordRead(long startedTicks, int requestedBytes, int returnedBytes)
        {
            if (Volatile.Read(ref _tracking) == 0) return;
            var endedTicks = Stopwatch.GetTimestamp();
            Interlocked.Increment(ref _readCalls);
            Interlocked.Add(ref _framesRequested, Math.Max(0, requestedBytes / BlockAlign));
            Interlocked.Add(ref _framesReturned, Math.Max(0, returnedBytes / BlockAlign));
            if (returnedBytes < requestedBytes) Interlocked.Increment(ref _shortReadCalls);
            UpdateMaximum(ref _maxServiceTicks, endedTicks - startedTicks);

            var previousTicks = Interlocked.Exchange(ref _lastReadStartTicks, startedTicks);
            if (previousTicks == 0) return;
            var intervalTicks = startedTicks - previousTicks;
            if (intervalTicks <= 0) return;
            Interlocked.Increment(ref _interarrivalSamples);
            var intervalMs = TicksToMilliseconds(intervalTicks);
            var bucket = Array.FindIndex(IntervalBucketUpperBoundsMs, upper => intervalMs <= upper);
            Interlocked.Increment(ref _intervalHistogram[bucket < 0 ? IntervalBucketUpperBoundsMs.Length : bucket]);
            if (intervalTicks > Interlocked.Read(ref _maxInterarrivalTicks))
            {
                Interlocked.Exchange(ref _maxInterarrivalTicks, intervalTicks);
                Interlocked.Exchange(ref _maxInterarrivalEndQpc100ns, StopwatchTicksTo100ns(startedTicks));
            }
            if (intervalTicks <= _longGapThresholdTicks) return;
            var gapNumber = Interlocked.Increment(ref _longReadGapCount) - 1;
            if (gapNumber < ReadGapCapacity)
            {
                _longReadGaps[gapNumber] = new PlaybackReadGap(
                    (StopwatchTicksTo100ns(startedTicks) - _playbackStartQpc100ns) / 10_000.0,
                    intervalMs,
                    requestedBytes / BlockAlign,
                    returnedBytes / BlockAlign);
                Interlocked.Exchange(ref _storedReadGapCount, (int)gapNumber + 1);
            }
        }

        private double? PercentileUpperBoundMs(double percentile)
        {
            var samples = Interlocked.Read(ref _interarrivalSamples);
            if (samples == 0) return null;
            var target = (long)Math.Ceiling(samples * percentile);
            long cumulative = 0;
            for (var i = 0; i < _intervalHistogram.Length; i++)
            {
                cumulative += Interlocked.Read(ref _intervalHistogram[i]);
                if (cumulative >= target)
                    return i < IntervalBucketUpperBoundsMs.Length ? IntervalBucketUpperBoundsMs[i] : null;
            }
            return null;
        }

        private static double TicksToMilliseconds(long ticks) => ticks * 1_000.0 / Stopwatch.Frequency;
        private static long StopwatchTicksTo100ns(long ticks) => (long)(ticks * 10_000_000.0 / Stopwatch.Frequency);

        private static void UpdateMaximum(ref long target, long value)
        {
            var current = Interlocked.Read(ref target);
            while (value > current)
            {
                var prior = Interlocked.CompareExchange(ref target, value, current);
                if (prior == current) return;
                current = prior;
            }
        }
    }

    private readonly record struct CorrelationResult(long CapturedFrameOffset, double Correlation);
    private readonly record struct ClockDriftPoint(int ElapsedSeconds, long SourceFrame, long CapturedFrameOffset,
        long CapturedDevicePosition, long DeltaFramesFromNominal, double Correlation);
    private readonly record struct CaptureBlock(long FileFrameStart, long FileRawByteStart, long DevicePosition, int Frames,
        int RawBytes, int UnalignedBytes, long QpcPosition100ns, int FlagsNumeric)
    {
        public string Flags => ((AudioClientBufferFlags)FlagsNumeric).ToString();
    }
    private readonly record struct GeneratedNoiseIntegrityResult(string AlignmentState, int CapturedFrameOffset,
        long ComparedFrames, long ComparedSamples, long ExactSamples, long MismatchSamples,
        int MaxAbsErrorLsb, double? RmsErrorLsb);
    private readonly record struct PlaybackReadGap(double ElapsedAfterPlaybackStartMs, double IntervalMs,
        int RequestedFrames, int ReturnedFrames);
    private readonly record struct GeneratedCaptureVerdictInput(bool ExactFormat, bool? Association,
        long CapturedFrames, long MinimumRequiredFrames, bool RecordingError, bool FinalStatusFresh,
        bool EventWaitTimedOut, bool PacketFault, bool SignalPresent, bool FirmwareCounterTimingAvailable,
        bool FirmwareCountersClean,
        bool FirmwareFrameCountMatches, bool DeterministicReferencePass, long HostServiceDeadlineMisses,
        long GetBufferErrors);
    private readonly record struct PlaybackPosition(long Frame, long QpcPosition100ns);
    private readonly record struct EventWaitWindowSample(long WaitIndex, bool SignalReturned,
        long ElapsedAfterCaptureStartUs, long WaitElapsedUs, long IntervalFromPreviousWaitReturnUs,
        long AfterPriorDrainToWaitStartUs, long PacketDrainPassUs,
        long PacketsServicedThisPass, long EmptyDrainEndsThisPass,
        long LastPacketDevicePosition, long LastPacketFrames);
    private readonly record struct TimedHidStatus(long Qpc100ns, HidStatus Status);
    private readonly record struct CounterDeltas(ulong UnderflowFrames, ulong DroppedFrames, ulong InvalidBytes, ulong StaleFrames)
    {
        public static CounterDeltas Zero => new(0, 0, 0, 0);
        public static CounterDeltas Between(HidStatus previous, HidStatus current) => new(
            unchecked(current.UnderflowFrames - previous.UnderflowFrames),
            unchecked(current.DroppedFrames - previous.DroppedFrames),
            unchecked(current.InvalidBytes - previous.InvalidBytes),
            unchecked(current.StaleFrames - previous.StaleFrames));
        public static CounterDeltas operator +(CounterDeltas left, CounterDeltas right) => new(
            left.UnderflowFrames + right.UnderflowFrames,
            left.DroppedFrames + right.DroppedFrames,
            left.InvalidBytes + right.InvalidBytes,
            left.StaleFrames + right.StaleFrames);
        public object ToObject() => new
        {
            underflowFrames = UnderflowFrames,
            droppedFrames = DroppedFrames,
            invalidBytes = InvalidBytes,
            staleFrames = StaleFrames,
        };
    }
    private sealed record StatusCounterTiming(string State, int Samples, double StartupBoundarySeconds,
        long PlaybackStopQpc100ns, CounterDeltas PrePlayback, CounterDeltas PlaybackStartBoundary,
        CounterDeltas Startup, CounterDeltas StartupBoundary,
        CounterDeltas SteadyState, CounterDeltas PlaybackStopBoundary, CounterDeltas PostPlayback,
        string[] Issues, string Semantics)
    {
        public object ToObject() => new
        {
            state = State,
            statusSamples = Samples,
            startupBoundarySeconds = StartupBoundarySeconds,
            playbackStopQpc100ns = PlaybackStopQpc100ns,
            prePlayback = PrePlayback.ToObject(),
            playbackStartBoundary = PlaybackStartBoundary.ToObject(),
            startup = Startup.ToObject(),
            startupBoundary = StartupBoundary.ToObject(),
            steadyState = SteadyState.ToObject(),
            playbackStopBoundary = PlaybackStopBoundary.ToObject(),
            postPlayback = PostPlayback.ToObject(),
            issues = Issues,
            semantics = Semantics,
        };

        public object ToCaptureObject(long captureStartQpc100ns, long captureStopQpc100ns) => new
        {
            state = State,
            statusSamples = Samples,
            startupBoundarySeconds = StartupBoundarySeconds,
            captureStartQpc100ns,
            captureStopQpc100ns,
            preCapture = PrePlayback.ToObject(),
            captureStartBoundary = PlaybackStartBoundary.ToObject(),
            startup = Startup.ToObject(),
            startupBoundary = StartupBoundary.ToObject(),
            steadyState = SteadyState.ToObject(),
            captureStopBoundary = PlaybackStopBoundary.ToObject(),
            postCapture = PostPlayback.ToObject(),
            issues = Issues,
            semantics = "Cumulative firmware counters are attributed using HID report host-receive QPC times. Capture startup excludes the declared startup boundary, steady-state counts span that boundary through the requested capture stop, and stop/post-capture counts are reported separately. HID reports are periodic snapshots rather than per-sample firmware timestamps.",
        };
    }
    private readonly record struct SampleIntegrityResult(long ComparedFrames, long ComparedSamples, long ExactSamples, long MismatchSamples,
        int MaxAbsErrorLsb, double? RmsErrorLsb, long UnmatchedSourceFrames, long UnmatchedCaptureFramesAfterAlignment,
        long CaptureFramesBeforeAlignment, long UnalignedCaptureFrames = 0, int AlignedCaptureBlocks = 0,
        int UnalignedCaptureBlocks = 0)
    {
        public double ExactSampleFraction => ComparedSamples == 0 ? 0 : ExactSamples / (double)ComparedSamples;
    }

    private sealed record ClockDriftResult(string State, string Method, double? EstimatedRelativeDriftFramesPerSecond,
        ClockDriftPoint[] Points, string? Reason, int RequestedPoints = 0)
    {
        public double? EstimatedRelativeDriftPpm => EstimatedRelativeDriftFramesPerSecond / SampleRate * 1_000_000;
        public static ClockDriftResult Unavailable(string reason, int requestedPoints = 0) =>
            new("UNAVAILABLE", "PCM correlation offsets across one-second intervals.", null,
                Array.Empty<ClockDriftPoint>(), reason, requestedPoints);
        public object ToObject() => new
        {
            state = State,
            method = Method,
            estimatedRelativeDriftFramesPerSecond = EstimatedRelativeDriftFramesPerSecond,
            estimatedRelativeDriftPpm = EstimatedRelativeDriftPpm,
            requestedPoints = RequestedPoints,
            observedPoints = Points.Length,
            measuredThroughElapsedSeconds = Points.Length == 0 ? (int?)null : Points[^1].ElapsedSeconds,
            coverageFraction = RequestedPoints <= 0 ? (double?)null : Points.Length / (double)RequestedPoints,
            points = Points,
            reason = Reason,
            semantics = "Relative sample-position drift inferred from Windows playback/capture PCM correlation; this does not isolate either endpoint's oscillator or USB feedback loop.",
        };
    }

    private sealed record DeviceAssociation(bool? RenderWithHid, bool? CaptureWithHid, bool? RenderWithCapture)
    {
        public string Overall => RenderWithHid == false || CaptureWithHid == false || RenderWithCapture == false
            ? "FAIL"
            : RenderWithHid is null || CaptureWithHid is null || RenderWithCapture is null ? "INCONCLUSIVE" : "PASS";

        public object ToObject() => new
        {
            method = "Compare PnP ContainerId values for selected render/capture endpoint property stores and selected present HID interface devnode.",
            renderAndHidSameContainer = State(RenderWithHid),
            captureAndHidSameContainer = State(CaptureWithHid),
            renderAndCaptureSameContainer = State(RenderWithCapture),
            outcome = Overall,
        };

        private static string State(bool? value) => value switch { true => "TRUE", false => "FALSE", null => "UNKNOWN" };
    }

    private sealed record HidCallbackPerformance(byte CoreMask, byte SampleFlags, ushort CpuMhz, uint SampleRateHz,
        uint CallbackCount, uint ProcessedFrames, uint MaxElapsedServiceCycles, uint DeadlineMisses,
        ushort MaxUtilizationPermille, ushort MaxPreupdateObservationCycles, uint[] UtilizationHistogram)
    {
        public bool CycleCounterMigrationObserved => (SampleFlags & 0x80) != 0;
        public bool CumulativeCountersSaturated => (SampleFlags & 0x10) != 0;
        public bool PreupdateObservationSaturated => (SampleFlags & 0x40) != 0;
        public bool ServiceBudgetSaturated => (SampleFlags & 0x20) != 0;
        public bool HasCompleteCycleMeasurements => !CycleCounterMigrationObserved &&
            !CumulativeCountersSaturated && !PreupdateObservationSaturated && !ServiceBudgetSaturated;
        public int? P50UtilizationUpperBoundPermille => CumulativeCountersSaturated ? null :
            GetCallbackUtilizationPercentileUpperBoundPermille(UtilizationHistogram, 50);
        public int? P95UtilizationUpperBoundPermille => CumulativeCountersSaturated ? null :
            GetCallbackUtilizationPercentileUpperBoundPermille(UtilizationHistogram, 95);
        public int? P99UtilizationUpperBoundPermille => CumulativeCountersSaturated ? null :
            GetCallbackUtilizationPercentileUpperBoundPermille(UtilizationHistogram, 99);
        public object ToObject() => new
        {
            protocolVersion = 1,
            cpuMhz = CpuMhz,
            sampleRateHz = SampleRateHz,
            callbackCount = CallbackCount,
            processedFrames = ProcessedFrames,
            callbackElapsedServiceMaxCycles = MaxElapsedServiceCycles,
            callbackToMetricsLockEntryMaxCycles = MaxPreupdateObservationCycles,
            deadlineMisses = DeadlineMisses,
            callbackServiceBudgetMaxPermille = MaxUtilizationPermille,
            callbackServiceBudgetP50UpperBoundPermille = P50UtilizationUpperBoundPermille,
            callbackServiceBudgetP95UpperBoundPermille = P95UtilizationUpperBoundPermille,
            callbackServiceBudgetP99UpperBoundPermille = P99UtilizationUpperBoundPermille,
            coreMask = CoreMask,
            cycleCounterMigrationObserved = CycleCounterMigrationObserved,
            cumulativeCountersSaturated = CumulativeCountersSaturated,
            preupdateObservationSaturated = PreupdateObservationSaturated,
            serviceBudgetSaturated = ServiceBudgetSaturated,
            observedCores = Enumerable.Range(0, 2).Where(core => (CoreMask & (1 << core)) != 0).ToArray(),
            callbackServiceBudgetHistogram = UtilizationHistogram.Select((count, index) => new
            {
                upperBoundPermille = CallbackUtilizationBucketUpperBoundsPermille[index],
                count,
            }).ToArray(),
            callbackServiceBudgetHistogramSemantics = "Eight fixed bins of the partial lower-bound estimate (PCM-processing elapsed cycles plus callback-to-metrics-lock-entry observation) divided by the nominal per-block deadline, rounded up to whole permille so any over-deadline sample falls above <=1000: <=100, <=250, <=500, <=750, <=1000, <=1500, <=2000, and >2000 permille. Percentiles are bucket upper bounds, not exact quantiles. This is not full callback service time or percentage of CPU capacity consumed.",
            timingSemantics = "callbackElapsedServiceMaxCycles covers elapsed core cycles from callback entry to PCM processing completion and includes time preempted by interrupts or higher-priority tasks; it is not callback-exclusive CPU time. callbackToMetricsLockEntryMaxCycles measures the elapsed interval from processing completion to the first cycle sample after metrics-lock entry; it includes lock-entry delay and preemption, not the counter updates themselves. Deadline misses and the service-budget histogram add that partial interval but omit later histogram/accounting work, critical-section exit, and callback return, so they are lower-bound service estimates. The profile pins the microphone task to core 1; any observed cross-core callback, saturated cumulative counter, saturated pre-update observation, or saturated service-budget value is flagged and makes the command INCONCLUSIVE. Cumulative-counter saturation also suppresses histogram percentiles because the counts may no longer be comparable. These are device callback estimates, not host or USB bus timings.",
        };
    }

    private sealed record HidCallbackInterarrivalReadResult(string Availability, string State,
        HidCallbackInterarrivalReport? Report, string? Reason)
    {
        // This host timestamp follows GetFeature completion; report 4 has no firmware timestamp.
        public object ToTimedObject(long hostQpc100nsAfterFeatureRead) => new
        {
            hostQpc100nsAfterFeatureRead,
            report = ToObject(),
        };

        public object ToObject() => Report is { } report
            ? report.ToObject()
            : new
            {
                state = State,
                availability = Availability,
                reportId = HidCallbackInterarrivalReportId,
                reason = Reason,
                semantics = "Report 4 is optional. An unsupported, unreadable, or invalid optional report does not change report 3 status or the PCM qualification verdict.",
            };
    }

    private sealed record HidCallbackInterarrivalReport(byte Version, byte Flags, bool LegacyZeroDelta,
        ushort CpuMHz, uint SampleRateHz,
        uint NominalIntervalCycles, uint ValidIntervalCount, uint MinimumInterarrivalCycles,
        uint MaximumInterarrivalCycles, uint MaximumAbsoluteDeviationCycles, uint[] Histogram)
    {
        public byte ObservedCoreMask => (byte)(Flags & 0x03);
        public bool Saturated => (Flags & HidCallbackInterarrivalSaturatedFlag) != 0;
        public bool Ambiguous => LegacyZeroDelta || (Flags & HidCallbackInterarrivalAmbiguousFlag) != 0;
        public bool CrossCoreObserved => (Flags & HidCallbackInterarrivalCrossCoreFlag) != 0;
        public ulong HistogramTotal => Histogram.Aggregate(0UL, (sum, count) => sum + count);
        public string State => ValidIntervalCount == 0 || Saturated || Ambiguous || CrossCoreObserved
            ? "INCONCLUSIVE" : "MEASURED";

        public HidCallbackInterarrivalPercentileBucket? PercentileBucket(int percentilePermille)
        {
            if (percentilePermille is < 1 or > 1_000)
                throw new ArgumentOutOfRangeException(nameof(percentilePermille));
            if (Saturated || LegacyZeroDelta || ValidIntervalCount == 0 || HistogramTotal != ValidIntervalCount) return null;

            var targetRank = ((ulong)ValidIntervalCount * (uint)percentilePermille + 999) / 1_000;
            ulong cumulative = 0;
            for (var index = 0; index < Histogram.Length; index++)
            {
                cumulative += Histogram[index];
                if (cumulative < targetRank) continue;
                var bounds = CallbackInterarrivalBucketBoundsFor(index, NominalIntervalCycles);
                return new HidCallbackInterarrivalPercentileBucket(percentilePermille, targetRank, index,
                    bounds.Label, bounds.LowerPermilleExclusive, bounds.UpperPermilleInclusive,
                    bounds.LowerCyclesExclusive, bounds.UpperCyclesInclusive);
            }
            return null;
        }

        public object ToObject()
        {
            var reasons = new List<string>();
            if (ValidIntervalCount == 0)
                reasons.Add("No valid same-core interarrival intervals have been recorded.");
            if (CrossCoreObserved)
                reasons.Add("Cross-core timing deltas were detected and excluded from the valid interval histogram.");
            if (Saturated)
                reasons.Add("The interval-count or histogram counters saturated; the counts are no longer exact.");
            if (LegacyZeroDelta)
                reasons.Add("Version 1 telemetry counted a zero modulo CCOUNT delta; it may represent a full 32-bit counter wrap.");
            else if (Ambiguous)
                reasons.Add("A zero same-core CCOUNT delta was excluded because it may represent a full 32-bit counter wrap.");
            if (HistogramTotal != ValidIntervalCount && ValidIntervalCount > 0)
                reasons.Add("The histogram total differs from the interval count, so percentile ranks are unavailable.");

            var histogram = Enumerable.Range(0, Histogram.Length).Select(index =>
            {
                var bounds = CallbackInterarrivalBucketBoundsFor(index, NominalIntervalCycles);
                return new
                {
                    bucketIndex = index,
                    label = bounds.Label,
                    lowerBoundNominalPermilleExclusive = bounds.LowerPermilleExclusive,
                    upperBoundNominalPermilleInclusive = bounds.UpperPermilleInclusive,
                    lowerBoundCyclesExclusive = bounds.LowerCyclesExclusive,
                    upperBoundCyclesInclusive = bounds.UpperCyclesInclusive,
                    lowerBoundMicrosecondsExclusive = bounds.LowerCyclesExclusive is { } lowerCycles
                        ? lowerCycles / (double)CpuMHz : (double?)null,
                    upperBoundMicrosecondsInclusive = bounds.UpperCyclesInclusive is { } upperCycles
                        ? upperCycles / (double)CpuMHz : (double?)null,
                    count = Histogram[index],
                };
            }).ToArray();

            return new
            {
                state = State,
                availability = "SUPPORTED",
                reportId = HidCallbackInterarrivalReportId,
                version = Version,
                flags = new
                {
                    raw = Flags,
                    hex = $"0x{Flags:X2}",
                    observedCoreMask = ObservedCoreMask,
                    core0Observed = (ObservedCoreMask & 1) != 0,
                    core1Observed = (ObservedCoreMask & 2) != 0,
                    saturated = Saturated,
                    ambiguous = Ambiguous,
                    crossCoreObserved = CrossCoreObserved,
                },
                cpuMHz = CpuMHz,
                sampleRateHz = SampleRateHz,
                nominalIntervalCycles = NominalIntervalCycles,
                nominalIntervalMicroseconds = NominalIntervalCycles / (double)CpuMHz,
                validIntervalCount = ValidIntervalCount,
                minimumInterarrivalCycles = MinimumInterarrivalCycles,
                minimumInterarrivalMicroseconds = MinimumInterarrivalCycles / (double)CpuMHz,
                maximumInterarrivalCycles = MaximumInterarrivalCycles,
                maximumInterarrivalMicroseconds = MaximumInterarrivalCycles / (double)CpuMHz,
                maximumAbsoluteDeviationCycles = MaximumAbsoluteDeviationCycles,
                maximumAbsoluteDeviationMicroseconds = MaximumAbsoluteDeviationCycles / (double)CpuMHz,
                histogramTotal = HistogramTotal,
                histogram,
                percentiles = new
                {
                    p50 = PercentileBucket(500)?.ToObject(CpuMHz),
                    p95 = PercentileBucket(950)?.ToObject(CpuMHz),
                    p99 = PercentileBucket(990)?.ToObject(CpuMHz),
                },
                reasons,
                semantics = "Firmware callback interarrival deltas are in CPU cycles. The first callback after reset or lifecycle-generation change seeds the timing baseline only. Cross-core deltas and zero modulo deltas are flagged and excluded; zero can represent a full 32-bit CCOUNT wrap. Other intervals spanning one or more full wraps can remain ambiguous because the report uses a 32-bit counter. Percentiles are inclusive upper bounds of the observed nominal-interval histogram bucket; the >2.000× bucket has no finite upper bound. Saturated values are inexact.",
            };
        }
    }

    private sealed record HidCallbackInterarrivalPercentileBucket(int PercentilePermille, ulong SampleRank,
        int BucketIndex, string Label, ushort? LowerBoundNominalPermilleExclusive,
        ushort? UpperBoundNominalPermilleInclusive, uint? LowerBoundCyclesExclusive,
        uint? UpperBoundCyclesInclusive)
    {
        public object ToObject(ushort cpuMHz) => new
        {
            percentile = PercentilePermille / 10.0,
            sampleRank = SampleRank,
            bucketIndex = BucketIndex,
            label = Label,
            lowerBoundNominalPermilleExclusive = LowerBoundNominalPermilleExclusive,
            upperBoundNominalPermilleInclusive = UpperBoundNominalPermilleInclusive,
            lowerBoundCyclesExclusive = LowerBoundCyclesExclusive,
            upperBoundCyclesInclusive = UpperBoundCyclesInclusive,
            lowerBoundMicrosecondsExclusive = LowerBoundCyclesExclusive is { } lowerCycles
                ? lowerCycles / (double)cpuMHz : (double?)null,
            upperBoundMicrosecondsInclusive = UpperBoundCyclesInclusive is { } upperCycles
                ? upperCycles / (double)cpuMHz : (double?)null,
            estimateSemantics = "The percentile rank falls in this bucket; no interpolation within the bucket is implied.",
        };
    }

    private static CallbackInterarrivalBucketBounds CallbackInterarrivalBucketBoundsFor(int index,
        uint nominalIntervalCycles)
    {
        var lowerPermille = index == 0 ? (ushort?)null : CallbackInterarrivalBucketUpperBoundsPermille[index - 1];
        var upperPermille = index < CallbackInterarrivalBucketUpperBoundsPermille.Length
            ? CallbackInterarrivalBucketUpperBoundsPermille[index] : (ushort?)null;
        var lowerCycles = lowerPermille is { } lower
            ? (uint)((ulong)nominalIntervalCycles * lower / 1_000) : (uint?)null;
        var upperCycles = upperPermille is { } upper
            ? (uint)((ulong)nominalIntervalCycles * upper / 1_000) : (uint?)null;
        var label = lowerPermille is null
            ? $"≤ {upperPermille!.Value / 1_000.0:F3}× nominal"
            : upperPermille is null
                ? $"> {lowerPermille.Value / 1_000.0:F3}× nominal"
                : $"> {lowerPermille.Value / 1_000.0:F3}× and ≤ {upperPermille.Value / 1_000.0:F3}× nominal";
        return new CallbackInterarrivalBucketBounds(label, lowerPermille, upperPermille, lowerCycles, upperCycles);
    }

    private sealed record CallbackInterarrivalBucketBounds(string Label, ushort? LowerPermilleExclusive,
        ushort? UpperPermilleInclusive, uint? LowerCyclesExclusive, uint? UpperCyclesInclusive);

    private sealed record HidCallbackBoundaryReadResult(string Availability, string State,
        HidCallbackBoundaryReport? Report, string? Reason)
    {
        public object ToObject() => Report is { } report
            ? report.ToObject()
            : new
            {
                state = State,
                availability = Availability,
                reportId = HidCallbackBoundaryReportId,
                reason = Reason,
                semantics = "Report 5 is optional. An unsupported, unreadable, or invalid optional report does not change Report 3 status or the PCM qualification verdict.",
            };
    }

    private sealed record HidCallbackBoundaryReport(byte Version, byte Flags, ushort CpuMHz,
        uint SampleRateHz, uint NominalIntervalCycles, uint ValidSampleCount, uint ErrorReturnCount,
        uint MinimumElapsedCycles, uint MaximumElapsedCycles, uint[] Histogram)
    {
        public byte ObservedCoreMask => (byte)(Flags & 0x03);
        public bool Saturated => (Flags & HidCallbackBoundarySaturatedFlag) != 0;
        public bool Ambiguous => (Flags & HidCallbackBoundaryAmbiguousFlag) != 0;
        public bool GenerationMismatchObserved => (Flags & HidCallbackBoundaryGenerationMismatchFlag) != 0;
        public bool CrossCoreObserved => (Flags & HidCallbackBoundaryCrossCoreFlag) != 0;
        public ulong HistogramTotal => Histogram.Aggregate(0UL, (sum, count) => sum + count);
        public string State => ValidSampleCount == 0 || Saturated || Ambiguous ||
            GenerationMismatchObserved || CrossCoreObserved
            ? "INCONCLUSIVE" : "MEASURED";

        public HidCallbackBoundaryPercentileBucket? PercentileBucket(int percentilePermille)
        {
            if (percentilePermille is < 1 or > 1_000)
                throw new ArgumentOutOfRangeException(nameof(percentilePermille));
            if (Saturated || ValidSampleCount == 0 || HistogramTotal != ValidSampleCount) return null;
            var targetRank = ((ulong)ValidSampleCount * (uint)percentilePermille + 999) / 1_000;
            ulong cumulative = 0;
            for (var index = 0; index < Histogram.Length; index++)
            {
                cumulative += Histogram[index];
                if (cumulative < targetRank) continue;
                var bounds = CallbackBoundaryBucketBoundsFor(index, NominalIntervalCycles);
                return new HidCallbackBoundaryPercentileBucket(percentilePermille, targetRank, index,
                    bounds.Label, bounds.LowerPermilleExclusive, bounds.UpperPermilleInclusive,
                    bounds.LowerCyclesExclusive, bounds.UpperCyclesInclusive);
            }
            return null;
        }

        public object ToObject()
        {
            var reasons = new List<string>();
            if (ValidSampleCount == 0) reasons.Add("No valid same-core caller-boundary samples have been recorded.");
            if (CrossCoreObserved) reasons.Add("Cross-core CCOUNT samples were detected and excluded from the elapsed-time histogram.");
            if (GenerationMismatchObserved) reasons.Add("At least one callback crossed a lifecycle/reset generation and was excluded from the elapsed-time histogram.");
            if (Ambiguous) reasons.Add("A zero modulo CCOUNT delta was excluded because it may represent a full 32-bit counter wrap.");
            if (Saturated) reasons.Add("A cumulative counter or histogram bin saturated; counts and percentile ranks may be inexact.");
            if (HistogramTotal != ValidSampleCount && ValidSampleCount > 0)
                reasons.Add("The histogram total differs from the valid sample count, so percentile ranks are unavailable.");

            var histogram = Enumerable.Range(0, Histogram.Length).Select(index =>
            {
                var bounds = CallbackBoundaryBucketBoundsFor(index, NominalIntervalCycles);
                return new
                {
                    bucketIndex = index,
                    label = bounds.Label,
                    lowerBoundNominalPermilleExclusive = bounds.LowerPermilleExclusive,
                    upperBoundNominalPermilleInclusive = bounds.UpperPermilleInclusive,
                    lowerBoundCyclesExclusive = bounds.LowerCyclesExclusive,
                    upperBoundCyclesInclusive = bounds.UpperCyclesInclusive,
                    lowerBoundMicrosecondsExclusive = bounds.LowerCyclesExclusive is { } lower
                        ? lower / (double)CpuMHz : (double?)null,
                    upperBoundMicrosecondsInclusive = bounds.UpperCyclesInclusive is { } upper
                        ? upper / (double)CpuMHz : (double?)null,
                    count = Histogram[index],
                };
            }).ToArray();

            return new
            {
                state = State,
                availability = "SUPPORTED",
                reportId = HidCallbackBoundaryReportId,
                version = Version,
                flags = new
                {
                    raw = Flags,
                    hex = $"0x{Flags:X2}",
                    observedCoreMask = ObservedCoreMask,
                    core0Observed = (ObservedCoreMask & 1) != 0,
                    core1Observed = (ObservedCoreMask & 2) != 0,
                    saturated = Saturated,
                    ambiguous = Ambiguous,
                    generationMismatchObserved = GenerationMismatchObserved,
                    crossCoreObserved = CrossCoreObserved,
                },
                cpuMHz = CpuMHz,
                sampleRateHz = SampleRateHz,
                nominalIntervalCycles = NominalIntervalCycles,
                nominalIntervalMicroseconds = NominalIntervalCycles / (double)CpuMHz,
                validSampleCount = ValidSampleCount,
                callbackErrorReturnCount = ErrorReturnCount,
                minimumCallerBoundaryElapsedCycles = MinimumElapsedCycles,
                minimumCallerBoundaryElapsedMicroseconds = MinimumElapsedCycles / (double)CpuMHz,
                maximumCallerBoundaryElapsedCycles = MaximumElapsedCycles,
                maximumCallerBoundaryElapsedMicroseconds = MaximumElapsedCycles / (double)CpuMHz,
                histogramTotal = HistogramTotal,
                histogram,
                percentiles = new
                {
                    p50 = PercentileBucket(500)?.ToObject(CpuMHz),
                    p95 = PercentileBucket(950)?.ToObject(CpuMHz),
                    p99 = PercentileBucket(990)?.ToObject(CpuMHz),
                },
                reasons,
                semantics = "Report 5 measures CCOUNT cycles from immediately before the pinned UAC microphone task invokes user_cfg.input_cb until immediately after it returns. Elapsed time includes time preempted by interrupts and higher-priority tasks; it is not exclusive CPU cycles, CPU utilization, host WASAPI service, or USB delivery. Error returns are included in the distribution and counted separately. Unsigned subtraction supports one 32-bit CCOUNT wrap; a zero modulo delta is excluded as ambiguous, and intervals spanning multiple full wraps can remain ambiguous. Percentiles are histogram bucket upper bounds, not exact quantiles.",
            };
        }
    }

    private sealed record HidCallbackBoundaryPercentileBucket(int PercentilePermille, ulong SampleRank,
        int BucketIndex, string Label, ushort? LowerBoundNominalPermilleExclusive,
        ushort? UpperBoundNominalPermilleInclusive, uint? LowerBoundCyclesExclusive,
        uint? UpperBoundCyclesInclusive)
    {
        public object ToObject(ushort cpuMHz) => new
        {
            percentile = PercentilePermille / 10.0,
            sampleRank = SampleRank,
            bucketIndex = BucketIndex,
            label = Label,
            lowerBoundNominalPermilleExclusive = LowerBoundNominalPermilleExclusive,
            upperBoundNominalPermilleInclusive = UpperBoundNominalPermilleInclusive,
            lowerBoundCyclesExclusive = LowerBoundCyclesExclusive,
            upperBoundCyclesInclusive = UpperBoundCyclesInclusive,
            lowerBoundMicrosecondsExclusive = LowerBoundCyclesExclusive is { } lower
                ? lower / (double)cpuMHz : (double?)null,
            upperBoundMicrosecondsInclusive = UpperBoundCyclesInclusive is { } upper
                ? upper / (double)cpuMHz : (double?)null,
            estimateSemantics = "The percentile rank falls in this bucket; no interpolation within the bucket is implied.",
        };
    }

    private static CallbackBoundaryBucketBounds CallbackBoundaryBucketBoundsFor(int index,
        uint nominalIntervalCycles)
    {
        var lowerPermille = index == 0 ? (ushort?)null : CallbackBoundaryBucketUpperBoundsPermille[index - 1];
        var upperPermille = index < CallbackBoundaryBucketUpperBoundsPermille.Length
            ? CallbackBoundaryBucketUpperBoundsPermille[index] : (ushort?)null;
        var lowerCycles = lowerPermille is { } lower
            ? (uint)((ulong)nominalIntervalCycles * lower / 1_000) : (uint?)null;
        var upperCycles = upperPermille is { } upper
            ? (uint)((ulong)nominalIntervalCycles * upper / 1_000) : (uint?)null;
        var label = lowerPermille is null
            ? $"≤ {upperPermille!.Value / 1_000.0:F3}× nominal"
            : upperPermille is null
                ? $"> {lowerPermille.Value / 1_000.0:F3}× nominal"
                : $"> {lowerPermille.Value / 1_000.0:F3}× and ≤ {upperPermille.Value / 1_000.0:F3}× nominal";
        return new CallbackBoundaryBucketBounds(label, lowerPermille, upperPermille, lowerCycles, upperCycles);
    }

    private sealed record CallbackBoundaryBucketBounds(string Label, ushort? LowerPermilleExclusive,
        ushort? UpperPermilleInclusive, uint? LowerCyclesExclusive, uint? UpperCyclesInclusive);

    private readonly record struct HidStatus(uint PlaybackFrames, uint CaptureFrames, uint GeneratedFrames, uint UnderflowFrames,
        uint DroppedFrames, uint InvalidBytes, uint StaleFrames, ushort RingMinFrames, ushort RingMaxFrames,
        byte Mode, byte Route, byte GainLevel, byte Muted, byte UsbFlags, byte Version, ushort CommandSequence,
        ushort AppliedSequence, ushort StatusSequence, ushort LifecycleGeneration, ushort RingNowFrames)
    {
        public object ToObject() => new
        {
            playbackFrames = PlaybackFrames,
            captureFrames = CaptureFrames,
            generatedFrames = GeneratedFrames,
            loopbackUnderflowFrames = UnderflowFrames,
            playbackDroppedFrames = DroppedFrames,
            malformedBytes = InvalidBytes,
            staleFrames = StaleFrames,
            ringMinFrames = RingMinFrames,
            ringMaxFrames = RingMaxFrames,
            ringCurrentFrames = RingNowFrames,
            commandSequence = CommandSequence,
            appliedSequence = AppliedSequence,
            statusSequence = StatusSequence,
            lifecycleGeneration = LifecycleGeneration,
            mode = Mode switch
            {
                0 => "generated",
                1 => "identity",
                2 => "waveshaper",
                3 => "delay",
                4 => "synth",
                _ => "unknown",
            },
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
    public static WasapiPlayerBuilder ApplyPlayerShareMode(this WasapiPlayerBuilder builder, AudioClientShareMode mode) =>
        mode == AudioClientShareMode.Exclusive ? builder.WithExclusiveMode() : builder.WithSharedMode();
}
