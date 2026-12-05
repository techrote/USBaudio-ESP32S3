#!/usr/bin/env python3
"""UTL-01 sequence generator, WASAPI recorder and PCM continuity oracle."""

from __future__ import annotations

import argparse
import array
import datetime as dt
import hashlib
import json
import math
import os
import platform
import queue
import random
import struct
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Iterable

RATE = 48_000
CHANNELS = 2
SAMPLE_WIDTH = 2
FRAME_BYTES = CHANNELS * SAMPLE_WIDTH
SEQ_MASK = 0x0FFFFFFF
SEQ_MODULUS = 0x10000000
SEQ_HALF = 0x08000000
LANE_MASK = 0x3FFF
LANE_CENTER = 8192
MAX_STARTUP_SILENCE_FRAMES = RATE
REORDER_WINDOW_FRAMES = 256


def encode_frame(sequence: int) -> tuple[int, int]:
    sequence &= SEQ_MASK
    left = (sequence & LANE_MASK) - LANE_CENTER
    right_code = (sequence >> 14) & LANE_MASK
    right = right_code - LANE_CENTER
    if right >= 0:
        right += 1
    return left, right


def encode_pcm(sequence: int) -> bytes:
    return struct.pack("<hh", *encode_frame(sequence))


def decode_frame(left: int, right: int) -> int | None:
    """Decode only canonical lanes; None marks exact silence or corruption."""
    if not (-LANE_CENTER <= left <= LANE_CENTER - 1):
        return None
    if not (-LANE_CENTER <= right <= LANE_CENTER) or right == 0:
        return None
    left_code = left + LANE_CENTER
    right_code = right + LANE_CENTER if right < 0 else right + LANE_CENTER - 1
    return left_code | (right_code << 14)


def pcm_block(first_sequence: int, frames: int) -> bytes:
    return b"".join(encode_pcm(first_sequence + offset) for offset in range(frames))


class SequenceAnalyzer:
    """Incremental, bounded-memory continuity tracker for interleaved PCM16."""

    def __init__(self) -> None:
        self.frames = 0
        self.indexed_frames = 0
        self.startup_silence_frames = 0
        self.startup_prefill_exceeded_frames = 0
        self.invalid_codeword_frames = 0
        self.sequence_mismatch_frames = 0
        self.forward_gap_frames = 0
        self.late_arrival_frames = 0
        self.missing_frames = 0
        self.duplicated_frames = 0
        self.reordered_frames = 0
        self.wraps = 0
        self.first_sequence: int | None = None
        self.last_sequence: int | None = None
        self.expected_sequence: int | None = None
        self.pending_gap_sequences: list[int | None] = [None] * REORDER_WINDOW_FRAMES
        self.seen_sequences: list[int | None] = [None] * REORDER_WINDOW_FRAMES
        self.peak = 0
        self.sum_squares = 0

    def update(self, pcm: bytes | bytearray | memoryview) -> None:
        if len(pcm) % FRAME_BYTES:
            raise ValueError("PCM byte count is not aligned to a stereo PCM16 frame")
        for left, right in struct.iter_unpack("<hh", pcm):
            self.frames += 1
            self.peak = max(self.peak, abs(left), abs(right))
            self.sum_squares += left * left + right * right
            sequence = decode_frame(left, right)
            if sequence is None:
                if self.expected_sequence is None and left == 0 and right == 0:
                    if self.startup_silence_frames < MAX_STARTUP_SILENCE_FRAMES:
                        self.startup_silence_frames += 1
                    else:
                        self.startup_prefill_exceeded_frames += 1
                        self.invalid_codeword_frames += 1
                else:
                    self.invalid_codeword_frames += 1
                    if self.expected_sequence is not None:
                        self.sequence_mismatch_frames += 1
                        self.expected_sequence = (self.expected_sequence + 1) & SEQ_MASK
                continue

            self.indexed_frames += 1
            if self.expected_sequence is None:
                self.first_sequence = sequence
                self.last_sequence = sequence
                self.expected_sequence = (sequence + 1) & SEQ_MASK
                self.seen_sequences[sequence % REORDER_WINDOW_FRAMES] = sequence
                continue

            forward = (sequence - self.expected_sequence) & SEQ_MASK
            if forward == 0:
                if self.last_sequence is not None and sequence < self.last_sequence:
                    self.wraps += 1
                self.last_sequence = sequence
                self.expected_sequence = (sequence + 1) & SEQ_MASK
                self.seen_sequences[sequence % REORDER_WINDOW_FRAMES] = sequence
            elif forward < SEQ_HALF:
                self.sequence_mismatch_frames += 1
                self.forward_gap_frames += forward
                self.missing_frames += forward
                first_pending = max(0, forward - REORDER_WINDOW_FRAMES)
                for offset in range(first_pending, forward):
                    missing_sequence = (self.expected_sequence + offset) & SEQ_MASK
                    self.pending_gap_sequences[missing_sequence % REORDER_WINDOW_FRAMES] = missing_sequence
                if self.last_sequence is not None and sequence < self.last_sequence:
                    self.wraps += 1
                self.last_sequence = sequence
                self.expected_sequence = (sequence + 1) & SEQ_MASK
                self.seen_sequences[sequence % REORDER_WINDOW_FRAMES] = sequence
            else:
                self.sequence_mismatch_frames += 1
                backward = (self.expected_sequence - sequence) & SEQ_MASK
                if backward < REORDER_WINDOW_FRAMES:
                    slot = sequence % REORDER_WINDOW_FRAMES
                    if self.seen_sequences[slot] == sequence:
                        self.duplicated_frames += 1
                    else:
                        self.reordered_frames += 1
                        if self.pending_gap_sequences[slot] == sequence:
                            self.pending_gap_sequences[slot] = None
                            if self.missing_frames:
                                self.missing_frames -= 1
                            self.late_arrival_frames += 1
                        self.seen_sequences[slot] = sequence
                else:
                    self.reordered_frames += 1

    def result(self, minimum_frames: int = 1) -> dict[str, object]:
        rms = math.sqrt(self.sum_squares / (self.frames * CHANNELS)) if self.frames else 0.0
        errors = (
            self.sequence_mismatch_frames + self.missing_frames
            + self.duplicated_frames + self.reordered_frames
            + self.invalid_codeword_frames + self.startup_prefill_exceeded_frames
        )
        if errors:
            verdict = "FAIL"
            reason = "sequence or PCM integrity errors were observed"
        elif self.indexed_frames == 0 and self.frames:
            verdict = "FAIL"
            reason = "capture contains no indexed sequence frames"
        elif self.indexed_frames < minimum_frames:
            verdict = "INCONCLUSIVE"
            reason = f"capture has {self.indexed_frames} indexed frames; {minimum_frames} required"
        elif self.frames == 0:
            verdict = "FAIL"
            reason = "capture contains no frames"
        else:
            verdict = "PASS"
            reason = "all captured frames form a valid contiguous indexed sequence"
        return {
            "verdict": verdict,
            "reason": reason,
            "frames": self.frames,
            "indexed_sequence_frames": self.indexed_frames,
            "startup_silence_frames": self.startup_silence_frames,
            "startup_prefill_exceeded_frames": self.startup_prefill_exceeded_frames,
            "invalid_codeword_frames": self.invalid_codeword_frames,
            "sequence_mismatch_frames": self.sequence_mismatch_frames,
            "forward_gap_frames": self.forward_gap_frames,
            "late_arrival_frames": self.late_arrival_frames,
            "missing_frames": self.missing_frames,
            "duplicated_frames": self.duplicated_frames,
            "reordered_frames": self.reordered_frames,
            "sequence_wraps": self.wraps,
            "first_sequence": self.first_sequence,
            "last_sequence": self.last_sequence,
            "peak_pcm16": self.peak,
            "rms_pcm16": round(rms, 6),
        }


def write_sequence_wave(path: Path, frames: int, first_sequence: int = 0, chunk_frames: int = 4096) -> str:
    if frames <= 0:
        raise ValueError("frames must be positive")
    if chunk_frames <= 0:
        raise ValueError("chunk_frames must be positive")
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with wave.open(str(path), "wb") as output:
        output.setnchannels(CHANNELS)
        output.setsampwidth(SAMPLE_WIDTH)
        output.setframerate(RATE)
        position = 0
        while position < frames:
            count = min(chunk_frames, frames - position)
            block = pcm_block(first_sequence + position, count)
            output.writeframesraw(block)
            digest.update(block)
            position += count
    return digest.hexdigest()


def _riff_data_layout(
    path: Path,
) -> tuple[int | None, int | None, int | None, dict[str, int | str] | None, list[str]]:
    """Parse one supported PCM format and the single RIFF data chunk."""
    errors: list[str] = []
    try:
        file_size = path.stat().st_size
        with path.open("rb") as stream:
            header = stream.read(12)
            if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"WAVE":
                return None, None, None, None, ["invalid or unsupported RIFF/WAVE header"]
            riff_size = struct.unpack_from("<I", header, 4)[0]
            riff_end = riff_size + 8
            if riff_end != file_size:
                errors.append(f"RIFF declares {riff_end} bytes but file contains {file_size}")
            limit = min(riff_end, file_size)
            position = 12
            data_offset = None
            data_size = None
            declared_data_size = None
            fmt_info: dict[str, int | str] | None = None
            fmt_seen = False
            while position + 8 <= limit:
                stream.seek(position)
                chunk_header = stream.read(8)
                if len(chunk_header) != 8:
                    errors.append("truncated RIFF chunk header")
                    break
                chunk_id = chunk_header[:4]
                chunk_size = struct.unpack_from("<I", chunk_header, 4)[0]
                payload = position + 8
                available = max(0, min(chunk_size, file_size - payload, limit - payload))
                if available != chunk_size:
                    errors.append(f"truncated {chunk_id.decode('ascii', 'replace')} chunk")
                if chunk_id == b"fmt ":
                    if fmt_seen:
                        errors.append("multiple WAV fmt chunks are not supported")
                    fmt_seen = True
                    if available < 16:
                        errors.append("WAV fmt chunk is shorter than the WAVEFORMAT base")
                    elif fmt_info is None:
                        stream.seek(payload)
                        # The accepted base and extensible PCM layouts use at
                        # most 40 bytes; do not allocate an attacker-sized fmt chunk.
                        fmt = stream.read(min(available, 40))
                        tag, channels, rate, byte_rate, block_align, bits = struct.unpack_from(
                            "<HHIIHH", fmt, 0
                        )
                        fmt_info = {
                            "format_tag": tag,
                            "channels": channels,
                            "sample_rate_hz": rate,
                            "byte_rate": byte_rate,
                            "block_align": block_align,
                            "container_bits_per_sample": bits,
                            "format": "classic PCM" if tag == 1 else "unsupported",
                        }
                        if tag == 0xFFFE:
                            fmt_info["format"] = "WAVE_FORMAT_EXTENSIBLE"
                            if chunk_size < 40 or available < 40:
                                errors.append("WAVE_FORMAT_EXTENSIBLE fmt chunk is shorter than 40 bytes")
                            else:
                                extension_size, valid_bits, channel_mask = struct.unpack_from("<HHI", fmt, 16)
                                subformat = fmt[24:40]
                                fmt_info.update(
                                    valid_bits_per_sample=valid_bits,
                                    channel_mask=channel_mask,
                                    extensible_subformat=subformat.hex(),
                                )
                                if extension_size < 22 or 18 + extension_size != chunk_size:
                                    errors.append("WAVE_FORMAT_EXTENSIBLE extension size disagrees with fmt chunk")
                                if subformat != bytes.fromhex("0100000000001000800000aa00389b71"):
                                    errors.append("WAVE_FORMAT_EXTENSIBLE subtype must be integer PCM")
                                if valid_bits != 16:
                                    errors.append("WAVE_FORMAT_EXTENSIBLE valid bits must be 16")
                                if channel_mask not in (0, 0x00000003):
                                    errors.append("WAVE_FORMAT_EXTENSIBLE channel mask must be stereo FL/FR or unspecified")
                        elif tag == 1:
                            if chunk_size == 18 and available >= 18:
                                extension_size = struct.unpack_from("<H", fmt, 16)[0]
                                if extension_size != 0:
                                    errors.append("classic PCM WAVEFORMATEX extension must be empty")
                            elif chunk_size != 16:
                                errors.append("classic PCM fmt chunk must be 16 bytes or empty-extension WAVEFORMATEX")
                        else:
                            errors.append(f"WAV format tag is {tag}; integer PCM is required")

                        if channels != CHANNELS:
                            errors.append(f"WAV fmt declares {channels} channels; stereo is required")
                        if rate != RATE:
                            errors.append(f"WAV fmt declares {rate} Hz; {RATE} Hz is required")
                        expected_byte_rate = RATE * FRAME_BYTES
                        if byte_rate != expected_byte_rate:
                            errors.append(
                                f"WAV fmt byte rate is {byte_rate}; {expected_byte_rate} bytes/second is required"
                            )
                        if block_align != FRAME_BYTES:
                            errors.append(f"WAV fmt block alignment is {block_align}; {FRAME_BYTES} is required")
                        if bits != 16:
                            errors.append(f"WAV fmt declares {bits}-bit samples; PCM16 is required")
                elif chunk_id == b"data":
                    if fmt_info is None:
                        errors.append("WAV data chunk appears before its fmt chunk")
                    if data_offset is not None:
                        errors.append("multiple WAV data chunks are not supported")
                    else:
                        data_offset = payload
                        data_size = available
                        declared_data_size = chunk_size
                position = payload + chunk_size + (chunk_size & 1)
                if position > limit:
                    break
            if position != riff_end:
                errors.append("RIFF chunk layout does not end at the declared boundary")
            if fmt_info is None:
                errors.append("WAV fmt chunk is missing")
            if data_offset is None or data_size is None:
                errors.append("WAV data chunk is missing")
            return data_offset, data_size, declared_data_size, fmt_info, errors
    except OSError as error:
        return None, None, None, None, [f"cannot read WAV: {error}"]


def analyze_wave(path: Path, minimum_frames: int) -> dict[str, object]:
    tracker = SequenceAnalyzer()
    structural_errors: list[str] = []
    declared_frames = 0
    actual_bytes = 0
    data_offset, data_size, declared_data_size, fmt_info, layout_errors = _riff_data_layout(path)
    structural_errors.extend(layout_errors)
    if declared_data_size is not None:
        declared_frames = declared_data_size // FRAME_BYTES
        if declared_data_size % FRAME_BYTES:
            structural_errors.append("WAV data chunk ends with a partial stereo frame")
    if data_offset is not None and data_size is not None:
        with path.open("rb") as pcm_file:
            pcm_file.seek(data_offset)
            remaining_bytes = data_size
            while remaining_bytes:
                data = pcm_file.read(min(32768, remaining_bytes))
                if not data:
                    break
                actual_bytes += len(data)
                complete_bytes = len(data) - (len(data) % FRAME_BYTES)
                if complete_bytes:
                    tracker.update(data[:complete_bytes])
                if complete_bytes != len(data):
                    structural_errors.append("capture ends with a partial stereo frame")
                remaining_bytes -= len(data)

    if declared_data_size is not None and actual_bytes != declared_data_size:
        structural_errors.append(
            f"WAV data chunk declares {declared_data_size} bytes but contains {actual_bytes}"
        )

    actual_frames = actual_bytes // FRAME_BYTES
    if actual_frames != declared_frames:
        structural_errors.append(f"WAV declares {declared_frames} frames but contains {actual_frames}")
    result = tracker.result(minimum_frames)
    result.update(
        {
            "path": path.name,
            "sample_rate_hz": RATE,
            "channels": CHANNELS,
            "sample_format": "signed PCM16 little-endian",
            "wave_format": fmt_info,
            "declared_frames": declared_frames,
            "structural_errors": structural_errors,
        }
    )
    if structural_errors:
        result["verdict"] = "FAIL"
        result["reason"] = "; ".join(structural_errors)
    return result


def _paths_alias(first: Path, second: Path) -> bool:
    """Detect identical paths and existing hard links before writing evidence."""
    first = Path(first)
    second = Path(second)
    if os.path.normcase(str(first.resolve(strict=False))) == os.path.normcase(
        str(second.resolve(strict=False))
    ):
        return True
    try:
        return first.exists() and second.exists() and os.path.samefile(first, second)
    except OSError:
        return False


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _load_sounddevice():
    try:
        import sounddevice as sd
    except ImportError as error:
        raise RuntimeError(
            "Live WASAPI capture needs the pinned host dependency: "
            "python -m pip install -r host/requirements-windows.txt"
        ) from error
    return sd


def list_devices() -> int:
    sd = _load_sounddevice()
    hostapis = sd.query_hostapis()
    devices = sd.query_devices()
    rows = []
    for index, device in enumerate(devices):
        rows.append(
            {
                "index": index,
                "name": device["name"],
                "host_api": hostapis[device["hostapi"]]["name"],
                "max_input_channels": device["max_input_channels"],
                "max_output_channels": device["max_output_channels"],
                "default_samplerate": device["default_samplerate"],
            }
        )
    print(json.dumps(rows, indent=2))
    return 0


def _device_info(sd, index: int, direction: str) -> dict[str, object]:
    info = sd.query_devices(index)
    host_api = sd.query_hostapis(info["hostapi"])["name"]
    maximum = int(info["max_input_channels" if direction == "input" else "max_output_channels"])
    if maximum < CHANNELS:
        raise ValueError(f"selected {direction} device {index} has only {maximum} channel(s)")
    return {
        "index": index,
        "name": info["name"],
        "host_api": host_api,
        "max_input_channels": int(info["max_input_channels"]),
        "max_output_channels": int(info["max_output_channels"]),
        "default_samplerate": float(info["default_samplerate"]),
    }


def _open_wasapi_stream(sd, input_device, output_device, extra, block_frames, latency):
    """Create a blocking input or duplex stream; PortAudio pairs input first."""
    settings = (extra, extra) if output_device is not None else extra
    common = {
        "samplerate": RATE,
        "blocksize": block_frames,
        "dtype": "int16",
        "latency": latency,
        "extra_settings": settings,
    }
    if output_device is None:
        return sd.RawInputStream(device=input_device, channels=CHANNELS, **common)
    return sd.RawStream(
        device=(input_device, output_device),
        channels=(CHANNELS, CHANNELS),
        **common,
    )


def record(args: argparse.Namespace) -> int:
    sd = _load_sounddevice()
    if platform.system() != "Windows":
        raise RuntimeError("the live recorder is Windows-only; use generate/analyze/selftest elsewhere")
    input_info = _device_info(sd, args.input_device, "input")
    output_info = _device_info(sd, args.output_device, "output") if args.output_device is not None else None
    if output_info is None and args.source_output:
        raise ValueError("source-output requires an explicitly selected playback output-device")
    if "WASAPI" not in input_info["host_api"].upper():
        raise ValueError("capture device must be selected from the WASAPI host API")
    if output_info is not None and "WASAPI" not in str(output_info["host_api"]).upper():
        raise ValueError("playback device must be selected from the WASAPI host API")

    extra = sd.WasapiSettings(
        exclusive=args.mode == "exclusive",
        auto_convert=args.mode == "shared",
        explicit_sample_format=args.mode == "exclusive",
    )
    sd.check_input_settings(
        device=args.input_device,
        channels=CHANNELS,
        dtype="int16",
        samplerate=RATE,
        extra_settings=extra,
    )
    if output_info is not None:
        sd.check_output_settings(
            device=args.output_device,
            channels=CHANNELS,
            dtype="int16",
            samplerate=RATE,
            extra_settings=extra,
        )

    total_frames = int(round(args.duration * RATE))
    if total_frames <= 0:
        raise ValueError("duration must be greater than zero")
    if args.block_frames < 48 or args.block_frames > RATE:
        raise ValueError("block-frames must be between 48 and 48000")

    capture_path = Path(args.output).resolve()
    receipt_path = Path(args.receipt).resolve() if args.receipt else capture_path.with_suffix(".json")
    source_path = Path(args.source_output).resolve() if args.source_output else None
    if output_info is not None and args.keep_source and source_path is None:
        source_path = capture_path.with_name(capture_path.stem + ".tx.wav")
    artifact_paths = [capture_path, receipt_path] + ([source_path] if source_path else [])
    if any(_paths_alias(artifact_paths[i], artifact_paths[j])
           for i in range(len(artifact_paths)) for j in range(i + 1, len(artifact_paths))):
        raise ValueError("capture, source and receipt paths must be distinct")

    capture_path.parent.mkdir(parents=True, exist_ok=True)
    if source_path:
        source_path.parent.mkdir(parents=True, exist_ok=True)
    capture_tracker = SequenceAnalyzer()
    captured_frames = 0
    capture_written_frames = 0
    source_written_frames = 0
    evidence_queue_overflows = 0
    input_overflows = 0
    output_underflows = 0
    source_digest = hashlib.sha256()
    audio_latency = None
    stream_errors: list[str] = []
    loop_service_us = array.array("I")
    loop_service_observations = 0
    loop_service_max_us = 0
    loop_service_rng = random.Random(0x55544C31)
    started_utc = _utc_now()
    started_ns = time.perf_counter_ns()
    next_sequence = args.start_sequence & SEQ_MASK
    evidence_queue: queue.Queue[tuple[bytes | None, bytes] | None] = queue.Queue(maxsize=16)

    def evidence_writer() -> None:
        nonlocal capture_written_frames, source_written_frames
        capture_wav = None
        source_wav = None
        try:
            capture_wav = wave.open(str(capture_path), "wb")
            capture_wav.setnchannels(CHANNELS)
            capture_wav.setsampwidth(SAMPLE_WIDTH)
            capture_wav.setframerate(RATE)
            if source_path:
                source_wav = wave.open(str(source_path), "wb")
                source_wav.setnchannels(CHANNELS)
                source_wav.setsampwidth(SAMPLE_WIDTH)
                source_wav.setframerate(RATE)
        except Exception as error:
            stream_errors.append(f"evidence writer open {type(error).__name__}: {error}")

        while True:
            item = evidence_queue.get()
            if item is None:
                break
            tx, rx = item
            try:
                if source_wav is not None and tx is not None:
                    source_wav.writeframesraw(tx)
                    source_written_frames += len(tx) // FRAME_BYTES
                if capture_wav is not None:
                    capture_wav.writeframesraw(rx)
                    complete_bytes = len(rx) - (len(rx) % FRAME_BYTES)
                    if complete_bytes:
                        capture_tracker.update(rx[:complete_bytes])
                    if complete_bytes != len(rx):
                        stream_errors.append("evidence writer received a partial stereo frame")
                    capture_written_frames += len(rx) // FRAME_BYTES
            except Exception as error:
                stream_errors.append(f"evidence writer {type(error).__name__}: {error}")

        for evidence_file in (source_wav, capture_wav):
            if evidence_file is not None:
                try:
                    evidence_file.close()
                except Exception as error:
                    stream_errors.append(f"evidence writer close {type(error).__name__}: {error}")

    writer_thread = threading.Thread(target=evidence_writer, name="utl01-evidence-writer", daemon=True)
    writer_thread.start()

    try:
        with _open_wasapi_stream(
            sd, args.input_device, args.output_device, extra,
            args.block_frames, args.latency,
        ) as stream:
            audio_latency = stream.latency
            remaining = total_frames
            while remaining:
                loop_started_ns = time.perf_counter_ns()
                count = min(args.block_frames, remaining)
                tx = None
                if output_info is not None:
                    tx = pcm_block(next_sequence, count)
                    source_digest.update(tx)
                    output_underflows += int(bool(stream.write(tx)))
                    next_sequence = (next_sequence + count) & SEQ_MASK
                input_data, overflowed = stream.read(count)
                input_overflows += int(bool(overflowed))
                raw = bytes(input_data)
                actual = len(raw) // FRAME_BYTES
                captured_frames += actual
                remaining -= count
                try:
                    evidence_queue.put_nowait((tx, raw))
                except queue.Full:
                    evidence_queue_overflows += 1
                service_us = (time.perf_counter_ns() - loop_started_ns) // 1000
                loop_service_observations += 1
                loop_service_max_us = max(loop_service_max_us, service_us)
                if len(loop_service_us) < 65536:
                    loop_service_us.append(service_us)
                else:
                    replacement = loop_service_rng.randrange(loop_service_observations)
                    if replacement < len(loop_service_us):
                        loop_service_us[replacement] = service_us
                if args.progress and captured_frames and captured_frames % (RATE * 5) < count:
                    print(f"captured {captured_frames}/{total_frames} frames", file=sys.stderr)
    except Exception as error:
        stream_errors.append(f"{type(error).__name__}: {error}")
    finally:
        evidence_queue.put(None)
        writer_thread.join()

    ended_ns = time.perf_counter_ns()
    ended_utc = _utc_now()
    elapsed_seconds = (ended_ns - started_ns) / 1_000_000_000
    sorted_loop_service = sorted(loop_service_us)

    def percentile(values: list[int], fraction: float) -> int | None:
        if not values:
            return None
        index = min(len(values) - 1, int((len(values) - 1) * fraction))
        return values[index]

    sample_result = capture_tracker.result(args.minimum_frames)
    exact_frames = captured_frames == total_frames
    exact_saved_capture = capture_written_frames == captured_frames
    exact_saved_source = source_path is None or source_written_frames == total_frames
    host_flags_clear = input_overflows == 0 and output_underflows == 0
    if (
        stream_errors or not exact_frames or not exact_saved_capture
        or not exact_saved_source or not host_flags_clear or evidence_queue_overflows
    ):
        verdict = "FAIL"
        reason = "stream/evidence error, frame-count mismatch, queue overflow, input overflow, or output underflow"
    elif sample_result["verdict"] == "PASS":
        if output_info is None:
            verdict = "PASS"
            reason = "capture-only indexed sequence was contiguous with no host input overflow"
        else:
            verdict = "INCONCLUSIVE"
            reason = (
                "capture sequence and PortAudio flags passed; firmware playback-sink counters "
                "are not exposed to this host tool"
            )
    elif (
        args.mode == "shared"
        and sample_result["indexed_sequence_frames"] > 0
        and sample_result["invalid_codeword_frames"] > 0
        and not (sample_result["missing_frames"] or sample_result["duplicated_frames"]
                 or sample_result["reordered_frames"] or sample_result["startup_prefill_exceeded_frames"])
    ):
        verdict = "INCONCLUSIVE"
        reason = (
            "exact PCM sequence decoding failed; shared-mode conversion is a possible cause, "
            "but its contribution is not isolated"
        )
    else:
        verdict = str(sample_result["verdict"])
        reason = str(sample_result["reason"])

    receipt = {
        "schema": "utl01-windows-receipt-1",
        "verdict": verdict,
        "reason": reason,
        "created_start_utc": started_utc,
        "created_end_utc": ended_utc,
        "host": {"os": platform.platform(), "python": platform.python_version()},
        "transport": {
            "api": "WASAPI via PortAudio/python-sounddevice",
            "mode": args.mode,
            "sample_rate_hz": RATE,
            "channels": CHANNELS,
            "sample_format": "signed PCM16",
            "block_frames_requested": args.block_frames,
            "requested_latency": args.latency,
            "PortAudio_stream_latency_seconds": audio_latency,
            "elapsed_seconds_host_monotonic": round(elapsed_seconds, 6),
            "host_observed_capture_rate_hz": round(captured_frames / elapsed_seconds, 3)
            if elapsed_seconds > 0
            else None,
            "requested_roundtrip_latency_ms": None,
            "roundtrip_latency_claim": "not measured by this recorder",
            "wasapi_device_position_gaps": None,
            "wasapi_discontinuity_flags": None,
            "host_continuity_source": "PortAudio stream status flags only",
            "host_loop_service_us": {
                "observations": loop_service_observations,
                "sample_count": len(sorted_loop_service),
                "p50": percentile(sorted_loop_service, 0.50),
                "p95": percentile(sorted_loop_service, 0.95),
                "p99": percentile(sorted_loop_service, 0.99),
                "maximum": loop_service_max_us if loop_service_observations else None,
                "percentile_sampling": "uniform reservoir with fixed PRNG seed; bounded to 65,536 values",
                "maximum_is_exact": True,
                "meaning": "host signal generation, blocking write/read and bounded evidence-queue handoff; excludes async disk writes and is not USB or roundtrip latency",
            },
        },
        "devices": {"capture": input_info, "playback": output_info},
        "counts": {
            "requested_frames": total_frames,
            "captured_frames": captured_frames,
            "capture_frames_written": capture_written_frames,
            "source_frames_written": source_written_frames if source_path else None,
            "exact_capture_frame_count": exact_frames,
            "exact_saved_capture_frame_count": exact_saved_capture,
            "exact_saved_source_frame_count": exact_saved_source if source_path else None,
            "evidence_queue_overflow_blocks": evidence_queue_overflows,
            "input_overflow_blocks": input_overflows,
            "output_underflow_blocks": output_underflows,
        },
        "capture_sequence_oracle": sample_result,
        "source": {
            "codec": "UTL01 28-bit modulo frame index; signed 14-bit lanes with zero reserved for startup silence",
            "first_sequence": args.start_sequence & SEQ_MASK if output_info is not None else None,
            "next_sequence": next_sequence if output_info is not None else None,
            "sha256_pcm": source_digest.hexdigest() if output_info is not None else None,
            "retained_wav": source_path.name if source_path else None,
        },
        "capture_wav": capture_path.name,
        "stream_errors": stream_errors,
    }
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return {"PASS": 0, "FAIL": 2, "INCONCLUSIVE": 3}.get(verdict, 3)


def command_generate(args: argparse.Namespace) -> int:
    if args.chunk_frames <= 0:
        raise ValueError("chunk-frames must be positive")
    digest = write_sequence_wave(Path(args.output), args.frames, args.start_sequence, args.chunk_frames)
    result = analyze_wave(Path(args.output), args.frames)
    result["sha256_pcm"] = digest
    result["wav_path"] = Path(args.output).name
    print(json.dumps(result, indent=2))
    return 0 if result["verdict"] == "PASS" else 2


def command_analyze(args: argparse.Namespace) -> int:
    if args.minimum_frames < 0:
        raise ValueError("minimum-frames must not be negative")
    input_path = Path(args.input)
    json_path = Path(args.json) if args.json else None
    if json_path is not None and _paths_alias(input_path, json_path):
        raise ValueError("JSON report path must not alias the input WAV")
    result = analyze_wave(input_path, args.minimum_frames)
    text = json.dumps(result, indent=2) + "\n"
    if json_path:
        json_path.write_text(text, encoding="utf-8")
    print(text, end="")
    return {"PASS": 0, "FAIL": 2, "INCONCLUSIVE": 3}.get(str(result["verdict"]), 3)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    devices = commands.add_parser("devices", help="list audio endpoints for explicit selection")
    devices.set_defaults(func=lambda _args: list_devices())

    generate = commands.add_parser("generate", help="write a deterministic indexed stereo PCM16 WAV")
    generate.add_argument("--output", required=True)
    generate.add_argument("--frames", required=True, type=int)
    generate.add_argument("--start-sequence", type=lambda value: int(value, 0), default=0)
    generate.add_argument("--chunk-frames", type=int, default=4096)
    generate.set_defaults(func=command_generate)

    analyze = commands.add_parser("analyze", help="check format, frame count and sequence continuity in a WAV")
    analyze.add_argument("--input", required=True)
    analyze.add_argument("--json")
    analyze.add_argument("--minimum-frames", type=int, default=RATE)
    analyze.set_defaults(func=command_analyze)

    live = commands.add_parser("record", help="run explicitly selected Windows WASAPI capture/duplex trial")
    live.add_argument("--input-device", type=int, required=True, help="exact numeric index from the devices command")
    live.add_argument("--output-device", type=int, help="exact numeric index; omit for capture-only")
    live.add_argument("--output", required=True, help="captured sequence WAV")
    live.add_argument("--receipt", help="JSON receipt path; defaults beside captured WAV")
    live.add_argument("--source-output", help="retain exact generated playback WAV")
    live.add_argument("--keep-source", action=argparse.BooleanOptionalAction, default=True)
    live.add_argument("--duration", type=float, required=True, help="requested seconds")
    live.add_argument("--mode", choices=("exclusive", "shared"), default="exclusive")
    live.add_argument("--block-frames", type=int, default=480)
    live.add_argument("--minimum-frames", type=int, default=RATE)
    live.add_argument("--start-sequence", type=lambda value: int(value, 0), default=0)
    live.add_argument("--latency", choices=("low", "high"), default="low",
                      help="PortAudio latency request; this is not a measured roundtrip latency")
    live.add_argument("--progress", action="store_true")
    live.set_defaults(func=record)
    return root


def main(argv: Iterable[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as error:
        print(f"UTL-01 error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
