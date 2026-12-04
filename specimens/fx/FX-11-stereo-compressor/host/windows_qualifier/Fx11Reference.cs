using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;

namespace Fx11.WindowsQualifier;

internal static class Fx11Reference
{
    public const int SampleRate = 48_000;
    public const int Channels = 2;
    public const int BlockAlign = 4;
    public const int WarmupFrames = SampleRate / 2;

    internal readonly record struct Verdict(
        string State,
        int CapturedFrameOffset,
        long ComparedFrames,
        long ComparedSamples,
        long ExactSamples,
        long MismatchSamplesOverTolerance,
        int MaximumErrorCodes,
        int MaximumAllowedErrorCodes,
        double? Correlation,
        string? Reason)
    {
        public object ToObject() => new
        {
            state = State,
            capturedFrameOffset = CapturedFrameOffset,
            comparedFrames = ComparedFrames,
            comparedSamples = ComparedSamples,
            exactSamples = ExactSamples,
            mismatchSamplesOverTolerance = MismatchSamplesOverTolerance,
            maximumErrorCodes = MaximumErrorCodes,
            correlation = Correlation,
            maximumAllowedErrorCodes = MaximumAllowedErrorCodes,
            reason = Reason,
        };
    }

    internal static short[] BuildSignal(int activeSeconds)
    {
        if (activeSeconds is < 2 or > 300) throw new ArgumentOutOfRangeException(nameof(activeSeconds));
        var totalFrames = checked(WarmupFrames + activeSeconds * SampleRate + SampleRate / 2);
        var pcm = new short[checked(totalFrames * Channels)];
        var random = 0x11C04A55u;
        for (var frame = WarmupFrames; frame < WarmupFrames + activeSeconds * SampleRate; frame++)
        {
            var left = NextSample(ref random);
            var right = NextSample(ref random);
            pcm[frame * Channels] = left;
            pcm[frame * Channels + 1] = right;
        }
        return pcm;
    }

    internal static short[] RenderReference(short[] input, int preset, bool bypass)
    {
        if (input.Length % Channels != 0) throw new ArgumentException("Input is not complete stereo frames.");
        if (preset is < 0 or > 2) throw new ArgumentOutOfRangeException(nameof(preset));
        var output = new short[input.Length];
        if (bypass)
        {
            input.CopyTo(output, 0);
            return output;
        }

        var p = Preset(preset);
        var envelope = 0.0;
        var attackMemory = Math.Exp(-1000.0 / (p.AttackMs * SampleRate));
        var releaseMemory = Math.Exp(-1000.0 / (p.ReleaseMs * SampleRate));
        for (var frame = 0; frame < input.Length / Channels; frame++)
        {
            var left = input[frame * Channels] / 32768.0;
            var right = input[frame * Channels + 1] / 32768.0;
            var peak = Math.Max(Math.Abs(left), Math.Abs(right));
            var memory = peak > envelope ? attackMemory : releaseMemory;
            envelope = memory * envelope + (1.0 - memory) * peak;

            var level = 10.0 * Math.Log10(Math.Max(1.0e-18, envelope * envelope));
            var over = level - p.ThresholdDb;
            var slope = (p.Ratio - 1.0) / p.Ratio;
            double reduction = 0.0;
            if (p.KneeDb <= 0.0)
                reduction = over > 0.0 ? slope * over : 0.0;
            else if (over >= 0.5 * p.KneeDb)
                reduction = slope * over;
            else if (over > -0.5 * p.KneeDb)
            {
                var distance = over + 0.5 * p.KneeDb;
                reduction = slope * distance * distance / (2.0 * p.KneeDb);
            }

            var gain = Math.Pow(10.0, (p.MakeupDb - reduction) / 20.0);
            output[frame * Channels] = Quantize(p.Output * (left + p.Mix * (left * gain - left)));
            output[frame * Channels + 1] = Quantize(p.Output * (right + p.Mix * (right * gain - right)));
        }
        return output;
    }

    internal static Verdict Compare(short[] expected, byte[] captured, int activeFrames, bool exactFormat,
        bool exclusive, int allowedErrorCodes = 2)
    {
        if (!exclusive)
            return Inconclusive("Shared mode permits Windows Audio Engine mixing and conversion; exact comparison is diagnostic only.", allowedErrorCodes);
        if (!exactFormat)
            return Inconclusive("The negotiated render or record format is not PCM16 stereo at 48 kHz.", allowedErrorCodes);
        if (allowedErrorCodes is < 0 or > 2)
            return Fail("Tolerance exceeds the documented two-code DSP reference bound.", allowedErrorCodes);
        if (captured.Length % BlockAlign != 0)
            return Fail("Capture has a trailing partial stereo frame.", allowedErrorCodes);

        var captureFrames = captured.Length / BlockAlign;
        var expectedActiveEnd = WarmupFrames + activeFrames;
        if (expectedActiveEnd > expected.Length / Channels)
            return Fail("Reference buffer is shorter than the requested active interval.", allowedErrorCodes);
        if (captureFrames < 512)
            return Fail("Capture is too short to establish a deterministic source alignment.", allowedErrorCodes);
        if (!HasNonSilence(expected, WarmupFrames, Math.Min(activeFrames, SampleRate)) ||
            !HasNonSilence(captured, 0, captureFrames))
            return Fail("The active comparison signal is silent.", allowedErrorCodes);

        var anchor = FindAnchor(expected, captured);
        if (anchor.Offset < 0 || anchor.Correlation < 0.70 || !anchor.Unique)
            return Fail("No unique positive initial source alignment reached the 0.70 correlation threshold.", allowedErrorCodes);
        var available = Math.Max(0, captureFrames - anchor.Offset);
        var comparedFrames = Math.Min(activeFrames, available);
        if (comparedFrames < activeFrames)
            return new Verdict("FAIL", anchor.Offset, comparedFrames, comparedFrames * Channels, 0, 0, 0, allowedErrorCodes,
                anchor.Correlation, $"Capture truncates the active signal: {comparedFrames} of {activeFrames} requested frames were available.");

        long exactSamples = 0;
        long mismatches = 0;
        var maximumError = 0;
        for (var frame = 0; frame < activeFrames; frame++)
        {
            for (var channel = 0; channel < Channels; channel++)
            {
                var expectedSample = expected[(WarmupFrames + frame) * Channels + channel];
                var byteIndex = ((anchor.Offset + frame) * BlockAlign) + channel * 2;
                var actualSample = BinaryPrimitives.ReadInt16LittleEndian(captured.AsSpan(byteIndex, 2));
                var error = Math.Abs((int)actualSample - expectedSample);
                if (error == 0) exactSamples++;
                if (error > allowedErrorCodes) mismatches++;
                maximumError = Math.Max(maximumError, error);
            }
        }

        return new Verdict(mismatches == 0 ? "PASS" : "FAIL", anchor.Offset, activeFrames,
            activeFrames * Channels, exactSamples, mismatches, maximumError, allowedErrorCodes, anchor.Correlation,
            mismatches == 0 ? null : $"Fixed-anchor PCM comparison found sample errors above the {allowedErrorCodes}-code tolerance.");
    }

    internal static bool HasExactFormat(int sampleRate, int channels, int bitsPerSample, int blockAlign, bool pcm) =>
        sampleRate == SampleRate && channels == Channels && bitsPerSample == 16 && blockAlign == BlockAlign && pcm;

    internal static string IdentifierToken(string value)
    {
        if (string.IsNullOrWhiteSpace(value)) throw new ArgumentException("A nonempty identifier is required.", nameof(value));
        var canonical = value.Trim().ToUpperInvariant();
        return "sha256:" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(canonical))).ToLowerInvariant();
    }

    internal static string RedactIdentifiers(string text, params string?[] rawIdentifiers)
    {
        foreach (var rawIdentifier in rawIdentifiers)
            if (!string.IsNullOrWhiteSpace(rawIdentifier))
                text = text.Replace(rawIdentifier, "[REDACTED]", StringComparison.OrdinalIgnoreCase);
        return text;
    }

    internal static bool TryCopyCapturePacket(ReadOnlySpan<byte> source, int frameCount, int blockAlign,
        Span<byte> scratch, bool silent, out int byteCount)
    {
        byteCount = 0;
        if (frameCount <= 0 || blockAlign <= 0) return false;
        var required = (long)frameCount * blockAlign;
        if (required > scratch.Length || required > int.MaxValue || (!silent && required > source.Length)) return false;
        byteCount = (int)required;
        if (silent) scratch[..byteCount].Clear();
        else source[..byteCount].CopyTo(scratch);
        return true;
    }

    internal static bool IsEndpointEligible(string id, string expectedId, bool active, string flow, string expectedFlow) =>
        !string.IsNullOrWhiteSpace(expectedId) && string.Equals(id, expectedId, StringComparison.OrdinalIgnoreCase) &&
        active && string.Equals(flow, expectedFlow, StringComparison.OrdinalIgnoreCase);

    internal static string CompareContainers(Guid? left, Guid? right) => left is null || right is null
        ? "INCONCLUSIVE" : left.Value == right.Value ? "PASS" : "FAIL";

    internal static string PhysicalUsbDisposition(bool renderStreamOpened, bool captureStreamOpened,
        string audioContainerAssociation, string fx11VidPidAssociation)
    {
        if (!renderStreamOpened && !captureStreamOpened) return "NOT-RUN";
        if (audioContainerAssociation == "FAIL" || fx11VidPidAssociation == "FAIL") return "FAIL";
        return renderStreamOpened && captureStreamOpened && audioContainerAssociation == "PASS" && fx11VidPidAssociation == "PASS"
            ? "HOST-OBSERVED"
            : "INCONCLUSIVE";
    }

    internal static string ControlFreshness(HidStatus? baseline, HidStatus? candidate, int expectedPreset, bool expectedBypass)
    {
        if (baseline is null || candidate is null) return "INCONCLUSIVE";
        var advance = unchecked((int)(candidate.Value.Resets - baseline.Value.Resets)) > 0;
        if (!advance) return "INCONCLUSIVE";
        return candidate.Value.Preset == expectedPreset && candidate.Value.Bypass == expectedBypass ? "PASS" : "FAIL";
    }

    internal static bool TryParseHidStatus(ReadOnlySpan<byte> report, out HidStatus status)
    {
        status = default;
        var start = report.Length == 41 && report[0] == 2 ? 1 : 0;
        if (report.Length - start != 40) return false;
        var payload = report[start..];
        if (payload[0] != 1 || payload[1] != 11 || payload[2] > 2 || (payload[3] & 0xF0) != 0) return false;
        status = new HidStatus(payload[2], (payload[3] & 0x02) != 0,
            BinaryPrimitives.ReadUInt32LittleEndian(payload[24..28]), payload[3]);
        return true;
    }

    internal static int RunSelfCheck()
    {
        var input = BuildSignal(2);
        var expected = RenderReference(input, 0, false);
        var activeFrames = SampleRate * 2;
        var capture = ToBytes(expected.AsSpan(WarmupFrames * Channels, activeFrames * Channels));
        var bypassExpected = RenderReference(input, 0, true);
        var bypassCapture = ToBytes(bypassExpected.AsSpan(WarmupFrames * Channels, activeFrames * Channels));
        var baseline = new HidStatus(0, false, 8, 0);
        var fresh = new HidStatus(2, false, 9, 0);
        var freshBypass = new HidStatus(2, true, 10, 0);
        var wrongFresh = new HidStatus(1, false, 9, 0);
        var stale = baseline;
        var testScratch = Enumerable.Repeat((byte)0x7F, 12).ToArray();
        var sampleIdentifier = @"\Device\USB#VID_303A&PID_80FB#EXAMPLE";
        var identifierToken = IdentifierToken(sampleIdentifier);
        var redactSource = $"selected={sampleIdentifier}";
        var redacted = RedactIdentifiers(redactSource, sampleIdentifier);
        var outputDirectoryChecks = QualifierSafety.VerifyOutputDirectoryPreflight();
        var checks = new List<(string name, bool passed)>
        {
            ("deterministic PCM stimulus", input.AsSpan().SequenceEqual(BuildSignal(2))),
            ("strict compressor reference", Compare(expected, capture, activeFrames, true, true).State == "PASS"),
            ("wrong render endpoint ID is rejected", !IsEndpointEligible("wrong-id", "fx-render", true, "Render", "Render")),
            ("wrong capture endpoint ID is rejected", !IsEndpointEligible("wrong-id", "fx-capture", true, "Capture", "Capture")),
            ("generic descriptor labels are accepted only with explicit IDs and expected flow", IsEndpointEligible("fx-render", "fx-render", true, "Render", "Render") && IsEndpointEligible("fx-capture", "fx-capture", true, "Capture", "Capture")),
            ("wrong endpoint flow is rejected", !IsEndpointEligible("fx-render", "fx-render", true, "Capture", "Render")),
            ("inactive endpoint is rejected", !IsEndpointEligible("fx-render", "fx-render", false, "Render", "Render")),
            ("matching render/capture container IDs associate", CompareContainers(Guid.Parse("11111111-1111-1111-1111-111111111111"), Guid.Parse("11111111-1111-1111-1111-111111111111")) == "PASS"),
            ("different endpoint containers fail association", CompareContainers(Guid.Parse("11111111-1111-1111-1111-111111111111"), Guid.Parse("22222222-2222-2222-2222-222222222222")) == "FAIL"),
            ("unavailable endpoint container is inconclusive", CompareContainers(null, Guid.Parse("11111111-1111-1111-1111-111111111111")) == "INCONCLUSIVE"),
            ("physical USB stays NOT-RUN without streaming", PhysicalUsbDisposition(false, false, "PASS", "PASS") == "NOT-RUN"),
            ("stream without VID PID association stays inconclusive", PhysicalUsbDisposition(true, true, "PASS", "INCONCLUSIVE") == "INCONCLUSIVE"),
            ("stream associated with the wrong USB container fails", PhysicalUsbDisposition(true, true, "PASS", "FAIL") == "FAIL"),
            ("same-container VID PID streaming is host-observed", PhysicalUsbDisposition(true, true, "PASS", "PASS") == "HOST-OBSERVED"),
            ("incorrect rate/channels/encoding are rejected", !HasExactFormat(44_100, 2, 16, 4, true) && !HasExactFormat(48_000, 1, 16, 2, true) && !HasExactFormat(48_000, 2, 16, 4, false)),
            ("truncated capture fails", Compare(expected, capture[..^BlockAlign], activeFrames, true, true).State == "FAIL"),
            ("silent capture fails", Compare(expected, new byte[capture.Length], activeFrames, true, true).State == "FAIL"),
            ("swapped stereo channels fail", Compare(expected, SwapChannels(capture), activeFrames, true, true).State == "FAIL"),
            ("one-frame continuity loss fails at fixed anchor", Compare(expected, DropAndPadFrame(capture, 20_000), activeFrames, true, true).State == "FAIL"),
            ("one-frame duplicate fails at fixed anchor", Compare(expected, DuplicateAndTrimFrame(capture, 20_000), activeFrames, true, true).State == "FAIL"),
            ("two-code compressor deviation is tolerated", Compare(expected, ChangeSample(capture, 12_000, 2), activeFrames, true, true, 2).State == "PASS"),
            ("four-code compressor corruption fails", Compare(expected, ChangeSample(capture, 12_000, 4), activeFrames, true, true, 2).State == "FAIL"),
            ("one-code bypass corruption fails exact identity", Compare(bypassExpected, ChangeSample(bypassCapture, 12_000, 1), activeFrames, true, true, 0).State == "FAIL"),
            ("shared mode is never strict PASS", Compare(expected, capture, activeFrames, true, false).State == "INCONCLUSIVE"),
            ("fresh preset/reset status is accepted", ControlFreshness(baseline, fresh, 2, false) == "PASS"),
            ("fresh bypass/reset status is accepted", ControlFreshness(fresh, freshBypass, 2, true) == "PASS"),
            ("fresh but wrong preset fails control check", ControlFreshness(baseline, wrongFresh, 2, false) == "FAIL"),
            ("stale status is inconclusive", ControlFreshness(baseline, stale, 0, false) == "INCONCLUSIVE"),
            ("unavailable status is inconclusive", ControlFreshness(null, null, 0, false) == "INCONCLUSIVE"),
            ("status parser rejects truncated reports", !TryParseHidStatus(new byte[39], out _)),
            ("identifier token is stable and hides raw identifier text", identifierToken == IdentifierToken(sampleIdentifier.ToLowerInvariant()) && !identifierToken.Contains(sampleIdentifier, StringComparison.OrdinalIgnoreCase)),
            ("receipt text redacts raw identifiers", !redacted.Contains(sampleIdentifier, StringComparison.OrdinalIgnoreCase) && redacted.Contains("[REDACTED]", StringComparison.Ordinal)),
            ("capture packet copies only bounded bytes", TryCopyCapturePacket(new byte[] { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 }, 2, 4, testScratch, false, out var copiedBytes) && copiedBytes == 8 && testScratch.AsSpan(0, 8).SequenceEqual(new byte[] { 1, 2, 3, 4, 5, 6, 7, 8 }) && testScratch[8] == 0x7F),
            ("silent capture clears only bounded packet bytes", TryCopyCapturePacket(ReadOnlySpan<byte>.Empty, 2, 4, testScratch, true, out var silentBytes) && silentBytes == 8 && testScratch.AsSpan(0, 8).SequenceEqual(new byte[8]) && testScratch[8] == 0x7F),
            ("oversize and truncated capture packets are rejected", !TryCopyCapturePacket(new byte[16], 4, 4, testScratch, false, out _) && !TryCopyCapturePacket(new byte[3], 1, 4, testScratch, false, out _)),
            ("nonempty output directory reports NOT-RUN and preserves files/hashes", outputDirectoryChecks.NonEmptyDirectoryPreserved),
            ("invalid output target reports NOT-RUN without changing its file", outputDirectoryChecks.InvalidTargetPreserved),
            ("enumeration failure reports NOT-RUN and preserves prior files/hashes", outputDirectoryChecks.EnumerationFailurePreserved),
            ("path-resolution error reports NOT-RUN without changing files", outputDirectoryChecks.InvalidPathPreserved),
            ("empty output directory remains usable", outputDirectoryChecks.EmptyDirectoryAccepted),
        };
        var failed = checks.Where(check => !check.passed).ToArray();
        Console.WriteLine(System.Text.Json.JsonSerializer.Serialize(new
        {
            schema = "fx11-windows-qualifier-self-check-v1",
            outcome = failed.Length == 0 ? "PASS" : "FAIL",
            hardwareAccessed = false,
            tool = Program.GetToolIdentity(),
            firmwareIdentity = Program.FirmwareIdentity(),
            checks = checks.Select(check => new { check = check.name, outcome = check.passed ? "PASS" : "FAIL" }),
            failures = failed.Select(check => check.name),
            physicalUsb = "NOT-RUN",
            windowsEndpointEnumeration = "NOT-RUN",
        }, JsonOptions));
        return failed.Length == 0 ? 0 : 3;
    }

    internal static byte[] ToBytes(ReadOnlySpan<short> samples)
    {
        var bytes = new byte[samples.Length * 2];
        for (var index = 0; index < samples.Length; index++)
            BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(index * 2, 2), samples[index]);
        return bytes;
    }

    private static (int Offset, double Correlation, bool Unique) FindAnchor(short[] expected, byte[] capture)
    {
        const int probeFrames = 512;
        var captureFrames = capture.Length / BlockAlign;
        if (captureFrames < probeFrames || expected.Length / Channels < WarmupFrames + probeFrames) return (-1, 0, false);
        var searchEnd = Math.Min(captureFrames - probeFrames, 10 * SampleRate);
        var bestOffset = -1;
        var bestCorrelation = double.NegativeInfinity;
        var secondCorrelation = double.NegativeInfinity;
        for (var offset = 0; offset <= searchEnd; offset++)
        {
            var correlation = 0.0;
            double sumX = 0.0, sumY = 0.0, sumX2 = 0.0, sumY2 = 0.0, sumXY = 0.0;
            for (var frame = 0; frame < probeFrames; frame += 8)
            {
                var x = expected[(WarmupFrames + frame) * Channels];
                var byteIndex = (offset + frame) * BlockAlign;
                var y = BinaryPrimitives.ReadInt16LittleEndian(capture.AsSpan(byteIndex, 2));
                sumX += x; sumY += y; sumX2 += x * (double)x; sumY2 += y * (double)y; sumXY += x * (double)y;
            }
            var count = probeFrames / 8.0;
            var covariance = sumXY - sumX * sumY / count;
            var variance = Math.Sqrt(Math.Max(0.0, (sumX2 - sumX * sumX / count) * (sumY2 - sumY * sumY / count)));
            if (variance > 0) correlation = covariance / variance;
            if (correlation > bestCorrelation)
            {
                secondCorrelation = bestCorrelation;
                bestOffset = offset;
                bestCorrelation = correlation;
            }
            else if (correlation > secondCorrelation)
                secondCorrelation = correlation;
        }
        return (bestOffset, bestCorrelation, bestCorrelation - secondCorrelation >= 0.01);
    }

    private static bool HasNonSilence(short[] samples, int startFrame, int frames)
    {
        if (frames <= 0) return false;
        long energy = 0;
        for (var frame = startFrame; frame < startFrame + frames; frame++)
        {
            var left = samples[frame * Channels];
            var right = samples[frame * Channels + 1];
            energy += (long)left * left + (long)right * right;
        }
        return energy / (double)(frames * Channels) > 100.0;
    }

    private static bool HasNonSilence(byte[] samples, int startFrame, int frames)
    {
        if (frames <= 0 || samples.Length < BlockAlign) return false;
        var available = Math.Min(frames, samples.Length / BlockAlign - startFrame);
        if (available <= 0) return false;
        long energy = 0;
        for (var frame = startFrame; frame < startFrame + available; frame++)
        {
            var left = BinaryPrimitives.ReadInt16LittleEndian(samples.AsSpan(frame * BlockAlign, 2));
            var right = BinaryPrimitives.ReadInt16LittleEndian(samples.AsSpan(frame * BlockAlign + 2, 2));
            energy += (long)left * left + (long)right * right;
        }
        return energy / (double)(available * Channels) > 100.0;
    }

    private static byte[] DropAndPadFrame(byte[] source, int frame)
    {
        var result = new byte[source.Length];
        source.AsSpan(0, frame * BlockAlign).CopyTo(result);
        source.AsSpan((frame + 1) * BlockAlign, source.Length - (frame + 1) * BlockAlign - BlockAlign)
            .CopyTo(result.AsSpan(frame * BlockAlign));
        source.AsSpan(source.Length - BlockAlign).CopyTo(result.AsSpan(source.Length - BlockAlign));
        return result;
    }

    private static byte[] DuplicateAndTrimFrame(byte[] source, int frame)
    {
        var result = new byte[source.Length];
        source.AsSpan(0, (frame + 1) * BlockAlign).CopyTo(result);
        source.AsSpan(frame * BlockAlign, source.Length - (frame + 1) * BlockAlign)
            .CopyTo(result.AsSpan((frame + 1) * BlockAlign));
        return result;
    }

    private static byte[] ChangeSample(byte[] source, int frame, int delta)
    {
        var result = (byte[])source.Clone();
        var value = BinaryPrimitives.ReadInt16LittleEndian(result.AsSpan(frame * BlockAlign, 2));
        BinaryPrimitives.WriteInt16LittleEndian(result.AsSpan(frame * BlockAlign, 2), checked((short)(value + delta)));
        return result;
    }

    private static byte[] SwapChannels(byte[] source)
    {
        var result = new byte[source.Length];
        for (var offset = 0; offset + BlockAlign <= source.Length; offset += BlockAlign)
        {
            source.AsSpan(offset + 2, 2).CopyTo(result.AsSpan(offset, 2));
            source.AsSpan(offset, 2).CopyTo(result.AsSpan(offset + 2, 2));
        }
        return result;
    }

    private static short NextSample(ref uint state)
    {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        return (short)(((int)(state >> 16) - 32768) / 5);
    }

    private static short Quantize(double value)
    {
        if (!double.IsFinite(value)) return 0;
        var clipped = Math.Clamp(value, -1.0, 32767.0 / 32768.0);
        var scaled = clipped * 32768.0;
        var rounded = scaled >= 0 ? Math.Floor(scaled + 0.5) : Math.Ceiling(scaled - 0.5);
        return (short)Math.Clamp((int)rounded, short.MinValue, short.MaxValue);
    }

    private static Verdict Fail(string reason, int allowedErrorCodes = 2) => new("FAIL", -1, 0, 0, 0, 0, 0, allowedErrorCodes, null, reason);
    private static Verdict Inconclusive(string reason, int allowedErrorCodes = 2) => new("INCONCLUSIVE", -1, 0, 0, 0, 0, 0, allowedErrorCodes, null, reason);

    private static PresetSettings Preset(int index) => index switch
    {
        0 => new(-18.0, 4.0, 6.0, 10.0, 180.0, 3.0, 0.85, 0.70),
        1 => new(-22.0, 5.0, 3.0, 35.0, 90.0, 5.0, 1.0, 0.54),
        2 => new(-9.0, 12.0, 2.0, 0.5, 60.0, 0.0, 1.0, 0.65),
        _ => throw new ArgumentOutOfRangeException(nameof(index)),
    };

    private readonly record struct PresetSettings(double ThresholdDb, double Ratio, double KneeDb,
        double AttackMs, double ReleaseMs, double MakeupDb, double Mix, double Output);

    internal readonly record struct HidStatus(byte Preset, bool Bypass, uint Resets, byte Flags);

    private static readonly System.Text.Json.JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = System.Text.Json.JsonNamingPolicy.CamelCase,
    };
}
