#!/usr/bin/env python3
"""Analyze a WASAPI-captured RIFF WAV without converting or resampling it."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import uuid
from pathlib import Path

import numpy as np


def read_riff(path: Path) -> tuple[dict, np.ndarray]:
    raw = path.read_bytes()
    if len(raw) < 12:
        raise ValueError("truncated RIFF header")
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError("expected RIFF/WAVE")
    riff_size = struct.unpack_from("<I", raw, 4)[0]
    riff_end = 8 + riff_size
    if riff_size < 4:
        raise ValueError("invalid RIFF size")
    if riff_end > len(raw):
        raise ValueError(f"truncated RIFF file: header declares {riff_end} bytes, found {len(raw)}")
    if riff_end < len(raw):
        raise ValueError(f"bytes follow declared RIFF boundary: declares {riff_end} bytes, found {len(raw)}")
    offset = 12
    fmt = None
    fmt_chunk = None
    payload = None
    while offset < riff_end:
        if offset + 8 > riff_end:
            raise ValueError("truncated RIFF chunk header")
        chunk_id = raw[offset : offset + 4]
        chunk_size = struct.unpack_from("<I", raw, offset + 4)[0]
        start = offset + 8
        chunk_end = start + chunk_size
        padded_end = chunk_end + (chunk_size & 1)
        label = chunk_id.decode("ascii", errors="replace")
        if chunk_end > riff_end:
            raise ValueError(f"truncated {label!r} chunk: declared end {chunk_end} exceeds RIFF boundary {riff_end}")
        if padded_end > riff_end:
            raise ValueError(f"missing pad byte after odd-sized {label!r} chunk")
        chunk = raw[start:chunk_end]
        if chunk_id == b"fmt ":
            if fmt is not None:
                raise ValueError("duplicate fmt chunk")
            if len(chunk) < 16:
                raise ValueError("truncated fmt chunk")
            fmt = struct.unpack_from("<HHIIHH", chunk)
            fmt_chunk = chunk
        elif chunk_id == b"data":
            if payload is not None:
                raise ValueError("duplicate data chunk")
            payload = chunk
        offset = padded_end
    if offset != riff_end:
        raise ValueError("RIFF chunks do not end at the declared RIFF boundary")
    if fmt is None or payload is None:
        raise ValueError("WAV lacks fmt or data chunk")
    wave_format_tag, channels, rate, byte_rate, block_align, bits = fmt
    encoding = wave_format_tag
    valid_bits = bits
    channel_mask = None
    subformat_guid = None
    if wave_format_tag == 0xFFFE:
        if fmt_chunk is None or len(fmt_chunk) < 40:
            raise ValueError("truncated WAVEFORMATEXTENSIBLE fmt chunk")
        extension_size = struct.unpack_from("<H", fmt_chunk, 16)[0]
        if extension_size < 22 or 18 + extension_size > len(fmt_chunk):
            raise ValueError("invalid WAVEFORMATEXTENSIBLE extension size")
        valid_bits, channel_mask = struct.unpack_from("<HI", fmt_chunk, 18)
        subformat_guid = uuid.UUID(bytes_le=fmt_chunk[24:40])
        pcm_guid = uuid.UUID("00000001-0000-0010-8000-00aa00389b71")
        float_guid = uuid.UUID("00000003-0000-0010-8000-00aa00389b71")
        if subformat_guid == pcm_guid:
            encoding = 1
        elif subformat_guid == float_guid:
            encoding = 3
        else:
            raise ValueError(f"unsupported WAVEFORMATEXTENSIBLE subformat GUID {subformat_guid}")
    if channels < 1 or rate < 1 or block_align < 1:
        raise ValueError("invalid WAV format values")
    if encoding == 1 and bits in (16, 24, 32):
        bytes_per_sample = bits // 8
    elif encoding == 3 and bits == 32:
        bytes_per_sample = 4
    else:
        raise ValueError(f"unsupported WAV format code={encoding}, bits={bits}")
    expected_block_align = channels * bytes_per_sample
    if block_align != expected_block_align:
        raise ValueError(f"invalid block alignment: expected {expected_block_align}, found {block_align}")
    expected_byte_rate = rate * block_align
    if byte_rate != expected_byte_rate:
        raise ValueError(f"invalid byte rate: expected {expected_byte_rate}, found {byte_rate}")
    if len(payload) % block_align:
        raise ValueError("data chunk is not block aligned")
    if not payload:
        raise ValueError("WAV data chunk contains no audio frames")
    if encoding == 3 and bits == 32:
        samples = np.frombuffer(payload, dtype="<f4")
    elif encoding == 1 and bits in (16, 24, 32):
        if bits == 16:
            samples = np.frombuffer(payload, dtype="<i2").astype(np.float64) / 32768.0
        elif bits == 24:
            b = np.frombuffer(payload, dtype=np.uint8).reshape(-1, 3)
            v = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
            v = (v ^ 0x800000) - 0x800000
            samples = v.astype(np.float64) / 8388608.0
        else:
            samples = np.frombuffer(payload, dtype="<i4").astype(np.float64) / 2147483648.0
    if samples.size % channels:
        raise ValueError("sample count is not channel aligned")
    frames = samples.reshape(-1, channels)
    return {
        "formatCode": encoding,
        "waveFormatTag": wave_format_tag,
        "subformatGuid": None if subformat_guid is None else str(subformat_guid),
        "channels": channels,
        "sampleRate": rate,
        "byteRate": byte_rate,
        "blockAlign": block_align,
        "bitsPerSample": bits,
        "validBitsPerSample": valid_bits,
        "channelMask": channel_mask,
        "frameCount": int(frames.shape[0]),
        "durationSeconds": float(frames.shape[0] / rate),
    }, frames


def top_peaks(samples: np.ndarray, rate: int, start: int, count: int, limit: int = 8) -> list[dict]:
    segment = samples[start : start + count]
    if segment.size < 4096:
        return []
    mono = segment.astype(np.float64).mean(axis=1)
    mono -= mono.mean()
    window = np.hanning(mono.size)
    spectrum = np.abs(np.fft.rfft(mono * window))
    freq = np.fft.rfftfreq(mono.size, 1.0 / rate)
    valid = np.where(freq >= 35)[0]
    peaks = []
    for index in valid[np.argpartition(spectrum[valid], -limit)[-limit:]]:
        peaks.append({"frequencyHz": round(float(freq[index]), 2), "relativeMagnitudeDb": round(float(20 * np.log10(max(spectrum[index], 1e-12) / max(spectrum.max(), 1e-12))), 2)})
    return sorted(peaks, key=lambda item: item["relativeMagnitudeDb"], reverse=True)


def find_runs(mask: np.ndarray, rate: int) -> list[dict]:
    edges = np.diff(np.concatenate(([False], mask, [False])).astype(np.int8))
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1)
    return [
        {"startFrame": int(start), "lengthFrames": int(end - start), "startSeconds": round(float(start / rate), 6), "durationMs": round(float((end - start) * 1000.0 / rate), 3)}
        for start, end in zip(starts, ends)
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("wav", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected-seconds", type=float)
    parser.add_argument("--duration-tolerance-ms", type=float, default=10.0)
    args = parser.parse_args()
    if args.expected_seconds is not None and (not math.isfinite(args.expected_seconds) or args.expected_seconds <= 0):
        parser.error("--expected-seconds must be a finite, positive number")
    if not math.isfinite(args.duration_tolerance_ms) or args.duration_tolerance_ms < 0:
        parser.error("--duration-tolerance-ms must be a finite, non-negative number")
    try:
        fmt, frames = read_riff(args.wav)
    except (OSError, ValueError) as exc:
        result = {
            "tool": "analyze_capture.py",
            "toolVersion": "1.2.0",
            "file": args.wav.name,
            "outcome": "FAIL",
            "failure": {"category": "invalid_capture_file", "message": str(exc)},
            "qualification": {
                "fileIntegrity": False,
                "formatParsed": False,
                "finiteSamples": False,
                "nonSilent": False,
                "noFullScaleClipping": False,
                "stereo": False,
                "expectedDurationWithinTolerance": None,
            },
        }
        rendered = json.dumps(result, indent=2)
        if args.output:
            args.output.write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
        raise SystemExit(2)
    if args.expected_seconds is not None:
        expected_frames_float = args.expected_seconds * fmt["sampleRate"]
        if not math.isfinite(expected_frames_float) or expected_frames_float > 0xFFFFFFFF:
            parser.error("--expected-seconds exceeds the frame-count range of a classic RIFF/WAV file")
    finite_mask = np.isfinite(frames)
    safe = np.where(finite_mask, frames, 0.0)
    channel_peak = np.max(np.abs(safe), axis=0)
    channel_rms = np.sqrt(np.mean(safe.astype(np.float64) ** 2, axis=0))
    mono = safe.astype(np.float64).mean(axis=1)
    frame_rms_10ms = []
    stride = max(1, fmt["sampleRate"] // 100)
    for start in range(0, len(mono), stride):
        chunk = mono[start : start + stride]
        if chunk.size:
            frame_rms_10ms.append(float(np.sqrt(np.mean(chunk * chunk))))
    zero_frame_count = int(np.count_nonzero(np.all(safe == 0, axis=1)))
    duplicate_frame_count = int(np.count_nonzero(np.all(safe[1:] == safe[:-1], axis=1))) if len(safe) > 1 else 0
    zero_runs = find_runs(np.all(safe == 0, axis=1), fmt["sampleRate"])
    duplicate_runs = find_runs(np.all(safe[1:] == safe[:-1], axis=1), fmt["sampleRate"]) if len(safe) > 1 else []
    longest_zero_runs = sorted(zero_runs, key=lambda run: run["lengthFrames"], reverse=True)[:10]
    longest_duplicate_runs = sorted(duplicate_runs, key=lambda run: run["lengthFrames"], reverse=True)[:10]
    correlation = None
    if fmt["channels"] == 2 and channel_rms[0] > 0 and channel_rms[1] > 0:
        correlation = float(np.corrcoef(safe[:, 0], safe[:, 1])[0, 1])
    phrase_peaks = []
    for phrase in range(4):
        start = int((phrase + 0.2) * fmt["sampleRate"])
        count = int(0.65 * fmt["sampleRate"])
        if start + count <= len(safe):
            phrase_peaks.append({"phraseIndex": phrase, "topPeaks": top_peaks(safe, fmt["sampleRate"], start, count)})
    expected_frame_count = None
    duration_tolerance_frames = None
    duration_within_tolerance = None
    if args.expected_seconds is not None:
        expected_frame_count = int(round(expected_frames_float))
        tolerance_frames_float = args.duration_tolerance_ms * fmt["sampleRate"] / 1000.0
        duration_tolerance_frames = (
            0xFFFFFFFF
            if not math.isfinite(tolerance_frames_float) or tolerance_frames_float >= 0xFFFFFFFF
            else int(math.ceil(tolerance_frames_float))
        )
        duration_within_tolerance = abs(fmt["frameCount"] - expected_frame_count) <= duration_tolerance_frames
    result = {
        "tool": "analyze_capture.py",
        "toolVersion": "1.2.0",
        "outcome": "FAIL" if duration_within_tolerance is False else "INCONCLUSIVE",
        "outcomeReason": (
            "captured frame count is outside the expected-duration tolerance"
            if duration_within_tolerance is False
            else "WAV analysis does not establish host or source-sequence continuity"
        ),
        "numpyVersion": np.__version__,
        "file": args.wav.name,
        "sha256": hashlib.sha256(args.wav.read_bytes()).hexdigest(),
        **fmt,
        "expectedSeconds": args.expected_seconds,
        "expectedFrameCount": expected_frame_count,
        "durationToleranceMs": args.duration_tolerance_ms,
        "durationToleranceFrames": duration_tolerance_frames,
        "durationErrorMs": None if args.expected_seconds is None else round((fmt["durationSeconds"] - args.expected_seconds) * 1000.0, 3),
        "finiteSampleFraction": float(np.mean(finite_mask)),
        "peakByChannel": [float(v) for v in channel_peak],
        "rmsByChannel": [float(v) for v in channel_rms],
        "clippedSampleCountAtAbsGe0_999": int(np.count_nonzero(np.abs(safe) >= 0.999)),
        "allZeroFrameCount": zero_frame_count,
        "zeroRunCount": len(zero_runs),
        "longestZeroRuns": longest_zero_runs,
        "duplicateAdjacentFrameCount": duplicate_frame_count,
        "duplicateRunCount": len(duplicate_runs),
        "longestDuplicateRuns": longest_duplicate_runs,
        "stereoCorrelation": correlation,
        "window10msRms": {
            "count": len(frame_rms_10ms),
            "min": float(min(frame_rms_10ms, default=0)),
            "median": float(np.median(frame_rms_10ms)) if frame_rms_10ms else 0.0,
            "max": float(max(frame_rms_10ms, default=0)),
        },
        "firstFourOneSecondPhraseSpectra": phrase_peaks,
        "qualification": {
            "fileIntegrity": True,
            "formatParsed": True,
            "finiteSamples": bool(np.all(finite_mask)),
            "nonSilent": bool(np.any(safe != 0)),
            "noFullScaleClipping": bool(np.all(np.abs(safe) < 0.999)),
            "stereo": fmt["channels"] == 2,
            "expectedDurationWithinTolerance": duration_within_tolerance,
        },
    }
    rendered = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    if duration_within_tolerance is False:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
