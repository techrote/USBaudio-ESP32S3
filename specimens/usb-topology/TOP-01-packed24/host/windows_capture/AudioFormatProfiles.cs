using System.Runtime.InteropServices;
using NAudio.Wave;

internal static class AudioFormatProfiles
{
    public const int SampleRate = 48_000;
    public const int Channels = 2;
    private const int ExtensibleFormatTag = 0xFFFE;
    private const int ExtensibleExtraBytes = 22;
    private const int StereoChannelMask = 0x3; // SPEAKER_FRONT_LEFT | SPEAKER_FRONT_RIGHT
    private static readonly Guid PcmSubFormat = new("00000001-0000-0010-8000-00aa00389b71");

    public static WaveFormat Create(string profile) => profile switch
    {
        "pcm16" => new WaveFormat(SampleRate, 16, Channels),
        "pcm16-extensible" => new WaveFormatExtensible(SampleRate, 16, Channels),
        "pcm24-packed" => new WaveFormat(SampleRate, 24, Channels),
        "pcm24-in-32" => CreatePcm24In32(),
        _ => throw new ArgumentException($"Unsupported fixed audio format profile '{profile}'.", nameof(profile)),
    };

    public static bool IsPcm24(string profile) => profile is "pcm24-packed" or "pcm24-in-32";

    public static (string Profile, WaveFormat Format)[] ProbeFormats(WaveFormat mixFormat) =>
    [
        ("mix", mixFormat),
        ("pcm16", Create("pcm16")),
        ("pcm16-extensible", Create("pcm16-extensible")),
        ("pcm24-packed", Create("pcm24-packed")),
        ("pcm24-in-32", Create("pcm24-in-32")),
    ];

    public static object Describe(string profile, WaveFormat format)
    {
        var fields = ReadDescriptor(Serialize(format));
        return new
        {
            profile,
            format = format.ToString(),
            formatTag = $"0x{fields.FormatTag:X4}",
            subFormat = fields.SubFormat?.ToString(),
            sampleRate = fields.SampleRate,
            channels = fields.Channels,
            containerBitsPerSample = fields.ContainerBitsPerSample,
            validBitsPerSample = fields.ValidBitsPerSample,
            channelMask = fields.ChannelMask is null ? null : $"0x{fields.ChannelMask.Value:X8}",
            blockAlign = fields.BlockAlign,
            averageBytesPerSecond = fields.AverageBytesPerSecond,
        };
    }

    public static AudioFormatSelfCheck SelfCheck()
    {
        var packed = Create("pcm24-packed");
        var packedBytes = Serialize(packed);
        var packedFields = ReadDescriptor(packedBytes);

        var padded = Create("pcm24-in-32");
        var paddedBytes = Serialize(padded);
        var paddedFields = ReadDescriptor(paddedBytes);
        var reparsed = FromWaveFormatExtensibleBytes(paddedBytes);
        var roundTripBytes = Serialize(reparsed);

        var checks = new Dictionary<string, bool>
        {
            ["packed24_is_pcm_tag"] = packedFields.FormatTag == (int)WaveFormatEncoding.Pcm,
            ["packed24_uses_24_bit_samples"] = packedFields.ContainerBitsPerSample == 24 && packedFields.ValidBitsPerSample == 24,
            ["packed24_stereo_block_align_is_6"] = packedFields.Channels == 2 && packedFields.BlockAlign == 6,
            ["packed24_rate_is_48000"] = packedFields.SampleRate == SampleRate && packedFields.AverageBytesPerSecond == SampleRate * 6,
            ["padded24_is_extensible_pcm"] = paddedFields.FormatTag == ExtensibleFormatTag && paddedFields.SubFormat == PcmSubFormat,
            ["padded24_uses_24_valid_bits_in_32_bit_slots"] = paddedFields.ContainerBitsPerSample == 32 && paddedFields.ValidBitsPerSample == 24,
            ["padded24_stereo_block_align_is_8"] = paddedFields.Channels == 2 && paddedFields.BlockAlign == 8,
            ["padded24_channel_mask_is_stereo"] = paddedFields.ChannelMask == StereoChannelMask,
            ["padded24_round_trip_preserves_wfx_and_40_byte_format_chunk"] =
                ExtractWaveFormatBytes(paddedBytes).Length == 40 && paddedBytes.SequenceEqual(roundTripBytes),
        };

        return new AudioFormatSelfCheck(
            checks.Values.All(value => value) ? "PASS" : "FAIL",
            Describe("pcm24-packed", packed),
            Describe("pcm24-in-32", padded),
            checks);
    }

    private static WaveFormatExtensible CreatePcm24In32()
    {
        using var stream = new MemoryStream(40);
        using (var writer = new BinaryWriter(stream, System.Text.Encoding.UTF8, leaveOpen: true))
        {
            writer.Write((ushort)ExtensibleFormatTag);
            writer.Write((ushort)Channels);
            writer.Write(SampleRate);
            writer.Write(SampleRate * Channels * sizeof(int));
            writer.Write((ushort)(Channels * sizeof(int)));
            writer.Write((ushort)32);
            writer.Write((ushort)ExtensibleExtraBytes);
            writer.Write((ushort)24);
            writer.Write((uint)StereoChannelMask);
            writer.Write(PcmSubFormat.ToByteArray());
        }

        return FromWaveFormatExtensibleBytes(stream.ToArray());
    }

    private static WaveFormatExtensible FromWaveFormatExtensibleBytes(byte[] formatBytes)
    {
        formatBytes = ExtractWaveFormatBytes(formatBytes);
        if (formatBytes.Length != 40)
            throw new InvalidDataException($"A stereo WAVEFORMATEXTENSIBLE PCM24-in-32 descriptor must be 40 bytes, got {formatBytes.Length}.");

        var pointer = Marshal.AllocHGlobal(formatBytes.Length);
        try
        {
            Marshal.Copy(formatBytes, 0, pointer, formatBytes.Length);
            return WaveFormat.MarshalFromPtr(pointer) as WaveFormatExtensible
                ?? throw new InvalidDataException("NAudio did not parse the padded PCM24 profile as WAVEFORMATEXTENSIBLE.");
        }
        finally
        {
            Marshal.FreeHGlobal(pointer);
        }
    }

    private static byte[] Serialize(WaveFormat format)
    {
        using var stream = new MemoryStream();
        using (var writer = new BinaryWriter(stream, System.Text.Encoding.UTF8, leaveOpen: true))
            format.Serialize(writer);
        return stream.ToArray();
    }

    private static byte[] ExtractWaveFormatBytes(byte[] serialized)
    {
        // NAudio's Serialize writes the RIFF fmt chunk size before WAVEFORMATEX.
        if (serialized.Length >= sizeof(int) && BitConverter.ToInt32(serialized, 0) == serialized.Length - sizeof(int))
            return serialized.AsSpan(sizeof(int)).ToArray();
        return serialized;
    }

    private static FormatFields ReadDescriptor(byte[] bytes)
    {
        bytes = ExtractWaveFormatBytes(bytes);
        using var stream = new MemoryStream(bytes, writable: false);
        using var reader = new BinaryReader(stream);
        var formatTag = reader.ReadUInt16();
        var channels = reader.ReadUInt16();
        var sampleRate = reader.ReadInt32();
        var averageBytesPerSecond = reader.ReadInt32();
        var blockAlign = reader.ReadUInt16();
        var containerBitsPerSample = reader.ReadUInt16();
        var extraBytes = reader.ReadUInt16();
        var validBitsPerSample = containerBitsPerSample;
        uint? channelMask = null;
        Guid? subFormat = null;

        if (formatTag == ExtensibleFormatTag)
        {
            if (extraBytes < ExtensibleExtraBytes || stream.Length - stream.Position < ExtensibleExtraBytes)
                throw new InvalidDataException("The serialized extensible format does not contain its complete 22-byte extension.");
            validBitsPerSample = reader.ReadUInt16();
            channelMask = reader.ReadUInt32();
            subFormat = new Guid(reader.ReadBytes(16));
        }

        return new FormatFields(formatTag, channels, sampleRate, averageBytesPerSecond, blockAlign,
            containerBitsPerSample, validBitsPerSample, channelMask, subFormat);
    }

    private sealed record FormatFields(
        int FormatTag,
        int Channels,
        int SampleRate,
        int AverageBytesPerSecond,
        int BlockAlign,
        int ContainerBitsPerSample,
        int ValidBitsPerSample,
        uint? ChannelMask,
        Guid? SubFormat);
}

internal sealed record AudioFormatSelfCheck(
    string Outcome,
    object Packed24,
    object Padded24In32,
    IReadOnlyDictionary<string, bool> Checks);
