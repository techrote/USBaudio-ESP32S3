using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;

namespace Utl01.NativeWasapiRenderer;

internal static class Program
{
    private const int AudioClientShareModeExclusive = 1;
    private const uint AudioClientStreamFlagsEventCallback = 0x00040000;
    private const uint ClsctxAll = 0x17;
    private const int HResultBufferSizeNotAligned = unchecked((int)0x88890019);
    private const int HResultUnsupportedFormat = unchecked((int)0x88890008);
    private const int HResultOk = 0;
    private const int PcmFormatTag = 1;

    private static readonly Guid ClsidMmDeviceEnumerator = new("BCDE0395-E52F-467C-8E3D-C4579291692E");
    private static readonly Guid IidAudioClient = new("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2");
    private static readonly Guid IidAudioRenderClient = new("F294ACFC-3146-4483-A7BF-ADDCA7C260E2");

    private sealed record Options(string DeviceId, string PcmPath, uint Frames, string ExpectedSha256,
                                  uint SampleRate, ushort Channels, ushort BitsPerSample,
                                  long PeriodHns, uint DrainEvents, uint TailWaitMs, double? TimeoutSeconds);

    private sealed record RendererReceipt(
        string schema,
        string verdict,
        string reason,
        string api,
        bool started,
        uint sample_rate_hz,
        ushort channels,
        ushort bits_per_sample,
        uint requested_frames,
        uint submitted_frames,
        long requested_period_100ns,
        long effective_period_100ns,
        long negotiated_period_100ns,
        long default_device_period_100ns,
        long minimum_device_period_100ns,
        uint buffer_frames,
        uint event_count,
        uint empty_events,
        uint event_timeouts,
        uint requested_drain_events,
        uint drain_events,
        uint requested_tail_wait_timeout_ms,
        uint tail_wait_events,
        long tail_wait_elapsed_qpc_ticks,
        long last_required_drain_qpc_ticks,
        long tail_wait_start_qpc_ticks,
        long tail_wait_end_qpc_ticks,
        long stream_start_qpc_ticks,
        long stream_end_qpc_ticks,
        long qpc_frequency,
        long first_event_qpc_ticks,
        long last_event_qpc_ticks,
        long event_interarrival_total_qpc_ticks,
        double event_interarrival_mean_us,
        object event_interarrival_us,
        object render_service_us,
        string source_pcm_sha256,
        string? native_error_hresult);

    private sealed record Stats(int observations, long p50, long p95, long p99, long maximum);

    private sealed class EventTiming
    {
        private bool _hasPrevious;
        private long _previous;

        public long FirstQpcTicks { get; private set; }
        public long LastQpcTicks { get; private set; }
        public long TotalIntervalTicks { get; private set; }
        public long IntervalCount { get; private set; }
        public double MeanIntervalUs => IntervalCount == 0
            ? 0d
            : TotalIntervalTicks * 1_000_000d / Stopwatch.Frequency / IntervalCount;

        public void Record(long timestamp, List<long> roundedMicroseconds)
        {
            if (!_hasPrevious)
            {
                FirstQpcTicks = timestamp;
                _hasPrevious = true;
            }
            else
            {
                var delta = checked(timestamp - _previous);
                if (delta < 0) throw new InvalidOperationException("WASAPI event QPC timestamps moved backwards.");
                TotalIntervalTicks = checked(TotalIntervalTicks + delta);
                IntervalCount = checked(IntervalCount + 1);
                roundedMicroseconds.Add(ToMicroseconds(delta));
            }

            _previous = timestamp;
            LastQpcTicks = timestamp;
        }
    }

    private static string CurrentStage = "startup";
    private static uint? CurrentRequestedDrainEvents;
    private static uint CurrentCompletedDrainEvents;
    private static uint? CurrentRequestedTailWaitMs;
    private static uint CurrentTailWaitEvents;
    private static long CurrentTailWaitElapsedQpcTicks;
    private static long CurrentLastRequiredDrainQpcTicks;
    private static long CurrentTailWaitStartQpcTicks;
    private static long CurrentTailWaitEndQpcTicks;

    private sealed class EventAccounting
    {
        public uint EventCount { get; private set; }
        public uint EmptyEvents { get; private set; }
        public uint EventTimeouts { get; private set; }
        public uint DrainEvents { get; private set; }
        public uint TailWaitEvents { get; private set; }

        public void RecordEvent() => EventCount = checked(EventCount + 1);
        public void RecordEmptyEvent() => EmptyEvents = checked(EmptyEvents + 1);
        public void RecordTimeout() => EventTimeouts = checked(EventTimeouts + 1);
        public void RecordDrainEvent()
        {
            EventCount = checked(EventCount + 1);
            DrainEvents = checked(DrainEvents + 1);
        }
        public void RecordTailWaitEvent()
        {
            EventCount = checked(EventCount + 1);
            TailWaitEvents = checked(TailWaitEvents + 1);
        }
    }

    private static int Main(string[] args)
    {
        try
        {
            if (args.Length == 1 && args[0] == "--self-test")
                return RunSelfTests();
            if (!OperatingSystem.IsWindows())
                throw new PlatformNotSupportedException("Direct WASAPI rendering requires Windows.");
            var options = ParseArgs(args);
            CurrentRequestedDrainEvents = options.DrainEvents;
            CurrentCompletedDrainEvents = 0;
            CurrentRequestedTailWaitMs = options.TailWaitMs;
            CurrentTailWaitEvents = 0;
            CurrentTailWaitElapsedQpcTicks = 0;
            CurrentLastRequiredDrainQpcTicks = 0;
            CurrentTailWaitStartQpcTicks = 0;
            CurrentTailWaitEndQpcTicks = 0;
            var receipt = Render(options);
            Console.WriteLine(JsonSerializer.Serialize(receipt));
            return receipt.verdict == "PASS" ? 0 : 2;
        }
        catch (Exception error)
        {
            var hresult = error is COMException com ? $"0x{com.HResult:X8}" : null;
            var result = new
            {
                schema = "utl01-native-wasapi-renderer-1",
                verdict = "FAIL",
                reason = error is PlatformNotSupportedException ? error.Message : "native render setup or service failed",
                failure_stage = CurrentStage,
                requested_drain_events = CurrentRequestedDrainEvents,
                drain_events = CurrentCompletedDrainEvents,
                requested_tail_wait_timeout_ms = CurrentRequestedTailWaitMs,
                tail_wait_events = CurrentTailWaitEvents,
                tail_wait_elapsed_qpc_ticks = CurrentTailWaitElapsedQpcTicks,
                last_required_drain_qpc_ticks = CurrentLastRequiredDrainQpcTicks,
                tail_wait_start_qpc_ticks = CurrentTailWaitStartQpcTicks,
                tail_wait_end_qpc_ticks = CurrentTailWaitEndQpcTicks,
                native_error_hresult = hresult,
            };
            Console.WriteLine(JsonSerializer.Serialize(result));
            return 2;
        }
    }

    private static Options ParseArgs(string[] args)
    {
        var values = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        for (var i = 0; i < args.Length; i++)
        {
            if (!args[i].StartsWith("--", StringComparison.Ordinal) || i + 1 >= args.Length)
                throw new ArgumentException("Expected --name value arguments.");
            values[args[i][2..]] = args[++i];
        }

        string Required(string key) => values.TryGetValue(key, out var value) && value.Length > 0
            ? value
            : throw new ArgumentException($"Missing --{key}.");

        uint U32(string key) => uint.TryParse(Required(key), out var value) && value > 0
            ? value
            : throw new ArgumentException($"Invalid --{key}.");

        ushort U16(string key) => ushort.TryParse(Required(key), out var value) && value > 0
            ? value
            : throw new ArgumentException($"Invalid --{key}.");

        long I64(string key) => long.TryParse(Required(key), out var value) && value > 0
            ? value
            : throw new ArgumentException($"Invalid --{key}.");

        double? OptionalSeconds(string key)
        {
            if (!values.TryGetValue(key, out var raw)) return null;
            if (!double.TryParse(raw, System.Globalization.NumberStyles.Float,
                                 System.Globalization.CultureInfo.InvariantCulture, out var value)
                || !double.IsFinite(value) || value <= 0 || value > 14_400)
                throw new ArgumentException($"Invalid --{key}.");
            return value;
        }

        var deviceId = Environment.GetEnvironmentVariable("UTL01_WASAPI_DEVICE_ID");
        if (string.IsNullOrWhiteSpace(deviceId))
            throw new ArgumentException("Selected WASAPI endpoint identity was not supplied through the process environment.");

        var options = new Options(
            deviceId, Required("pcm"), U32("frames"), Required("sha256"),
            U32("sample-rate"), U16("channels"), U16("bits"), I64("period-hns"),
            ParseDrainEvents(values), ParseTailWaitMs(values), OptionalSeconds("timeout-seconds"));
        if (options.Channels != 2 || options.BitsPerSample != 16 || options.SampleRate != 48_000)
            throw new ArgumentException("UTL-01 native render accepts only stereo PCM16 at 48 kHz.");
        if (options.Frames > int.MaxValue / (options.Channels * (options.BitsPerSample / 8)))
            throw new ArgumentException("Requested source is too large for one host buffer.");
        if (options.ExpectedSha256.Length != 64 || !options.ExpectedSha256.All(Uri.IsHexDigit))
            throw new ArgumentException("Expected SHA-256 must contain exactly 64 hexadecimal characters.");
        return options;
    }

    private static uint ParseDrainEvents(IReadOnlyDictionary<string, string> values)
    {
        if (!values.TryGetValue("drain-events", out var raw)) return 2;
        if (!uint.TryParse(raw, System.Globalization.NumberStyles.None,
                           System.Globalization.CultureInfo.InvariantCulture, out var value)
            || value < 2 || value > 32)
            throw new ArgumentException("Invalid --drain-events; expected an integer from 2 through 32.");
        return value;
    }

    private static uint ParseTailWaitMs(IReadOnlyDictionary<string, string> values)
    {
        if (!values.TryGetValue("tail-wait-ms", out var raw)) return 0;
        if (!uint.TryParse(raw, System.Globalization.NumberStyles.None,
                           System.Globalization.CultureInfo.InvariantCulture, out var value)
            || value > 100)
            throw new ArgumentException("Invalid --tail-wait-ms; expected an integer from 0 through 100.");
        return value;
    }

    private static RendererReceipt Render(Options options)
    {
        var pcm = File.ReadAllBytes(options.PcmPath);
        var frameBytes = options.Channels * (options.BitsPerSample / 8);
        var expectedBytes = checked((long)options.Frames * frameBytes);
        if (pcm.LongLength != expectedBytes)
            throw new InvalidDataException("Source PCM byte count does not match requested frames.");
        var sourceHash = Convert.ToHexString(SHA256.HashData(pcm)).ToLowerInvariant();
        if (!StringComparer.OrdinalIgnoreCase.Equals(sourceHash, options.ExpectedSha256))
            throw new InvalidDataException("Source PCM SHA-256 does not match the expected value.");

        var comResult = NativeMethods.CoInitializeEx(IntPtr.Zero, 0x0); // COINIT_MULTITHREADED
        if (comResult < 0 && comResult != unchecked((int)0x80010106)) // RPC_E_CHANGED_MODE
            Marshal.ThrowExceptionForHR(comResult);
        var uninitialize = comResult >= 0;

        IMMDeviceEnumerator? enumerator = null;
        IMMDevice? device = null;
        IAudioClient? audio = null;
        IAudioRenderClient? render = null;
        EventWaitHandle? renderEvent = null;
        var started = false;
        var renderCompleted = false;
        var stopNeeded = false;
        long streamStart = 0;
        long streamEnd = 0;
        uint bufferFrames = 0;
        uint submittedFrames = 0;
        var accounting = new EventAccounting();
        var intervals = new List<long>(2048);
        var serviceUs = new List<long>(2048);
        var eventTiming = new EventTiming();
        var defaultPeriod = 0L;
        var minimumPeriod = 0L;
        long tailWaitElapsedQpcTicks = 0;
        long lastRequiredDrainQpcTicks = 0;
        long tailWaitStartQpcTicks = 0;
        long tailWaitEndQpcTicks = 0;
        string? failureHresult = null;

        try
        {
            CurrentStage = "endpoint-activation";
            Stage("endpoint-activation-start");
            var type = Type.GetTypeFromCLSID(ClsidMmDeviceEnumerator, throwOnError: true)
                       ?? throw new InvalidOperationException("MMDeviceEnumerator COM class is unavailable.");
            enumerator = (IMMDeviceEnumerator)(Activator.CreateInstance(type)
                         ?? throw new InvalidOperationException("MMDeviceEnumerator activation returned null."));
            Marshal.ThrowExceptionForHR(enumerator.GetDevice(options.DeviceId, out device));
            if (device is null) throw new InvalidOperationException("Selected MMDevice is unavailable.");
            Stage("endpoint-resolved");
            audio = ActivateAudioClient(device);
            CurrentStage = "format-admission";
            Marshal.ThrowExceptionForHR(audio.GetDevicePeriod(out defaultPeriod, out minimumPeriod));
            if (minimumPeriod <= 0) throw new InvalidOperationException("Audio device reported an invalid minimum period.");

            var waveFormat = MakeWaveFormat(options);
            var formatHr = audio.IsFormatSupported(AudioClientShareModeExclusive, ref waveFormat, out var closestFormat);
            if (closestFormat != IntPtr.Zero) Marshal.FreeCoTaskMem(closestFormat);
            if (formatHr != HResultOk)
                throw new COMException("Selected WASAPI endpoint rejected exclusive PCM16/48 kHz stereo.",
                                       formatHr == 1 ? HResultUnsupportedFormat : formatHr);
            Stage("format-supported");

            var requestedPeriod = Math.Max(options.PeriodHns, minimumPeriod);
            CurrentStage = "stream-initialize";
            var negotiatedPeriod = TryInitializeAligned(device, ref audio, waveFormat, requestedPeriod, out bufferFrames);
            if (bufferFrames == 0) throw new InvalidOperationException("WASAPI returned a zero-frame render buffer.");
            if (options.Frames < bufferFrames || options.Frames % bufferFrames != 0)
                throw new InvalidOperationException("Source frame count must be an integer number of negotiated full event buffers.");
            Stage($"initialized buffer_frames={bufferFrames} negotiated_period_100ns={negotiatedPeriod}");

            CurrentStage = "event-registration";
            renderEvent = new EventWaitHandle(false, EventResetMode.AutoReset);
            Marshal.ThrowExceptionForHR(audio.SetEventHandle(renderEvent.SafeWaitHandle.DangerousGetHandle()));
            var renderClientIid = IidAudioRenderClient;
            Marshal.ThrowExceptionForHR(audio.GetService(ref renderClientIid, out render));
            if (render is null) throw new InvalidOperationException("IAudioRenderClient activation returned null.");
            Stage("event-registered");

            var totalFrames = options.Frames;
            CurrentStage = "initial-buffer-prime";
            Submit(render, pcm, ref submittedFrames, bufferFrames, frameBytes);
            Stage("initial-buffer-primed");
            streamStart = Stopwatch.GetTimestamp();
            CurrentStage = "stream-start";
            Marshal.ThrowExceptionForHR(audio.Start());
            started = true;
            stopNeeded = true;
            Stage("stream-started");

            var deadlineSeconds = options.TimeoutSeconds ?? Math.Max(10.0, (double)totalFrames / options.SampleRate * 2.0 + 10.0);
            var deadlineTicks = checked(streamStart + (long)Math.Ceiling(deadlineSeconds * Stopwatch.Frequency));
            void CheckDeadline()
            {
                if (Stopwatch.GetTimestamp() > deadlineTicks)
                    throw new TimeoutException("Native WASAPI render exceeded its bounded run deadline.");
            }

            var timeoutCount = 0;
            var servicedEvents = 0U;
            while (submittedFrames < totalFrames)
            {
                CheckDeadline();
                CurrentStage = "render-event-wait";
                if (!renderEvent.WaitOne(2000))
                {
                    accounting.RecordTimeout();
                    if (++timeoutCount >= 2) throw new TimeoutException("WASAPI render event did not arrive.");
                    continue;
                }
                timeoutCount = 0;
                var eventTimestamp = Stopwatch.GetTimestamp();
                eventTiming.Record(eventTimestamp, intervals);
                accounting.RecordEvent();
                CheckDeadline();

                CurrentStage = "render-buffer-submit";
                var serviceStart = Stopwatch.GetTimestamp();
                var remaining = totalFrames - submittedFrames;
                var count = PlanSubmission(bufferFrames, remaining);
                Submit(render, pcm, ref submittedFrames, count, frameBytes);
                servicedEvents++;
                if ((servicedEvents % 1000) == 0)
                    Stage($"source-progress submitted_frames={submittedFrames} events={servicedEvents}");
                serviceUs.Add(ToMicroseconds(Stopwatch.GetTimestamp() - serviceStart));
            }
            Stage($"source-submitted frames={submittedFrames}");

            CurrentStage = "final-buffer-drain";
            var consecutiveDrainTimeouts = 0;
            for (uint drainIndex = 0; drainIndex < options.DrainEvents; drainIndex++)
            {
                CheckDeadline();
                if (!renderEvent.WaitOne(2000))
                {
                    accounting.RecordTimeout();
                    if (++consecutiveDrainTimeouts >= 2) throw new TimeoutException("WASAPI final event buffers did not drain.");
                    continue;
                }
                consecutiveDrainTimeouts = 0;
                accounting.RecordDrainEvent();
                CurrentCompletedDrainEvents = accounting.DrainEvents;
                var eventTimestamp = Stopwatch.GetTimestamp();
                lastRequiredDrainQpcTicks = eventTimestamp;
                CurrentLastRequiredDrainQpcTicks = eventTimestamp;
                eventTiming.Record(eventTimestamp, intervals);
            }
            if (options.TailWaitMs > 0)
            {
                CheckDeadline();
                CurrentStage = "tail-wait";
                var tailWaitStart = Stopwatch.GetTimestamp();
                tailWaitStartQpcTicks = tailWaitStart;
                CurrentTailWaitStartQpcTicks = tailWaitStart;
                var tailEventReceived = renderEvent.WaitOne(checked((int)options.TailWaitMs));
                var tailWaitEnd = Stopwatch.GetTimestamp();
                tailWaitEndQpcTicks = tailWaitEnd;
                CurrentTailWaitEndQpcTicks = tailWaitEnd;
                tailWaitElapsedQpcTicks = checked(tailWaitEnd - tailWaitStart);
                CurrentTailWaitElapsedQpcTicks = tailWaitElapsedQpcTicks;
                if (tailEventReceived)
                {
                    accounting.RecordTailWaitEvent();
                    CurrentTailWaitEvents = accounting.TailWaitEvents;
                    eventTiming.Record(tailWaitEnd, intervals);
                }
                CheckDeadline();
            }
            CheckDeadline();
            streamEnd = Stopwatch.GetTimestamp();
            CurrentStage = "stream-stop";
            CheckDeadline();
            Marshal.ThrowExceptionForHR(audio.Stop());
            stopNeeded = false;
            renderCompleted = true;
            Stage($"stream-stopped last-drain-to-stop-call-us={ToMicroseconds(streamEnd - lastRequiredDrainQpcTicks)} tail-wait-us={ToMicroseconds(tailWaitElapsedQpcTicks)} tail-event={accounting.TailWaitEvents}");

            var verdict = StrictVerdict(options, sourceHash, submittedFrames, accounting.EventTimeouts,
                                        accounting.EmptyEvents, accounting.DrainEvents, started,
                                        streamStart, streamEnd, bufferFrames,
                                        accounting.TailWaitEvents, tailWaitElapsedQpcTicks,
                                        lastRequiredDrainQpcTicks, tailWaitStartQpcTicks, tailWaitEndQpcTicks);
            return new RendererReceipt(
                "utl01-native-wasapi-renderer-1", verdict,
                verdict == "PASS" ? "exclusive event-driven WASAPI submitted the exact source frame count and completed requested post-source event waits" : "native WASAPI render failed strict frame or event criteria",
                "IAudioClient/IAudioRenderClient; WASAPI exclusive event-driven output",
                started, options.SampleRate, options.Channels, options.BitsPerSample,
                options.Frames, submittedFrames, options.PeriodHns, requestedPeriod, negotiatedPeriod,
                defaultPeriod, minimumPeriod,
                bufferFrames, accounting.EventCount, accounting.EmptyEvents,
                accounting.EventTimeouts, options.DrainEvents, accounting.DrainEvents,
                options.TailWaitMs, accounting.TailWaitEvents, tailWaitElapsedQpcTicks,
                lastRequiredDrainQpcTicks, tailWaitStartQpcTicks, tailWaitEndQpcTicks,
                streamStart, streamEnd, Stopwatch.Frequency,
                eventTiming.FirstQpcTicks, eventTiming.LastQpcTicks,
                eventTiming.TotalIntervalTicks, eventTiming.MeanIntervalUs,
                Summarize(intervals), Summarize(serviceUs), sourceHash, failureHresult);
        }
        catch (COMException error)
        {
            failureHresult = $"0x{error.HResult:X8}";
            throw;
        }
        finally
        {
            if (renderCompleted) CurrentStage = "com-teardown";
            Stage("teardown-start");
            if (stopNeeded && audio is not null)
            {
                try { _ = audio.Stop(); } catch { /* preserve original failure */ }
            }
            renderEvent?.Dispose();
            Release(render);
            Release(audio);
            Release(device);
            Release(enumerator);
            if (uninitialize) NativeMethods.CoUninitialize();
            Stage("teardown-complete");
        }
    }

    private static IAudioClient ActivateAudioClient(IMMDevice device)
    {
        var audioClientIid = IidAudioClient;
        Marshal.ThrowExceptionForHR(device.Activate(ref audioClientIid, ClsctxAll,
                                                    IntPtr.Zero, out var audio));
        return audio ?? throw new InvalidOperationException("IAudioClient activation returned null.");
    }

    private static long TryInitializeAligned(IMMDevice device, ref IAudioClient audio,
                                             WAVEFORMATEX format, long requestedPeriod,
                                             out uint bufferFrames)
    {
        var hr = audio.Initialize(AudioClientShareModeExclusive, AudioClientStreamFlagsEventCallback,
                                  requestedPeriod, requestedPeriod, ref format, IntPtr.Zero);
        if (hr == HResultBufferSizeNotAligned)
        {
            Marshal.ThrowExceptionForHR(audio.GetBufferSize(out var alignedFrames));
            if (alignedFrames == 0) throw new COMException("WASAPI failed to report aligned buffer size.", hr);
            Release(audio);
            var alignedPeriod = checked((long)Math.Round((double)alignedFrames * 10_000_000d / format.nSamplesPerSec));
            audio = ActivateAudioClient(device);
            hr = audio.Initialize(AudioClientShareModeExclusive, AudioClientStreamFlagsEventCallback,
                                  alignedPeriod, alignedPeriod, ref format, IntPtr.Zero);
            Marshal.ThrowExceptionForHR(hr);
            Marshal.ThrowExceptionForHR(audio.GetBufferSize(out bufferFrames));
            return BufferDurationHns(bufferFrames, format.nSamplesPerSec);
        }
        Marshal.ThrowExceptionForHR(hr);
        Marshal.ThrowExceptionForHR(audio.GetBufferSize(out bufferFrames));
        return BufferDurationHns(bufferFrames, format.nSamplesPerSec);
    }

    private static long BufferDurationHns(uint frames, uint sampleRate) =>
        checked((long)Math.Round((double)frames * 10_000_000d / sampleRate));

    private static WAVEFORMATEX MakeWaveFormat(Options options) => new()
    {
        wFormatTag = PcmFormatTag,
        nChannels = options.Channels,
        nSamplesPerSec = options.SampleRate,
        wBitsPerSample = options.BitsPerSample,
        nBlockAlign = (ushort)(options.Channels * (options.BitsPerSample / 8)),
        nAvgBytesPerSec = options.SampleRate * (uint)(options.Channels * (options.BitsPerSample / 8)),
        cbSize = 0,
    };

    private static void Submit(IAudioRenderClient render, byte[] pcm, ref uint submitted,
                               uint frames, int frameBytes)
    {
        if (frames == 0) return;
        Marshal.ThrowExceptionForHR(render.GetBuffer(frames, out var buffer));
        try
        {
            var byteOffset = checked((int)(submitted * frameBytes));
            var byteCount = checked((int)(frames * frameBytes));
            Marshal.Copy(pcm, byteOffset, buffer, byteCount);
        }
        catch
        {
            try { _ = render.ReleaseBuffer(frames, 0x00000002); } catch { /* keep original */ }
            throw;
        }
        Marshal.ThrowExceptionForHR(render.ReleaseBuffer(frames, 0));
        submitted = checked(submitted + frames);
    }

    private static uint PlanSubmission(uint bufferFrames, uint remainingFrames)
    {
        if (bufferFrames == 0 || remainingFrames < bufferFrames)
            throw new ArgumentOutOfRangeException(nameof(remainingFrames), "Exclusive event submission must use one complete buffer.");
        return bufferFrames;
    }

    private static string StrictVerdict(Options options, string sourceHash, uint submittedFrames,
                                        uint eventTimeouts, uint emptyEvents, uint completedDrainEvents, bool started,
                                        long streamStart, long streamEnd, uint bufferFrames,
                                        uint tailWaitEvents = 0, long tailWaitElapsedQpcTicks = 0,
                                        long lastRequiredDrainQpcTicks = 0,
                                        long tailWaitStartQpcTicks = 0, long tailWaitEndQpcTicks = 0)
    {
        return started && submittedFrames == options.Frames && eventTimeouts == 0 && emptyEvents == 0
            && options.DrainEvents is >= 2 and <= 32 && completedDrainEvents == options.DrainEvents
            && options.TailWaitMs <= 100 && tailWaitEvents <= 1
            && (options.TailWaitMs == 0
                ? tailWaitEvents == 0 && tailWaitElapsedQpcTicks == 0
                    && tailWaitStartQpcTicks == 0 && tailWaitEndQpcTicks == 0
                : tailWaitElapsedQpcTicks > 0 && tailWaitElapsedQpcTicks <= 2 * Stopwatch.Frequency
                    && tailWaitStartQpcTicks >= lastRequiredDrainQpcTicks
                    && tailWaitEndQpcTicks > tailWaitStartQpcTicks
                    && tailWaitEndQpcTicks - tailWaitStartQpcTicks == tailWaitElapsedQpcTicks
                    && tailWaitEndQpcTicks <= streamEnd)
            && (lastRequiredDrainQpcTicks == 0
                ? options.TailWaitMs == 0
                : lastRequiredDrainQpcTicks >= streamStart && lastRequiredDrainQpcTicks <= streamEnd)
            && StringComparer.OrdinalIgnoreCase.Equals(sourceHash, options.ExpectedSha256)
            && bufferFrames > 0 && options.Frames % bufferFrames == 0
            && streamStart > 0 && streamEnd > streamStart ? "PASS" : "FAIL";
    }

    private static int RunSelfTests()
    {
        var checks = 0;
        void Equal(uint expected, uint actual, string description)
        {
            if (expected != actual) throw new InvalidOperationException($"self-test failed: {description}");
            checks++;
        }
        void Require(bool condition, string description)
        {
            if (!condition) throw new InvalidOperationException($"self-test failed: {description}");
            checks++;
        }

        Equal(8, PlanSubmission(8, 24), "full event buffer");
        var progression = new List<uint>();
        uint submitted = 0;
        while (submitted < 24)
        {
            var count = PlanSubmission(8, 24 - submitted);
            Require(count > 0, "nonempty source advances");
            progression.Add(count);
            submitted = checked(submitted + count);
        }
        Require(progression.SequenceEqual(new uint[] { 8, 8, 8 }), "exact full-buffer source progression");
        Equal(24, submitted, "frame accounting totals the source exactly");
        var events = new EventAccounting();
        events.RecordEvent();
        events.RecordEmptyEvent();
        events.RecordTimeout();
        events.RecordDrainEvent();
        events.RecordTailWaitEvent();
        Equal(3, events.EventCount, "render, drain, and tail-wait events are included");
        Equal(1, events.EmptyEvents, "empty writable event count");
        Equal(1, events.EventTimeouts, "event timeout count");
        Equal(1, events.DrainEvents, "drain event subset count");
        Equal(1, events.TailWaitEvents, "tail-wait event subset count");
        var timing = new EventTiming();
        var intervals = new List<long>();
        var oneSecondTicks = Stopwatch.Frequency;
        timing.Record(110, intervals);
        timing.Record(110 + oneSecondTicks, intervals);
        timing.Record(110 + 3 * oneSecondTicks, intervals);
        Require(timing.FirstQpcTicks == 110 && timing.LastQpcTicks == 110 + 3 * oneSecondTicks,
                "event QPC range uses the first and last serviced wakes");
        Require(timing.TotalIntervalTicks == 3 * oneSecondTicks && timing.TotalIntervalTicks == timing.LastQpcTicks - timing.FirstQpcTicks,
                "exact interval tick sum matches event QPC endpoints");
        Require(timing.IntervalCount == 2 && Math.Abs(timing.MeanIntervalUs - 1_500_000d) < 1e-9,
                "mean interval uses exact QPC ticks rather than rounded percentile samples");
        Require(intervals.SequenceEqual(new long[] { 1_000_000, 2_000_000 }),
                "legacy rounded interval distribution remains available");
        try
        {
            _ = PlanSubmission(8, 7);
            throw new InvalidOperationException("self-test failed: partial exclusive event buffer was accepted");
        }
        catch (ArgumentOutOfRangeException) { checks++; }

        Equal(2, ParseDrainEvents(new Dictionary<string, string>()), "default drain wake count");
        Equal(12, ParseDrainEvents(new Dictionary<string, string> { ["drain-events"] = "12" }),
              "configurable drain wake count");
        foreach (var invalid in new[] { "1", "33", "2.5", "0" })
        {
            try
            {
                _ = ParseDrainEvents(new Dictionary<string, string> { ["drain-events"] = invalid });
                throw new InvalidOperationException($"self-test failed: invalid drain count {invalid} accepted");
            }
            catch (ArgumentException) { checks++; }
        }
        Equal(0, ParseTailWaitMs(new Dictionary<string, string>()), "default tail-wait timeout");
        Equal(7, ParseTailWaitMs(new Dictionary<string, string> { ["tail-wait-ms"] = "7" }),
              "configurable subperiod tail-wait timeout");
        foreach (var invalid in new[] { "101", "-1", "2.5", "4294967296" })
        {
            try
            {
                _ = ParseTailWaitMs(new Dictionary<string, string> { ["tail-wait-ms"] = invalid });
                throw new InvalidOperationException($"self-test failed: invalid tail-wait timeout {invalid} accepted");
            }
            catch (ArgumentException) { checks++; }
        }

        var options = new Options("private", "private", 24, "abc", 48_000, 2, 16, 100_000, 2, 0, null);
        Require(StrictVerdict(options, "abc", 24, 0, 0, 2, true, 100, 200, 8) == "PASS",
                "exact frame/event receipt passes");
        Require(StrictVerdict(options with { TailWaitMs = 7 }, "abc", 24, 0, 0, 2,
                              true, 100, 220, 8, 0, 70, 110, 120, 190) == "PASS",
                "bounded optional wait without an additional event passes with consistent QPC boundaries");
        Require(StrictVerdict(options with { TailWaitMs = 7 }, "abc", 24, 0, 0, 2,
                              true, 100, 220, 8, 1, 70, 110, 120, 190) == "PASS",
                "bounded optional wait with one additional event passes with consistent QPC boundaries");
        Require(StrictVerdict(options with { TailWaitMs = 7 }, "abc", 24, 0, 0, 2,
                              true, 100, 220, 8, 2, 70, 110, 120, 190) == "FAIL",
                "optional wait cannot count more than one event");
        Require(StrictVerdict(options with { TailWaitMs = 7 }, "abc", 24, 0, 0, 2,
                              true, 100, 220, 8, 0, 70, 110, 120, 180) == "FAIL",
                "optional wait QPC duration must equal its start/end boundary delta");
        Require(StrictVerdict(options, "abc", 16, 0, 0, 2, true, 100, 200, 8) == "FAIL",
                "truncated submission fails");
        Require(StrictVerdict(options, "abc", 24, 1, 0, 2, true, 100, 200, 8) == "FAIL",
                "event timeout fails");
        Require(StrictVerdict(options with { DrainEvents = 12 }, "abc", 24, 0, 0, 12,
                              true, 100, 200, 8) == "PASS",
                "extended drain wakes do not change source frame acceptance");
        Require(StrictVerdict(options with { DrainEvents = 12 }, "abc", 24, 0, 0, 2,
                              true, 100, 200, 8) == "FAIL",
                "incomplete requested drain wakes fail");
        Require(StrictVerdict(options with { DrainEvents = 12 }, "abc", 16, 0, 0, 12,
                              true, 100, 200, 8) == "FAIL",
                "extra drain wakes cannot hide a short source submission");
        Require(StrictVerdict(options, "abc", 24, 0, 1, 2, true, 100, 200, 8) == "FAIL",
                "empty writable event fails");
        Require(StrictVerdict(options, "different", 24, 0, 0, 2, true, 100, 200, 8) == "FAIL",
                "source hash mismatch fails");
        Require(StrictVerdict(options, "abc", 24, 0, 0, 2, false, 100, 200, 8) == "FAIL",
                "missing Start acceptance fails");
        Require(StrictVerdict(options, "abc", 24, 0, 0, 2, true, 200, 200, 8) == "FAIL",
                "invalid QPC interval fails");
        Require(StrictVerdict(options, "abc", 24, 0, 0, 2, true, 100, 200, 7) == "FAIL",
                "nonintegral event-buffer source fails");

        Console.WriteLine(JsonSerializer.Serialize(new
        {
            schema = "utl01-native-wasapi-self-test-1",
            verdict = "PASS",
            assertions = checks,
            audio_stream_opened = false,
            device_enumerated = false,
        }));
        return 0;
    }

    private static void Stage(string message) => Console.Error.WriteLine($"[wasapi-stage] {message}");

    private static long ToMicroseconds(long ticks) =>
        checked((long)Math.Round(ticks * 1_000_000d / Stopwatch.Frequency));

    private static Stats Summarize(List<long> values)
    {
        if (values.Count == 0) return new Stats(0, 0, 0, 0, 0);
        values.Sort();
        long Percentile(double rank) => values[Math.Min(values.Count - 1, (int)Math.Floor((values.Count - 1) * rank))];
        return new Stats(values.Count, Percentile(0.50), Percentile(0.95), Percentile(0.99), values[^1]);
    }

    private static void Release(object? value)
    {
        if (value is not null && Marshal.IsComObject(value))
        {
            try { Marshal.ReleaseComObject(value); } catch { /* best-effort COM teardown */ }
        }
    }

    private static class NativeMethods
    {
        [DllImport("ole32.dll", PreserveSig = true)]
        internal static extern int CoInitializeEx(IntPtr pvReserved, uint dwCoInit);

        [DllImport("ole32.dll")]
        internal static extern void CoUninitialize();
    }

    [StructLayout(LayoutKind.Sequential, Pack = 2)]
    private struct WAVEFORMATEX
    {
        public ushort wFormatTag;
        public ushort nChannels;
        public uint nSamplesPerSec;
        public uint nAvgBytesPerSec;
        public ushort nBlockAlign;
        public ushort wBitsPerSample;
        public ushort cbSize;
    }

    [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IMMDeviceEnumerator
    {
        [PreserveSig] int EnumAudioEndpoints(int dataFlow, uint stateMask, out IntPtr devices);
        [PreserveSig] int GetDefaultAudioEndpoint(int dataFlow, int role, out IntPtr endpoint);
        [PreserveSig] int GetDevice([MarshalAs(UnmanagedType.LPWStr)] string id,
                                    [MarshalAs(UnmanagedType.Interface)] out IMMDevice device);
        [PreserveSig] int RegisterEndpointNotificationCallback(IntPtr client);
        [PreserveSig] int UnregisterEndpointNotificationCallback(IntPtr client);
    }

    [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IMMDevice
    {
        [PreserveSig] int Activate(ref Guid iid, uint clsctx, IntPtr activationParams,
                                   [MarshalAs(UnmanagedType.Interface)] out IAudioClient audioClient);
        [PreserveSig] int OpenPropertyStore(uint access, out IntPtr properties);
        [PreserveSig] int GetId(out IntPtr id);
        [PreserveSig] int GetState(out uint state);
    }

    [ComImport, Guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IAudioClient
    {
        [PreserveSig] int Initialize(int shareMode, uint streamFlags, long bufferDuration, long periodicity,
                                     ref WAVEFORMATEX format, IntPtr audioSessionGuid);
        [PreserveSig] int GetBufferSize(out uint bufferFrames);
        [PreserveSig] int GetStreamLatency(out long latency);
        [PreserveSig] int GetCurrentPadding(out uint paddingFrames);
        [PreserveSig] int IsFormatSupported(int shareMode, ref WAVEFORMATEX format, out IntPtr closestMatch);
        [PreserveSig] int GetMixFormat(out IntPtr deviceFormat);
        [PreserveSig] int GetDevicePeriod(out long defaultPeriod, out long minimumPeriod);
        [PreserveSig] int Start();
        [PreserveSig] int Stop();
        [PreserveSig] int Reset();
        [PreserveSig] int SetEventHandle(IntPtr eventHandle);
        [PreserveSig] int GetService(ref Guid iid, [MarshalAs(UnmanagedType.Interface)] out IAudioRenderClient service);
    }

    [ComImport, Guid("F294ACFC-3146-4483-A7BF-ADDCA7C260E2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IAudioRenderClient
    {
        [PreserveSig] int GetBuffer(uint framesRequested, out IntPtr data);
        [PreserveSig] int ReleaseBuffer(uint framesWritten, uint flags);
    }
}
