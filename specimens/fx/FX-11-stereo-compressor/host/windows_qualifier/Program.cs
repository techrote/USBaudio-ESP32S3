using System.Buffers.Binary;
using System.Runtime.InteropServices;
using System.Reflection;
using System.Text;
using System.Text.Json;
using HidSharp;
using NAudio.CoreAudioApi;
using NAudio.CoreAudioApi.Interfaces;
using NAudio.Wave;

namespace Fx11.WindowsQualifier;

internal static class Program
{
    private const int VendorId = 0x303A;
    private const int ProductId = 0x80FB;
    private const byte CommandReportId = 1;
    private const byte StatusReportId = 2;
    private const int StatusPayloadBytes = 40;
    private const int FeatureReportBytes = 9;
    private const int BufferNotAligned = unchecked((int)0x88890019);
    private static readonly Guid HidInterfaceGuid = new("4D1E55B2-F16F-11CF-88CB-001111000030");
    private static readonly PropertyKey DeviceContainerIdKey = new(new Guid("8C7ED206-3F8A-4827-B3AB-AE9E1FAEFC6C"), 2);
    private static readonly JsonSerializerOptions JsonOptions = new() { WriteIndented = true, PropertyNamingPolicy = JsonNamingPolicy.CamelCase };
    private static int _renderStreamOpened;
    private static int _captureStreamOpened;
    private static string _audioContainerAssociation = "INCONCLUSIVE";
    private static string _hidContainerAssociation = "INCONCLUSIVE";
    private static ExclusiveEventCapture? _activeExclusiveRecorder;

    public static async Task<int> Main(string[] args)
    {
        try
        {
            if (args.Length == 1 && args[0] is "self-check" or "--self-check") return Fx11Reference.RunSelfCheck();
            if (args.Length == 1 && args[0] is "list" or "--list") return ListEndpoints();
            if (args.Length == 0 || args[0] is "help" or "--help" or "-h")
            {
                PrintUsage();
                return 0;
            }
            if (args[0] != "run") throw new ArgumentException("Use run, list, self-check, or help.");
            var options = ParseOptions(args.Skip(1).ToArray());
            Interlocked.Exchange(ref _renderStreamOpened, 0);
            Interlocked.Exchange(ref _captureStreamOpened, 0);
            _audioContainerAssociation = "INCONCLUSIVE";
            _hidContainerAssociation = "INCONCLUSIVE";
            _activeExclusiveRecorder = null;
            try { return await RunAsync(options); }
            catch (OutputDirectoryPreflightException exception) { return WriteOutputDirectoryNotRun(exception); }
            catch (Exception exception) { return WriteRunFailure(options, exception); }
        }
        catch (Exception exception)
        {
            Console.Error.WriteLine(JsonSerializer.Serialize(new
            {
                outcome = "NOT-RUN",
                errorType = exception.GetType().Name,
                reason = Fx11Reference.RedactIdentifiers(exception.Message, args),
                hresult = $"0x{exception.HResult:X8}",
                tool = GetToolIdentity(),
                firmwareIdentity = FirmwareIdentity(),
            }, JsonOptions));
            return 4;
        }
    }

    private static int ListEndpoints()
    {
        if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException("Endpoint listing requires Windows.");
        using var enumerator = new MMDeviceEnumerator();
        var endpoints = new List<object>();
        AddEndpoints(enumerator, DataFlow.Render, endpoints);
        AddEndpoints(enumerator, DataFlow.Capture, endpoints);
        var hids = DeviceList.Local.GetHidDevices(VendorId, ProductId).Select(device => new
        {
            vendorId = $"0x{device.VendorID:X4}",
            productId = $"0x{device.ProductID:X4}",
            product = device.GetProductName(),
            path = device.DevicePath,
            inputReportBytes = device.GetMaxInputReportLength(),
            featureReportBytes = device.GetMaxFeatureReportLength(),
        }).ToArray();
        Console.WriteLine(JsonSerializer.Serialize(new { endpoints, fx11Hid = hids }, JsonOptions));
        return 0;
    }

    private static void AddEndpoints(MMDeviceEnumerator enumerator, DataFlow flow, List<object> results)
    {
        using var devices = enumerator.EnumerateAudioEndPoints(flow, DeviceState.Active);
        foreach (var device in devices)
        {
            try
            {
                using var client = device.CreateAudioClient();
                results.Add(new { flow = flow.ToString(), id = device.ID, name = device.FriendlyName,
                    state = device.State.ToString(), containerId = GetAudioContainerId(device), mixFormat = FormatInfo(client.MixFormat) });
            }
            catch (Exception error)
            {
                results.Add(new { flow = flow.ToString(), id = device.ID, name = device.FriendlyName,
                    state = device.State.ToString(), probeError = error.GetType().Name });
            }
        }
    }

    private static async Task<int> RunAsync(Dictionary<string, string> options)
    {
        var requestedOutputDirectory = Option(options, "outdir") ?? Path.Combine("captures", DateTimeOffset.UtcNow.ToString("yyyyMMdd-HHmmss-fff"));
        var outputDirectory = QualifierSafety.PrepareOutputDirectory(requestedOutputDirectory);
        if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException("WASAPI qualification requires Windows.");
        var renderId = Required(options, "render-id");
        var captureId = Required(options, "capture-id");
        var modeName = (Option(options, "mode") ?? "exclusive").ToLowerInvariant();
        var mode = modeName switch
        {
            "exclusive" => AudioClientShareMode.Exclusive,
            "shared" => AudioClientShareMode.Shared,
            _ => throw new ArgumentException("--mode must be exclusive or shared."),
        };
        var seconds = ParseInt(Option(options, "seconds") ?? "5", 2, 300, "seconds");
        var bufferMs = ParseInt(Option(options, "buffer-ms") ?? "40", 1, 1000, "buffer-ms");
        var requestedPreset = ParseInt(Option(options, "preset") ?? "0", 0, 2, "preset");
        var requestedBypass = ParseBool(Option(options, "bypass") ?? "false", "bypass");
        using var enumerator = new MMDeviceEnumerator();
        using var renderDevice = enumerator.GetDevice(renderId);
        using var captureDevice = enumerator.GetDevice(captureId);
        var renderContainer = GetAudioContainerId(renderDevice);
        var captureContainer = GetAudioContainerId(captureDevice);
        var endpointChecks = CheckEndpoints(renderDevice, captureDevice, renderId, captureId, renderContainer, captureContainer);
        var audioAssociation = CompareContainers(renderContainer, captureContainer);
        _audioContainerAssociation = audioAssociation;
        if (endpointChecks.Outcome != "PASS" || audioAssociation == "FAIL")
            return WriteNotRun(outputDirectory, "Selected MMDevice IDs or flows are invalid, or the selected render and capture endpoints have different PnP containers.",
                endpointChecks, audioAssociation, renderId, captureId, Option(options, "hid-path"));

        var waveFormat = new WaveFormat(Fx11Reference.SampleRate, 16, Fx11Reference.Channels);
        var formatSupport = ProbeFormat(renderDevice, captureDevice, mode, waveFormat);
        if (mode == AudioClientShareMode.Exclusive && (!formatSupport.RenderExact || !formatSupport.CaptureExact))
            return WriteNotRun(outputDirectory, "One or both selected endpoints do not report exact exclusive PCM16 stereo/48 kHz support.",
                endpointChecks, audioAssociation, renderId, captureId, Option(options, "hid-path"), formatSupport);

        var control = await TryArmControls(Option(options, "hid-path"), requestedPreset, requestedBypass, renderContainer, captureContainer);
        _hidContainerAssociation = control.ContainerAssociation;
        var controlKnown = (control.Outcome is "PASS" or "FAIL") && control.Preset.HasValue && control.Bypass.HasValue;
        var sourceSamples = Fx11Reference.BuildSignal(seconds);
        var sourceBytes = Fx11Reference.ToBytes(sourceSamples);
        var activeFrames = checked(seconds * Fx11Reference.SampleRate);
        var candidates = controlKnown
            ? new[] { (control.Preset!.Value, control.Bypass!.Value) }
            : new[] { (0, false), (1, false), (2, false), (0, true) };
        var expectedByCandidate = candidates.ToDictionary(
            candidate => CandidateName(candidate.Item1, candidate.Item2),
            candidate => Fx11Reference.RenderReference(sourceSamples, candidate.Item1, candidate.Item2));

        var captureSink = new CaptureSink(checked(sourceBytes.Length + 4 * 48_000 * Fx11Reference.BlockAlign));
        var sourceProvider = new PcmProvider(waveFormat, sourceBytes);
        Exception? recordingError = null;
        var stopped = new TaskCompletionSource<Exception?>(TaskCreationOptions.RunContinuationsAsynchronously);
        var captureClientFormat = waveFormat;
        var renderFormat = waveFormat;
        using var player = new WasapiPlayerBuilder()
            .WithDevice(renderDevice)
            .WithLatency(bufferMs)
            .WithMmcssThreadPriority("Pro Audio")
            .ApplyShareMode(mode)
            .Build();
        player.Init(sourceProvider);
        renderFormat = player.OutputWaveFormat;
        var exactFormat = IsExactPcm16Stereo48k(renderFormat) && Fx11Reference.HasExactFormat(
            captureClientFormat.SampleRate, captureClientFormat.Channels, captureClientFormat.BitsPerSample,
            captureClientFormat.BlockAlign, captureClientFormat.Encoding == WaveFormatEncoding.Pcm);

        var recorderBuilder = new WasapiRecorderBuilder()
            .WithDevice(captureDevice)
            .WithFormat(waveFormat)
            .WithBufferLength(bufferMs)
            .WithMmcssThreadPriority("Pro Audio");
        if (mode == AudioClientShareMode.Shared) recorderBuilder.WithSharedMode();
        using var sharedRecorder = mode == AudioClientShareMode.Shared ? recorderBuilder.Build() : null;
        using var exclusiveRecorder = mode == AudioClientShareMode.Exclusive
            ? new ExclusiveEventCapture(captureDevice.ID, waveFormat, bufferMs)
            : null;
        _activeExclusiveRecorder = exclusiveRecorder;
        captureClientFormat = sharedRecorder?.WaveFormat ?? exclusiveRecorder!.WaveFormat;
        exactFormat = IsExactPcm16Stereo48k(renderFormat) && IsExactPcm16Stereo48k(captureClientFormat);

        void OnCaptureData(ReadOnlySpan<byte> data, AudioClientBufferFlags flags, long devicePosition, long qpcPosition) =>
            captureSink.Append(data, flags, devicePosition, qpcPosition, captureClientFormat.BlockAlign);
        if (sharedRecorder is not null)
        {
            sharedRecorder.DataAvailable += OnCaptureData;
            sharedRecorder.RecordingStopped += (_, eventArgs) => stopped.TrySetResult(eventArgs.Exception);
        }
        if (exclusiveRecorder is not null)
        {
            exclusiveRecorder.DataAvailable += OnCaptureData;
            exclusiveRecorder.RecordingStopped += error => stopped.TrySetResult(error);
        }

        var startedUtc = DateTimeOffset.UtcNow;
        try
        {
            if (sharedRecorder is not null) { sharedRecorder.StartRecording(); Interlocked.Exchange(ref _captureStreamOpened, 1); }
            if (exclusiveRecorder is not null) { exclusiveRecorder.StartRecording(); Interlocked.Exchange(ref _captureStreamOpened, 1); }
            await Task.Delay(150);
            player.Play();
            Interlocked.Exchange(ref _renderStreamOpened, 1);
            // Source contains a 500 ms zero pre-roll, the requested active interval,
            // and 500 ms trailing silence so Stop cannot flush compared frames.
            await Task.Delay(TimeSpan.FromSeconds(seconds + 1.0 + Math.Max(0.10, bufferMs / 1000.0)));
            player.Stop();
            var drainMs = Math.Max(100, bufferMs);
            await Task.Delay(drainMs);
            if (sharedRecorder is not null) sharedRecorder.StopRecording();
            if (exclusiveRecorder is not null) exclusiveRecorder.StopRecording();
            try { recordingError = await stopped.Task.WaitAsync(TimeSpan.FromSeconds(5)); }
            catch (TimeoutException exception) { recordingError = exception; }
            await Task.Delay(100);
        }
        catch (Exception exception)
        {
            recordingError = exception;
            try { player.Stop(); } catch { }
            try { sharedRecorder?.StopRecording(); } catch { }
            try { exclusiveRecorder?.StopRecording(); } catch { }
        }

        var captureBytes = captureSink.Bytes;
        var frames = captureBytes.Length / Math.Max(1, captureClientFormat.BlockAlign);
        var candidateResults = new List<object>();
        var verdicts = new List<(string name, Fx11Reference.Verdict verdict)>();
        if (mode == AudioClientShareMode.Exclusive)
        {
            foreach (var pair in expectedByCandidate)
            {
                var preset = candidates.First(candidate => CandidateName(candidate.Item1, candidate.Item2) == pair.Key);
                var tolerance = preset.Item2 ? 0 : 2;
                var verdict = Fx11Reference.Compare(pair.Value, captureBytes, activeFrames, exactFormat, true, tolerance);
                verdicts.Add((pair.Key, verdict));
                candidateResults.Add(new { state = pair.Key, verdict = verdict.ToObject() });
            }
        }
        var passingCandidates = verdicts.Where(item => item.verdict.State == "PASS").ToArray();
        var matchingCandidate = passingCandidates.FirstOrDefault();
        var audioOracleOutcome = mode == AudioClientShareMode.Shared ? "INCONCLUSIVE" :
            passingCandidates.Length == 0 ? "FAIL" : !controlKnown && passingCandidates.Length > 1 ? "INCONCLUSIVE" : "PASS";
        var physicalContainerAssociation = audioAssociation;
        var controlOutcome = control.Outcome;
        var physicalUsbDisposition = Fx11Reference.PhysicalUsbDisposition(
            Volatile.Read(ref _renderStreamOpened) != 0,
            Volatile.Read(ref _captureStreamOpened) != 0,
            audioAssociation, control.ContainerAssociation);
        var mmcssManaged = exclusiveRecorder is null ||
            exclusiveRecorder.MmcssRegistration == "PASS" && exclusiveRecorder.MmcssRevert == "PASS";
        var overall = CombineOutcomes(audioOracleOutcome, controlOutcome, physicalContainerAssociation,
            control.ContainerAssociation,
            recordingError is not null, !exactFormat && mode == AudioClientShareMode.Exclusive,
            exclusiveRecorder?.EventWaitTimeouts ?? 0,
            captureSink.HasPositionDiscontinuity,
            sourceProvider.BytesReturned != sourceBytes.Length,
            (exclusiveRecorder?.GetBufferErrors ?? 0) > 0,
            (exclusiveRecorder?.PacketBoundsErrors ?? 0) > 0,
            (exclusiveRecorder?.HostServiceDeadlineMisses ?? 0) > 0,
            mmcssManaged);

        var sourcePath = Path.Combine(outputDirectory, "playback-source.pcm16le.raw");
        var capturePath = Path.Combine(outputDirectory, "recording-capture.raw");
        var blocksPath = Path.Combine(outputDirectory, "capture-blocks.json");
        var receiptPath = Path.Combine(outputDirectory, "result.json");
        await File.WriteAllBytesAsync(sourcePath, sourceBytes);
        var expectedArtifacts = new List<object>();
        foreach (var pair in expectedByCandidate)
        {
            var candidatePath = Path.Combine(outputDirectory, $"expected-{pair.Key}.pcm16le.raw");
            await File.WriteAllBytesAsync(candidatePath, Fx11Reference.ToBytes(pair.Value));
            expectedArtifacts.Add(new { state = pair.Key, file = Path.GetFileName(candidatePath), sha256 = Hash(candidatePath) });
        }
        await File.WriteAllBytesAsync(capturePath, captureBytes);
        await File.WriteAllTextAsync(blocksPath, JsonSerializer.Serialize(new
        {
            schema = "fx11-windows-capture-blocks-v1",
            format = FormatInfo(captureClientFormat),
            blocks = captureSink.Blocks,
        }, JsonOptions));

        var receipt = new
        {
            schema = "fx11-windows-host-qualification-v1",
            outcome = overall,
            startedUtc,
            tool = GetToolIdentity(),
            firmwareIdentity = FirmwareIdentity(),
            host = new { os = Environment.OSVersion.VersionString, runtime = Environment.Version.ToString() },
            scope = "Windows WASAPI host observation for FX-11; this is not proof of USB bus timing or target callback capacity.",
            endpoints = new
            {
                render = EndpointReceipt(renderDevice, DataFlow.Render, GetAudioContainerId(renderDevice), Option(options, "hid-path")),
                capture = EndpointReceipt(captureDevice, DataFlow.Capture, GetAudioContainerId(captureDevice), Option(options, "hid-path")),
                explicitSelection = true,
                audioContainerAssociation = physicalContainerAssociation,
            },
            mode = modeName,
            sharedModeDisclosure = mode == AudioClientShareMode.Shared
                ? "Shared-mode results are diagnostic. Windows Audio Engine mixing, resampling, and signal processing may change samples; strict exactness is INCONCLUSIVE by definition."
                : null,
            requested = new { sampleRate = Fx11Reference.SampleRate, channels = Fx11Reference.Channels,
                bitsPerSample = 16, encoding = "PCM", durationSeconds = seconds, bufferMs, preset = requestedPreset, bypass = requestedBypass },
            negotiated = new { render = FormatInfo(renderFormat), capture = FormatInfo(captureClientFormat), exactFormat },
            formatSupport,
            control = new
            {
                outcome = controlOutcome,
                selection = control.HidSelection,
                requestedPreset,
                requestedBypass,
                baseline = control.Baseline,
                afterPreset = control.AfterPreset,
                afterBypass = control.AfterBypass,
                afterReset = control.AfterReset,
                confirmedPreset = control.Preset,
                confirmedBypass = control.Bypass,
                association = control.ContainerAssociation,
                reason = control.Reason,
                evidence = "FX-11 status payload has no sequence counter; freshness requires requested state plus a forward reset-counter delta after each valid feature command.",
            },
            checks = new
            {
                endpointSelection = endpointChecks.Outcome,
                renderCaptureContainer = physicalContainerAssociation,
                exactPcm16Stereo48k = exactFormat ? "PASS" : "FAIL",
                exclusiveStrictOracle = mode == AudioClientShareMode.Exclusive ? audioOracleOutcome : "INCONCLUSIVE",
                controlFreshness = controlOutcome,
                fx11VidPidAssociation = control.ContainerAssociation,
                captureContinuity = captureSink.HasPositionDiscontinuity ? "FAIL" : "PASS",
                eventWaitTimeouts = exclusiveRecorder?.EventWaitTimeouts ?? 0,
                exclusiveGetBufferErrors = exclusiveRecorder?.GetBufferErrors ?? 0,
                exclusiveHostServiceDeadlineMisses = exclusiveRecorder?.HostServiceDeadlineMisses ?? 0,
                exclusiveCaptureMmcssRegistration = exclusiveRecorder?.MmcssRegistration ?? "NOT-APPLICABLE",
                exclusiveCaptureMmcssRevert = exclusiveRecorder?.MmcssRevert ?? "NOT-APPLICABLE",
                exclusiveCaptureMmcssError = exclusiveRecorder?.MmcssError,
                exclusiveCaptureBufferFrames = exclusiveRecorder?.BufferFrames,
                exclusiveCaptureScratchBytes = exclusiveRecorder?.ScratchBytes,
                exclusiveCapturePackets = exclusiveRecorder?.PacketCount ?? 0,
                exclusiveCaptureMaximumPacketFrames = exclusiveRecorder?.MaximumPacketFrames ?? 0,
                exclusiveCapturePacketBoundsErrors = exclusiveRecorder?.PacketBoundsErrors ?? 0,
                recording = recordingError is null ? "PASS" : "FAIL",
            },
            render = new { requestedFrames = sourceBytes.Length / Fx11Reference.BlockAlign,
                providerBytesReturned = sourceProvider.BytesReturned,
                completeSourceSubmitted = sourceProvider.BytesReturned == sourceBytes.Length,
                sessionVolume = PlayerVolume(player) },
            capture = new
            {
                frames,
                rawBytes = captureBytes.Length,
                unalignedBytes = captureBytes.Length % Math.Max(1, captureClientFormat.BlockAlign),
                devicePositionGaps = captureSink.Gaps,
                devicePositionOverlaps = captureSink.Overlaps,
                dataDiscontinuityFlagBlocks = captureSink.DiscontinuityFlags,
                timestampErrorFlagBlocks = captureSink.TimestampErrorFlags,
                silentFlagBlocks = captureSink.SilentFlags,
                exclusiveBufferFrames = exclusiveRecorder?.BufferFrames,
                exclusiveScratchBytes = exclusiveRecorder?.ScratchBytes,
                exclusivePacketCount = exclusiveRecorder?.PacketCount ?? 0,
                maximumPacketFrames = exclusiveRecorder?.MaximumPacketFrames ?? 0,
                packetBoundsErrors = exclusiveRecorder?.PacketBoundsErrors ?? 0,
                generatedReferences = expectedByCandidate.Keys.ToArray(),
                comparisonPerformed = mode == AudioClientShareMode.Exclusive,
                candidateOracles = candidateResults,
                selectedReference = matchingCandidate.name,
            },
            recordingError = recordingError is null ? null : new
            {
                type = recordingError.GetType().Name,
                hresult = $"0x{recordingError.HResult:X8}",
                message = Fx11Reference.RedactIdentifiers(recordingError.Message, renderId, captureId, Option(options, "hid-path")),
            },
            artifacts = new
            {
                playbackSource = Path.GetFileName(sourcePath),
                recordingCapture = Path.GetFileName(capturePath),
                captureBlocks = Path.GetFileName(blocksPath),
                playbackSourceSha256 = Hash(sourcePath),
                expectedReferences = expectedArtifacts,
                recordingCaptureSha256 = Hash(capturePath),
                captureBlocksSha256 = Hash(blocksPath),
            },
            physicalGates = new
            {
                firmwareFlash = "NOT-RUN",
                endpointStreaming = StreamingDisposition(),
                physicalUsbReproduction = physicalUsbDisposition,
                physicalUsbScope = physicalUsbDisposition == "HOST-OBSERVED"
                    ? "FX-11 VID/PID HID, render, and capture shared a PnP container and both WASAPI streams opened in this run; this does not establish USB bus timing or reliability."
                    : "This invocation did not establish a complete, same-container FX-11 render/capture stream; see endpoint and control association fields.",
                targetCpuAndDeadline = "NOT-RUN",
            },
        };
        await File.WriteAllTextAsync(receiptPath, JsonSerializer.Serialize(receipt, JsonOptions));
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            outcome = overall,
            mode = modeName,
            explicitRender = renderDevice.FriendlyName,
            explicitCapture = captureDevice.FriendlyName,
            physicalContainerAssociation,
            exactFormat,
            oracle = audioOracleOutcome,
            matchedReference = matchingCandidate.name,
            controls = controlOutcome,
            capturedFrames = frames,
            capturePath,
            receiptPath,
        }, JsonOptions));
        return ExitCode(overall);
    }

    private static async Task<ControlResult> TryArmControls(string? selectedPath, int preset, bool bypass,
        Guid? renderContainer, Guid? captureContainer)
    {
        if (string.IsNullOrWhiteSpace(selectedPath))
            return ControlResult.Inconclusive("No --hid-path was supplied; audio evidence will be retained, but the device preset is not confirmed.");
        if (CompareContainers(renderContainer, captureContainer) != "PASS")
            return ControlResult.Inconclusive("Render and capture endpoint container association is unresolved; HID commands were not sent.");

        var hidAssociation = "INCONCLUSIVE";
        object? selection = new { hidPathToken = Fx11Reference.IdentifierToken(selectedPath) };
        try
        {
            var device = DeviceList.Local.GetHidDevices(VendorId, ProductId)
                .SingleOrDefault(candidate => string.Equals(candidate.DevicePath, selectedPath, StringComparison.OrdinalIgnoreCase));
            if (device is null) return ControlResult.Inconclusive("The selected HID path does not identify an active FX-11 interface.");
            var hidContainer = GetHidContainerId(device.DevicePath);
            var renderAssociation = CompareContainers(renderContainer, hidContainer);
            var captureAssociation = CompareContainers(captureContainer, hidContainer);
            hidAssociation = renderAssociation == "FAIL" || captureAssociation == "FAIL" ? "FAIL" :
                renderAssociation == "PASS" && captureAssociation == "PASS" ? "PASS" : "INCONCLUSIVE";
            selection = new
            {
                hidPathToken = Fx11Reference.IdentifierToken(device.DevicePath),
                vendorId = $"0x{device.VendorID:X4}",
                productId = $"0x{device.ProductID:X4}",
                pnpContainerToken = ContainerToken(hidContainer),
            };
            if (hidAssociation != "PASS")
                return ControlResult.Inconclusive("The selected FX-11 HID interface did not prove a shared render/capture PnP container; commands were not sent.",
                    selection, hidAssociation);
            if (device.GetMaxInputReportLength() < StatusPayloadBytes + 1 || device.GetMaxFeatureReportLength() < FeatureReportBytes)
                return ControlResult.Inconclusive("The selected HID interface does not advertise the expected report sizes.",
                    new { selection, inputReportBytes = device.GetMaxInputReportLength(), featureReportBytes = device.GetMaxFeatureReportLength() }, hidAssociation);
            if (!device.TryOpen(out var stream) || stream is null)
                return ControlResult.Inconclusive("The selected HID interface could not be opened.", selection, hidAssociation);

            using (stream)
            {
                stream.ReadTimeout = 1500;
                stream.WriteTimeout = 1500;
                var baseline = ReadStatus(stream, TimeSpan.FromSeconds(2));
                var afterPreset = await SendAndWait(stream, baseline, 1, (byte)preset, preset, false);
                if (afterPreset.State != "PASS")
                    return new ControlResult(afterPreset.State, selection, baseline, afterPreset.Status, null, null,
                        afterPreset.Status.Preset, afterPreset.Status.Bypass, hidAssociation, afterPreset.Reason);
                var afterBypass = await SendAndWait(stream, afterPreset.Status, 2, (byte)(bypass ? 1 : 0), preset, bypass);
                if (afterBypass.State != "PASS")
                    return new ControlResult(afterBypass.State, selection, baseline, afterPreset.Status, afterBypass.Status, null,
                        afterBypass.Status.Preset, afterBypass.Status.Bypass, hidAssociation, afterBypass.Reason);
                var afterReset = await SendAndWait(stream, afterBypass.Status, 3, 0, preset, bypass);
                if (afterReset.State != "PASS")
                    return new ControlResult(afterReset.State, selection, baseline, afterPreset.Status, afterBypass.Status, afterReset.Status,
                        afterReset.Status.Preset, afterReset.Status.Bypass, hidAssociation, afterReset.Reason);
                return new ControlResult("PASS", selection, baseline, afterPreset.Status, afterBypass.Status, afterReset.Status,
                    preset, bypass, hidAssociation, null);
            }
        }
        catch (Exception exception)
        {
            return ControlResult.Inconclusive($"HID status or command exchange was unavailable ({exception.GetType().Name}); audio capture will still run.", selection, hidAssociation);
        }
    }

    private static async Task<HidAcknowledgement> SendAndWait(HidStream stream,
        Fx11Reference.HidStatus baseline, byte command, byte value, int expectedPreset, bool expectedBypass)
    {
        var report = new byte[FeatureReportBytes];
        report[0] = CommandReportId;
        report[1] = command;
        report[2] = value;
        stream.SetFeature(report);
        var deadline = DateTime.UtcNow + TimeSpan.FromSeconds(3);
        while (DateTime.UtcNow < deadline)
        {
            Fx11Reference.HidStatus candidate;
            try { candidate = ReadStatus(stream, deadline - DateTime.UtcNow); }
            catch (Exception exception) when (exception is TimeoutException or IOException)
            {
                continue;
            }
            var freshness = Fx11Reference.ControlFreshness(baseline, candidate, expectedPreset, expectedBypass);
            if (freshness != "INCONCLUSIVE")
                return new HidAcknowledgement(candidate, freshness,
                    freshness == "FAIL" ? "Fresh reset counter advanced, but status did not match the requested preset/bypass." : null);
        }
        throw new TimeoutException("No fresh FX-11 status with an advanced reset counter followed the HID command.");
    }

    private static Fx11Reference.HidStatus ReadStatus(HidStream stream, TimeSpan timeout)
    {
        var previous = stream.ReadTimeout;
        stream.ReadTimeout = Math.Max(1, (int)Math.Ceiling(timeout.TotalMilliseconds));
        try
        {
            var report = stream.Read();
            if (!Fx11Reference.TryParseHidStatus(report, out var status))
                throw new IOException("HID input report did not match FX-11 status report ID 2, version 1, and 40-byte payload.");
            return status;
        }
        finally { stream.ReadTimeout = previous; }
    }

    private static EndpointCheck CheckEndpoints(MMDevice render, MMDevice capture,
        string expectedRenderId, string expectedCaptureId, Guid? renderContainer, Guid? captureContainer)
    {
        var renderOk = Fx11Reference.IsEndpointEligible(render.ID, expectedRenderId,
            render.State == DeviceState.Active, render.DataFlow.ToString(), DataFlow.Render.ToString());
        var captureOk = Fx11Reference.IsEndpointEligible(capture.ID, expectedCaptureId,
            capture.State == DeviceState.Active, capture.DataFlow.ToString(), DataFlow.Capture.ToString());
        return new EndpointCheck(renderOk && captureOk ? "PASS" : "FAIL", renderOk, captureOk,
            render.ID, render.FriendlyName, render.State.ToString(), render.DataFlow.ToString(), renderContainer,
            capture.ID, capture.FriendlyName, capture.State.ToString(), capture.DataFlow.ToString(), captureContainer);
    }

    private static FormatSupport ProbeFormat(MMDevice render, MMDevice capture, AudioClientShareMode mode, WaveFormat format)
    {
        using var renderClient = render.CreateAudioClient();
        using var captureClient = capture.CreateAudioClient();
        return new FormatSupport(
            renderClient.IsFormatSupported(mode, format, out var renderClosest),
            captureClient.IsFormatSupported(mode, format, out var captureClosest),
            FormatInfo(renderClient.MixFormat), FormatInfo(captureClient.MixFormat),
            renderClosest is null ? null : FormatInfo(renderClosest),
            captureClosest is null ? null : FormatInfo(captureClosest));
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

    private static object EndpointReceipt(MMDevice device, DataFlow expectedFlow, Guid? container, string? hidPath) => new
    {
        idToken = Fx11Reference.IdentifierToken(device.ID),
        friendlyName = Fx11Reference.RedactIdentifiers(device.FriendlyName, device.ID, container?.ToString(), hidPath),
        state = device.State.ToString(),
        dataFlow = device.DataFlow.ToString(),
        expectedFlow = expectedFlow.ToString(),
        pnpContainerToken = ContainerToken(container),
    };

    private static object PlayerVolume(WasapiPlayer player)
    {
        try { return new { state = "AVAILABLE", scalar = player.Volume, muted = player.IsMuted }; }
        catch (Exception error) { return new { state = "UNAVAILABLE", errorType = error.GetType().Name }; }
    }

    private static bool IsExactPcm16Stereo48k(WaveFormat format) => Fx11Reference.HasExactFormat(
        format.SampleRate, format.Channels, format.BitsPerSample, format.BlockAlign, format.Encoding == WaveFormatEncoding.Pcm);

    private static string CompareContainers(Guid? left, Guid? right) => Fx11Reference.CompareContainers(left, right);

    private static string? ContainerToken(Guid? container) => container.HasValue
        ? Fx11Reference.IdentifierToken(container.Value.ToString("D")) : null;

    private static string? TokenIfPresent(string? value) => string.IsNullOrWhiteSpace(value)
        ? null : Fx11Reference.IdentifierToken(value);

    private static string StreamingDisposition()
    {
        var render = Volatile.Read(ref _renderStreamOpened) != 0;
        var capture = Volatile.Read(ref _captureStreamOpened) != 0;
        return render && capture ? "HOST-OBSERVED" : render || capture ? "PARTIAL-HOST-OBSERVED" : "NOT-RUN";
    }

    private static string ExclusiveMmcssStatus(Dictionary<string, string> options, bool registration) =>
        (Option(options, "mode") ?? "exclusive").Equals("exclusive", StringComparison.OrdinalIgnoreCase)
            ? registration ? _activeExclusiveRecorder?.MmcssRegistration ?? "NOT-RUN" : _activeExclusiveRecorder?.MmcssRevert ?? "NOT-RUN"
            : "NOT-APPLICABLE";

    private static Guid? GetAudioContainerId(MMDevice device)
    {
        try
        {
            var properties = device.Properties;
            return properties.TryGetValue<Guid>(DeviceContainerIdKey, out var value) ? value : null;
        }
        catch { return null; }
    }

    private static Guid? GetHidContainerId(string devicePath)
    {
        var interfaceGuid = HidInterfaceGuid;
        var set = SetupDiGetClassDevsW(ref interfaceGuid, null, IntPtr.Zero, 0x2 | 0x10);
        if (set == new IntPtr(-1)) return null;
        try
        {
            for (uint index = 0; ; index++)
            {
                var interfaceData = new SpDeviceInterfaceData { Size = (uint)Marshal.SizeOf<SpDeviceInterfaceData>() };
                if (!SetupDiEnumDeviceInterfaces(set, IntPtr.Zero, ref interfaceGuid, index, ref interfaceData))
                {
                    if (Marshal.GetLastWin32Error() == 259) break;
                    return null;
                }
                var deviceInfo = new SpDevInfoData { Size = (uint)Marshal.SizeOf<SpDevInfoData>() };
                _ = SetupDiGetDeviceInterfaceDetailW(set, ref interfaceData, IntPtr.Zero, 0, out var required, ref deviceInfo);
                if (required == 0) continue;
                var detail = Marshal.AllocHGlobal(checked((int)required));
                try
                {
                    Marshal.WriteInt32(detail, IntPtr.Size == 8 ? 8 : 6);
                    deviceInfo = new SpDevInfoData { Size = (uint)Marshal.SizeOf<SpDevInfoData>() };
                    if (!SetupDiGetDeviceInterfaceDetailW(set, ref interfaceData, detail, required, out _, ref deviceInfo)) continue;
                    var path = Marshal.PtrToStringUni(IntPtr.Add(detail, 4));
                    if (!string.Equals(path, devicePath, StringComparison.OrdinalIgnoreCase)) continue;
                    var instance = new StringBuilder(512);
                    if (!SetupDiGetDeviceInstanceIdW(set, ref deviceInfo, instance, instance.Capacity, out _)) return null;
                    if (CM_Locate_DevNodeW(out var devNode, instance.ToString(), 0) != 0) return null;
                    var key = new DevPropKey(new Guid("8C7ED206-3F8A-4827-B3AB-AE9E1FAEFC6C"), 2);
                    uint propertySize = 0;
                    var result = CM_Get_DevNode_PropertyW(devNode, ref key, out _, IntPtr.Zero, ref propertySize, 0);
                    if (result != 0x1A || propertySize != 16) return null;
                    var value = Marshal.AllocHGlobal(16);
                    try
                    {
                        var guidSize = (uint)16;
                        if (CM_Get_DevNode_PropertyW(devNode, ref key, out var propertyType, value, ref guidSize, 0) != 0 || propertyType != 0x0D || guidSize != 16) return null;
                        var bytes = new byte[16];
                        Marshal.Copy(value, bytes, 0, bytes.Length);
                        return new Guid(bytes);
                    }
                    finally { Marshal.FreeHGlobal(value); }
                }
                finally { Marshal.FreeHGlobal(detail); }
            }
        }
        finally { _ = SetupDiDestroyDeviceInfoList(set); }
        return null;
    }

    private static int WriteNotRun(string directory, string reason, EndpointCheck endpointChecks,
        string association, string renderId, string captureId, string? hidPath = null, FormatSupport? support = null)
    {
        var receipt = new
        {
            schema = "fx11-windows-host-qualification-v1",
            outcome = "NOT-RUN",
            reason,
            tool = GetToolIdentity(),
            firmwareIdentity = FirmwareIdentity(),
            endpoints = new
            {
                requestedRenderIdToken = Fx11Reference.IdentifierToken(renderId),
                requestedCaptureIdToken = Fx11Reference.IdentifierToken(captureId),
                requestedHidPathToken = TokenIfPresent(hidPath),
                selectedRender = new { idToken = Fx11Reference.IdentifierToken(endpointChecks.RenderId), friendlyName = Fx11Reference.RedactIdentifiers(endpointChecks.RenderName, renderId, captureId, endpointChecks.RenderContainer?.ToString(), endpointChecks.CaptureContainer?.ToString(), hidPath),
                    state = endpointChecks.RenderState, dataFlow = endpointChecks.RenderFlow, pnpContainerToken = ContainerToken(endpointChecks.RenderContainer) },
                selectedCapture = new { idToken = Fx11Reference.IdentifierToken(endpointChecks.CaptureId), friendlyName = Fx11Reference.RedactIdentifiers(endpointChecks.CaptureName, renderId, captureId, endpointChecks.RenderContainer?.ToString(), endpointChecks.CaptureContainer?.ToString(), hidPath),
                    state = endpointChecks.CaptureState, dataFlow = endpointChecks.CaptureFlow, pnpContainerToken = ContainerToken(endpointChecks.CaptureContainer) },
                endpointSelection = new { endpointChecks.Outcome, endpointChecks.RenderEligible, endpointChecks.CaptureEligible },
                renderCaptureContainerAssociation = association,
            },
            formatSupport = support,
            physicalGates = new { endpointStreaming = "NOT-RUN", physicalUsbReproduction = "NOT-RUN", firmwareFlash = "NOT-RUN", targetCpuAndDeadline = "NOT-RUN" },
        };
        var path = Path.Combine(directory, "result.json");
        File.WriteAllText(path, JsonSerializer.Serialize(receipt, JsonOptions));
        Console.WriteLine(JsonSerializer.Serialize(receipt, JsonOptions));
        return 4;
    }

    private static int WriteOutputDirectoryNotRun(OutputDirectoryPreflightException exception)
    {
        var receipt = new
        {
            schema = "fx11-windows-host-qualification-v1",
            outcome = "NOT-RUN",
            reason = exception.Message,
            preflightErrorType = exception.FailureType,
            outputDirectoryToken = TokenIfPresent(exception.DirectoryPath),
            artifacts = "NOT-WRITTEN",
            tool = GetToolIdentity(),
            firmwareIdentity = FirmwareIdentity(),
            physicalGates = new
            {
                endpointStreaming = "NOT-RUN",
                physicalUsbReproduction = "NOT-RUN",
                firmwareFlash = "NOT-RUN",
                targetCpuAndDeadline = "NOT-RUN",
            },
        };
        Console.WriteLine(JsonSerializer.Serialize(receipt, JsonOptions));
        return 4;
    }

    private static int WriteRunFailure(Dictionary<string, string> options, Exception exception)
    {
        try
        {
            var directory = Path.GetFullPath(Option(options, "outdir") ?? Path.Combine("captures", DateTimeOffset.UtcNow.ToString("yyyyMMdd-HHmmss-fff")));
            Directory.CreateDirectory(directory);
            var outcome = StreamingDisposition() == "NOT-RUN" ? "NOT-RUN" : "FAIL";
            var receipt = new
            {
                schema = "fx11-windows-host-qualification-v1",
                outcome,
                reason = Fx11Reference.RedactIdentifiers(exception.Message,
                    Option(options, "render-id"), Option(options, "capture-id"), Option(options, "hid-path")),
                errorType = exception.GetType().Name,
                hresult = $"0x{exception.HResult:X8}",
                tool = GetToolIdentity(),
                firmwareIdentity = FirmwareIdentity(),
                explicitEndpoints = new
                {
                    renderIdToken = TokenIfPresent(Option(options, "render-id")),
                    captureIdToken = TokenIfPresent(Option(options, "capture-id")),
                    hidPathToken = TokenIfPresent(Option(options, "hid-path")),
                },
                physicalGates = new
                {
                    endpointStreaming = StreamingDisposition(),
                    exclusiveCaptureMmcssRegistration = ExclusiveMmcssStatus(options, true),
                    exclusiveCaptureMmcssRevert = ExclusiveMmcssStatus(options, false),
                    exclusiveCaptureMmcssError = _activeExclusiveRecorder?.MmcssError,
                    physicalUsbReproduction = Fx11Reference.PhysicalUsbDisposition(
                        Volatile.Read(ref _renderStreamOpened) != 0, Volatile.Read(ref _captureStreamOpened) != 0,
                        _audioContainerAssociation, _hidContainerAssociation),
                    firmwareFlash = "NOT-RUN",
                    targetCpuAndDeadline = "NOT-RUN",
                },
            };
            var path = Path.Combine(directory, File.Exists(Path.Combine(directory, "result.json"))
                ? $"not-run-{DateTimeOffset.UtcNow:yyyyMMdd-HHmmss-fff}.json" : "result.json");
            File.WriteAllText(path, JsonSerializer.Serialize(receipt, JsonOptions));
            Console.WriteLine(JsonSerializer.Serialize(receipt, JsonOptions));
            return ExitCode(outcome);
        }
        catch
        {
            var outcome = StreamingDisposition() == "NOT-RUN" ? "NOT-RUN" : "FAIL";
            Console.Error.WriteLine(JsonSerializer.Serialize(new
            {
                outcome,
                reason = Fx11Reference.RedactIdentifiers(exception.Message,
                    Option(options, "render-id"), Option(options, "capture-id"), Option(options, "hid-path")),
                tool = GetToolIdentity(),
                firmwareIdentity = FirmwareIdentity(),
                endpointStreaming = StreamingDisposition(),
                physicalUsbReproduction = Fx11Reference.PhysicalUsbDisposition(
                    Volatile.Read(ref _renderStreamOpened) != 0, Volatile.Read(ref _captureStreamOpened) != 0,
                    _audioContainerAssociation, _hidContainerAssociation),
            }, JsonOptions));
            return ExitCode(outcome);
        }
    }

    private static string CombineOutcomes(string audio, string control, string association, string hidAssociation, bool recordingError,
        bool formatFailure, long eventTimeouts, bool discontinuity, bool incompleteRender,
        bool getBufferError, bool packetBoundsError, bool serviceDeadlineMiss, bool mmcssManaged)
    {
        if (recordingError || formatFailure || discontinuity || incompleteRender || getBufferError || packetBoundsError || serviceDeadlineMiss ||
            audio == "FAIL" || control == "FAIL" || association == "FAIL" || hidAssociation == "FAIL") return "FAIL";
        if (audio != "PASS" || control != "PASS" || association != "PASS" || hidAssociation != "PASS" || eventTimeouts > 0 || !mmcssManaged) return "INCONCLUSIVE";
        return "PASS";
    }

    private static string CandidateName(int preset, bool bypass) => bypass ? "hard-bypass" : $"preset-{preset}";
    private static string Hash(string path) => Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(path))).ToLowerInvariant();
    internal static object GetToolIdentity()
    {
        var assembly = Assembly.GetEntryAssembly();
        var assemblyPath = assembly?.Location;
        return new
        {
            name = "FX-11 Windows Qualifier",
            version = assembly?.GetName().Version?.ToString() ?? "UNAVAILABLE",
            binarySha256 = !string.IsNullOrWhiteSpace(assemblyPath) && File.Exists(assemblyPath) ? Hash(assemblyPath) : "UNAVAILABLE",
        };
    }

    internal static object FirmwareIdentity() => new
    {
        localImageSha256 = "NOT-PROVIDED",
        deviceReadbackSha256 = "NOT-VERIFIED",
        captureImageAssociation = "NOT-VERIFIED",
    };

    private static int ExitCode(string outcome) => outcome switch { "PASS" => 0, "FAIL" => 3, _ => 4 };

    private static Dictionary<string, string> ParseOptions(string[] args)
    {
        var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        for (var index = 0; index < args.Length; index++)
        {
            if (!args[index].StartsWith("--", StringComparison.Ordinal) || index + 1 >= args.Length)
                throw new ArgumentException($"Expected --option value near '{args[index]}'.");
            result[args[index][2..]] = args[++index];
        }
        return result;
    }

    private static string Required(Dictionary<string, string> options, string name) =>
        Option(options, name) is { Length: > 0 } value ? value : throw new ArgumentException($"Missing required --{name}.");

    private static string? Option(Dictionary<string, string> options, string name) => options.TryGetValue(name, out var value) ? value : null;

    private static int ParseInt(string? text, int min, int max, string name) =>
        int.TryParse(text, out var value) && value >= min && value <= max
            ? value : throw new ArgumentException($"--{name} must be an integer from {min} through {max}.");

    private static bool ParseBool(string text, string name) => bool.TryParse(text, out var value)
        ? value : throw new ArgumentException($"--{name} must be true or false.");

    private static void PrintUsage()
    {
        Console.WriteLine("FX-11 Windows WASAPI qualifier (PCM16 stereo, 48 kHz)");
        Console.WriteLine("  Fx11.WindowsQualifier list");
        Console.WriteLine("  Fx11.WindowsQualifier self-check   (offline; no endpoint or HID access)");
        Console.WriteLine("  Fx11.WindowsQualifier run --render-id '<MMDevice render ID>' --capture-id '<MMDevice capture ID>' [--mode exclusive|shared] [--seconds 5] [--buffer-ms 40] [--preset 0|1|2] [--bypass true|false] [--hid-path '<exact FX-11 HID path>'] [--outdir captures/run]");
        Console.WriteLine("Run requires explicit FX-11 render and recording IDs. Shared mode is always INCONCLUSIVE for exactness.");
    }


    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "SetupDiGetClassDevsW")]
    private static extern IntPtr SetupDiGetClassDevsW(ref Guid classGuid, string? enumerator, IntPtr hwndParent, uint flags);
    [DllImport("setupapi.dll", SetLastError = true, EntryPoint = "SetupDiEnumDeviceInterfaces")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetupDiEnumDeviceInterfaces(IntPtr set, IntPtr deviceInfo, ref Guid interfaceGuid, uint index, ref SpDeviceInterfaceData data);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "SetupDiGetDeviceInterfaceDetailW")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetupDiGetDeviceInterfaceDetailW(IntPtr set, ref SpDeviceInterfaceData data, IntPtr detail, uint detailSize, out uint required, ref SpDevInfoData deviceInfo);
    [DllImport("setupapi.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetupDiDestroyDeviceInfoList(IntPtr set);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "SetupDiGetDeviceInstanceIdW")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetupDiGetDeviceInstanceIdW(IntPtr set, ref SpDevInfoData deviceInfo, StringBuilder id, int size, out int required);
    [DllImport("cfgmgr32.dll", CharSet = CharSet.Unicode, EntryPoint = "CM_Locate_DevNodeW")]
    private static extern int CM_Locate_DevNodeW(out uint devNode, string deviceId, uint flags);
    [DllImport("cfgmgr32.dll", EntryPoint = "CM_Get_DevNode_PropertyW")]
    private static extern int CM_Get_DevNode_PropertyW(uint devNode, ref DevPropKey key, out uint propertyType, IntPtr data, ref uint size, uint flags);
    [DllImport("avrt.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "AvSetMmThreadCharacteristicsW")]
    private static extern IntPtr AvSetMmThreadCharacteristicsW(string taskName, out uint taskIndex);
    [DllImport("avrt.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool AvRevertMmThreadCharacteristics(IntPtr avrtHandle);

    [StructLayout(LayoutKind.Sequential)]
    private struct SpDeviceInterfaceData { public uint Size; public Guid InterfaceClassGuid; public uint Flags; public UIntPtr Reserved; }
    [StructLayout(LayoutKind.Sequential)]
    private struct SpDevInfoData { public uint Size; public Guid ClassGuid; public uint DevInst; public UIntPtr Reserved; }
    [StructLayout(LayoutKind.Sequential)]
    private struct DevPropKey(Guid formatId, uint propertyId) { public Guid FormatId = formatId; public uint PropertyId = propertyId; }

    private sealed record EndpointCheck(string Outcome, bool RenderEligible, bool CaptureEligible,
        string RenderId, string RenderName, string RenderState, string RenderFlow, Guid? RenderContainer,
        string CaptureId, string CaptureName, string CaptureState, string CaptureFlow, Guid? CaptureContainer);
    private sealed record FormatSupport(bool RenderExact, bool CaptureExact, object RenderMix, object CaptureMix,
        object? RenderClosest, object? CaptureClosest);
    private sealed record ControlResult(string Outcome, object? HidSelection, Fx11Reference.HidStatus? Baseline,
        Fx11Reference.HidStatus? AfterPreset, Fx11Reference.HidStatus? AfterBypass, Fx11Reference.HidStatus? AfterReset,
        int? Preset, bool? Bypass, string ContainerAssociation, string? Reason)
    {
        public static ControlResult Inconclusive(string reason, object? selection = null, string association = "INCONCLUSIVE") =>
            new("INCONCLUSIVE", selection, null, null, null, null, null, null, association, reason);
    }

    private sealed record HidAcknowledgement(Fx11Reference.HidStatus Status, string State, string? Reason);

    private sealed class PcmProvider(WaveFormat format, byte[] bytes) : IWaveProvider
    {
        private int _position;
        public WaveFormat WaveFormat { get; } = format;
        public int BytesReturned => Volatile.Read(ref _position);
        public int Read(Span<byte> buffer)
        {
            var available = Math.Min(buffer.Length, bytes.Length - _position);
            available -= available % Math.Max(1, WaveFormat.BlockAlign);
            if (available <= 0) return 0;
            bytes.AsSpan(_position, available).CopyTo(buffer);
            _position += available;
            return available;
        }
        public int Read(byte[] buffer, int offset, int count)
        {
            var available = Math.Min(count, bytes.Length - _position);
            available -= available % Math.Max(1, WaveFormat.BlockAlign);
            if (available <= 0) return 0;
            Buffer.BlockCopy(bytes, _position, buffer, offset, available);
            _position += available;
            return available;
        }
    }

    private sealed class CaptureSink(int capacity)
    {
        private readonly object _gate = new();
        private readonly MemoryStream _bytes = new(capacity);
        private long? _expectedPosition;
        private readonly List<object> _blocks = new();
        private long _gaps;
        private long _overlaps;
        private long _discontinuityFlags;
        private long _timestampErrorFlags;
        private long _silentFlags;
        public object[] Blocks { get { lock (_gate) return _blocks.ToArray(); } }
        public long Gaps => Interlocked.Read(ref _gaps);
        public long Overlaps => Interlocked.Read(ref _overlaps);
        public long DiscontinuityFlags => Interlocked.Read(ref _discontinuityFlags);
        public long TimestampErrorFlags => Interlocked.Read(ref _timestampErrorFlags);
        public long SilentFlags => Interlocked.Read(ref _silentFlags);
        public bool HasPositionDiscontinuity => Gaps > 0 || Overlaps > 0 || DiscontinuityFlags > 0 || TimestampErrorFlags > 0;
        public byte[] Bytes { get { lock (_gate) return _bytes.ToArray(); } }

        public void Append(ReadOnlySpan<byte> data, AudioClientBufferFlags flags, long devicePosition, long qpcPosition, int blockAlign)
        {
            if (data.Length == 0) return;
            var aligned = data.Length - data.Length % Math.Max(1, blockAlign);
            var frames = aligned / Math.Max(1, blockAlign);
            lock (_gate)
            {
                if (_expectedPosition.HasValue)
                {
                    var delta = devicePosition - _expectedPosition.Value;
                    if (delta > 0) Interlocked.Add(ref _gaps, delta);
                    if (delta < 0) Interlocked.Add(ref _overlaps, -delta);
                }
                _expectedPosition = devicePosition + frames;
                _bytes.Write(data);
                _blocks.Add(new { rawByteOffset = _bytes.Length - data.Length, devicePosition, qpcPosition,
                    frames, rawBytes = data.Length, unalignedBytes = data.Length - aligned,
                    flags = (int)flags, flagNames = flags.ToString() });
                if ((flags & AudioClientBufferFlags.DataDiscontinuity) != 0) Interlocked.Increment(ref _discontinuityFlags);
                if ((flags & AudioClientBufferFlags.TimestampError) != 0) Interlocked.Increment(ref _timestampErrorFlags);
                if ((flags & AudioClientBufferFlags.Silent) != 0) Interlocked.Increment(ref _silentFlags);
            }
        }
    }

    private delegate void CaptureDataHandler(ReadOnlySpan<byte> data, AudioClientBufferFlags flags, long devicePosition, long qpcPosition);

    private sealed class ExclusiveEventCapture : IDisposable
    {
        private readonly string _deviceId;
        private readonly int _bufferMs;
        private readonly EventWaitHandle _frameEvent = new(false, EventResetMode.AutoReset);
        private readonly TaskCompletionSource _started = new(TaskCreationOptions.RunContinuationsAsynchronously);
        private Thread? _thread;
        private volatile bool _stopping;
        private long _timeouts;
        private long _bufferErrors;
        private long _serviceDeadlineMisses;
        private long _packetCount;
        private long _maximumPacketFrames;
        private long _packetBoundsErrors;
        private byte[] _scratch = Array.Empty<byte>();
        public WaveFormat WaveFormat { get; }
        public long EventWaitTimeouts => Interlocked.Read(ref _timeouts);
        public long GetBufferErrors => Interlocked.Read(ref _bufferErrors);
        public long HostServiceDeadlineMisses => Interlocked.Read(ref _serviceDeadlineMisses);
        public long PacketCount => Interlocked.Read(ref _packetCount);
        public long MaximumPacketFrames => Interlocked.Read(ref _maximumPacketFrames);
        public long PacketBoundsErrors => Interlocked.Read(ref _packetBoundsErrors);
        public int BufferFrames { get; private set; }
        public int ScratchBytes { get; private set; }
        public string MmcssRegistration { get; private set; } = "NOT-RUN";
        public string MmcssRevert { get; private set; } = "NOT-RUN";
        public int? MmcssError { get; private set; }
        public event CaptureDataHandler? DataAvailable;
        public event Action<Exception?>? RecordingStopped;

        public ExclusiveEventCapture(string deviceId, WaveFormat format, int bufferMs)
        {
            _deviceId = deviceId; WaveFormat = format; _bufferMs = bufferMs;
        }

        public void StartRecording()
        {
            if (_thread is not null) throw new InvalidOperationException("Exclusive capture already started.");
            _thread = new Thread(CaptureThread) { IsBackground = true, Name = "FX-11 exclusive WASAPI capture" };
            _thread.SetApartmentState(ApartmentState.MTA);
            _thread.Start();
            _started.Task.WaitAsync(TimeSpan.FromSeconds(5)).GetAwaiter().GetResult();
        }

        public void StopRecording()
        {
            _stopping = true;
            try { _frameEvent.Set(); } catch (ObjectDisposedException) { }
            _thread?.Join(TimeSpan.FromSeconds(5));
        }

        private void CaptureThread()
        {
            Exception? failure = null;
            MMDeviceEnumerator? enumerator = null;
            MMDevice? device = null;
            AudioClient? client = null;
            AudioCaptureClient? capture = null;
            IntPtr mmcssHandle = IntPtr.Zero;
            try
            {
                mmcssHandle = AvSetMmThreadCharacteristicsW("Pro Audio", out _);
                MmcssRegistration = mmcssHandle == IntPtr.Zero ? "FAIL" : "PASS";
                if (mmcssHandle == IntPtr.Zero) MmcssError = Marshal.GetLastWin32Error();
                enumerator = new MMDeviceEnumerator();
                device = enumerator.GetDevice(_deviceId);
                client = device.CreateAudioClient();
                var duration = checked((long)_bufferMs * 10_000L);
                try
                {
                    client.Initialize(AudioClientShareMode.Exclusive, AudioClientStreamFlags.EventCallback,
                        duration, duration, WaveFormat, Guid.Empty);
                }
                catch (COMException exception) when (exception.HResult == BufferNotAligned)
                {
                    var alignedFrames = client.BufferSize;
                    client.Dispose();
                    client = device.CreateAudioClient();
                    var alignedDuration = checked((long)Math.Round(alignedFrames * 10_000_000.0 / WaveFormat.SampleRate,
                        MidpointRounding.AwayFromZero));
                    client.Initialize(AudioClientShareMode.Exclusive, AudioClientStreamFlags.EventCallback,
                        alignedDuration, alignedDuration, WaveFormat, Guid.Empty);
                }
                BufferFrames = checked((int)client.BufferSize);
                if (BufferFrames <= 0) throw new InvalidDataException("WASAPI reported an empty exclusive capture buffer.");
                ScratchBytes = checked(BufferFrames * WaveFormat.BlockAlign);
                _scratch = new byte[ScratchBytes];
                client.SetEventHandle(_frameEvent.SafeWaitHandle.DangerousGetHandle());
                capture = client.AudioCaptureClient;
                client.Start();
                _started.TrySetResult();
                while (!_stopping)
                {
                    var signaled = _frameEvent.WaitOne(3 * _bufferMs);
                    if (!signaled && !_stopping) Interlocked.Increment(ref _timeouts);
                    Drain(capture);
                }
                Drain(capture);
            }
            catch (Exception exception)
            {
                failure = exception;
                _started.TrySetException(exception);
            }
            finally
            {
                if (!_started.Task.IsCompleted) _started.TrySetException(failure ?? new InvalidOperationException("Capture stopped before start."));
                try { client?.Stop(); } catch { }
                try { client?.Reset(); } catch { }
                if (mmcssHandle != IntPtr.Zero)
                {
                    try { MmcssRevert = AvRevertMmThreadCharacteristics(mmcssHandle) ? "PASS" : "FAIL"; }
                    catch (Exception exception) { MmcssRevert = "FAIL"; MmcssError ??= exception.HResult; }
                }
                else
                    MmcssRevert = "NOT-APPLICABLE";
                capture?.Dispose(); client?.Dispose(); device?.Dispose(); enumerator?.Dispose();
                RecordingStopped?.Invoke(failure);
            }
        }

        private void Drain(AudioCaptureClient capture)
        {
            if (BufferFrames <= 0 || _scratch.Length != ScratchBytes)
                throw new InvalidOperationException("The bounded exclusive capture scratch buffer was not initialized.");
            while (true)
            {
                var serviceStart = System.Diagnostics.Stopwatch.GetTimestamp();
                CaptureBufferLease lease;
                try { lease = capture.GetBufferLease(WaveFormat.BlockAlign); }
                catch (CoreAudioException exception) when (exception.HResult == unchecked((int)0x88890018))
                {
                    Interlocked.Increment(ref _bufferErrors);
                    return;
                }

                var servicedFrames = lease.FrameCount;
                var byteCount = 0;
                var flags = AudioClientBufferFlags.None;
                long devicePosition = 0;
                long qpcPosition = 0;
                var packetBoundsError = false;
                using (lease)
                {
                    if (servicedFrames == 0) return;
                    if (servicedFrames < 0 || servicedFrames > BufferFrames)
                        packetBoundsError = true;
                    else
                    {
                        flags = lease.Flags;
                        devicePosition = lease.DevicePosition;
                        qpcPosition = lease.QPCPosition;
                        var silent = (flags & AudioClientBufferFlags.Silent) != 0;
                        packetBoundsError = !Fx11Reference.TryCopyCapturePacket(lease.Buffer, servicedFrames,
                            WaveFormat.BlockAlign, _scratch, silent, out byteCount);
                    }
                }
                if (packetBoundsError)
                {
                    Interlocked.Increment(ref _packetBoundsErrors);
                    throw new InvalidDataException($"WASAPI packet size {servicedFrames} exceeded the negotiated {BufferFrames}-frame/ {ScratchBytes}-byte capture bound.");
                }
                Interlocked.Increment(ref _packetCount);
                UpdateMaximumPacketFrames(servicedFrames);
                DataAvailable?.Invoke(_scratch.AsSpan(0, byteCount), flags, devicePosition, qpcPosition);
                var serviceTicks = System.Diagnostics.Stopwatch.GetTimestamp() - serviceStart;
                if (serviceTicks * (long)WaveFormat.SampleRate > (long)servicedFrames * System.Diagnostics.Stopwatch.Frequency)
                    Interlocked.Increment(ref _serviceDeadlineMisses);
            }
        }

        private void UpdateMaximumPacketFrames(int frames)
        {
            var current = Interlocked.Read(ref _maximumPacketFrames);
            while (frames > current)
            {
                var previous = Interlocked.CompareExchange(ref _maximumPacketFrames, frames, current);
                if (previous == current) return;
                current = previous;
            }
        }

        public void Dispose()
        {
            StopRecording();
            _frameEvent.Dispose();
        }
    }
}

internal static class WasapiBuilderExtensions
{
    public static WasapiPlayerBuilder ApplyShareMode(this WasapiPlayerBuilder builder, AudioClientShareMode mode) =>
        mode == AudioClientShareMode.Exclusive ? builder.WithExclusiveMode() : builder.WithSharedMode();
}
