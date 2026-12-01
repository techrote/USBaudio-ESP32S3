using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;

internal readonly record struct PacketObservation(long sequence, long device_position, long qpc_position,
    int frames, uint flag_mask, long acquisition_ticks, long raw_frame_offset);

internal sealed record PacketTraceReceipt(string schema, bool complete, string outcome, int capacity,
    long observed_packets, int stored_packets, long overflow_packets, long stored_frames,
    long capture_packets, long capture_frames, long stopwatch_frequency,
    string trace_file, string? trace_sha256, string raw_sha256, string? error);

internal sealed class PacketTrace
{
    public const int MaximumCapacity = 1_000_000;
    private readonly PacketObservation[] rows;
    private int used;
    private long observed, storedFrames;

    public PacketTrace(int capacity)
    {
        if (capacity < 1 || capacity > MaximumCapacity) throw new ArgumentOutOfRangeException(nameof(capacity));
        rows = new PacketObservation[capacity];
    }

    // Called only by the capture thread. No file IO, string formatting or allocation here.
    public void Record(long sequence, long devicePosition, long qpcPosition, int frames,
        uint flags, long ticks, long rawOffset)
    {
        observed++;
        if (used == rows.Length) return;
        rows[used++] = new PacketObservation(sequence, devicePosition, qpcPosition, frames, flags, ticks, rawOffset);
        storedFrames += frames;
    }

    public PacketTraceReceipt Write(string path, long capturePackets, long captureFrames,
        string rawHash, string? captureError)
    {
        string? digest = null;
        string? exportError = null;
        try
        {
            // Never overwrite earlier raw trace evidence. All serialization follows capture shutdown.
            using (var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            using (var writer = new StreamWriter(stream, new System.Text.UTF8Encoding(false)))
            {
                writer.NewLine = "\n";
                for (var i = 0; i < used; i++) writer.WriteLine(JsonSerializer.Serialize(rows[i]));
            }
            using var input = File.OpenRead(path);
            digest = Convert.ToHexString(SHA256.HashData(input)).ToLowerInvariant();
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or NotSupportedException)
        {
            exportError = e.GetType().Name + ": " + e.Message;
        }
        var complete = digest is not null && captureError is null && observed > 0 &&
            observed == used && observed == capturePackets && storedFrames == captureFrames;
        return new PacketTraceReceipt("usb-audio-packet-trace-v1", complete,
            complete ? "COMPLETE-RECORDED-ROWS" : "HOLD", rows.Length, observed, used,
            observed - used, storedFrames, capturePackets, captureFrames, Stopwatch.Frequency,
            Path.GetFileName(path), digest, rawHash, exportError ?? captureError);
    }

    public static object SelfCheck()
    {
        var temp = Path.Combine(Path.GetTempPath(), "usb-audio-trace-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(temp);
        try
        {
            var trace = new PacketTrace(2);
            trace.Record(1, 100, 500, 4, 0, 10, 0);
            trace.Record(2, 104, 501, 4, 6, 11, 4);
            var path = Path.Combine(temp, "complete.jsonl");
            var receipt = trace.Write(path, 2, 8, new string('0', 64), null);
            if (!receipt.complete || receipt.stored_packets != 2 || receipt.stored_frames != 8 ||
                File.ReadAllLines(path).Length != 2 || receipt.trace_sha256 is null)
                throw new InvalidDataException("complete trace control");
            using (var doc = JsonDocument.Parse(File.ReadAllLines(path)[1]))
            {
                if (doc.RootElement.GetProperty("flag_mask").GetUInt32() != 6 ||
                    doc.RootElement.GetProperty("acquisition_ticks").GetInt64() != 11)
                    throw new InvalidDataException("raw trace fields");
            }
            if (trace.Write(path, 2, 8, new string('0', 64), null).complete)
                throw new InvalidDataException("overwrite control");
            trace.Record(3, 108, 502, 4, 0, 12, 8);
            var overflow = trace.Write(Path.Combine(temp, "overflow.jsonl"), 3, 12, new string('0', 64), null);
            if (overflow.complete || overflow.overflow_packets != 1 || overflow.stored_frames != 8)
                throw new InvalidDataException("overflow control");
            var empty = new PacketTrace(1).Write(Path.Combine(temp, "empty.jsonl"), 0, 0, new string('0', 64), null);
            if (empty.complete) throw new InvalidDataException("empty control");
            return new { outcome = "PASS", cases = 5, hardwareAccessed = false };
        }
        finally { Directory.Delete(temp, true); }
    }
}
