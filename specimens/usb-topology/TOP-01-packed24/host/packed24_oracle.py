#!/usr/bin/env python3
"""Generate and verify TOP-01 raw interleaved stereo PCM24 vectors.

Each audio frame contains two little-endian 24-bit PCM samples in either
three-byte packed slots or four-byte left-justified slots.
The low 16 bits of the left channel carry the low half of a 32-bit frame index;
the low 16 bits of the right channel carry its high half XOR 0xA5A5.  The top
byte of both containers is zero.  The signal is deliberately small and is a
diagnostic pattern, not listening material.

The verifier trims leading all-zero frames as prefill, reports both the exact
observed sequence defects and any partial trailing bytes, and emits one JSON
object for every successful command invocation.  Give verify-sequence an
explicit --frames count when the expected capture duration is known; without
one, the expected extent is inferred from the largest forward sample index and
an omitted EOF tail cannot be known.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Sequence


FRAME_BYTES = 6
SUPPORTED_SLOT_BYTES = (3, 4)
UINT16_MASK = 0xFFFF
UINT32_MASK = 0xFFFFFFFF
HALF_UINT32 = 0x80000000
CHANNEL_XOR = 0xA5A5
ZERO_FRAME = b"\x00" * FRAME_BYTES


def _frame_bytes(slot_bytes: int) -> int:
    if slot_bytes not in SUPPORTED_SLOT_BYTES:
        raise ValueError("slot_bytes must be 3 (packed24) or 4 (padded24)")
    return 2 * slot_bytes


def _encode_slot(sample: int, slot_bytes: int) -> bytes:
    shift = 8 * (slot_bytes - 3)
    return ((sample & 0xFFFFFF) << shift).to_bytes(slot_bytes, "little")


def encode_frame(index: int, slot_bytes: int = 3) -> bytes:
    """Encode one modulo-2^32 sample index in a packed or padded PCM24 frame."""
    _frame_bytes(slot_bytes)
    sample_index = index & UINT32_MASK
    left = sample_index & UINT16_MASK
    right = ((sample_index >> 16) ^ CHANNEL_XOR) & UINT16_MASK
    return _encode_slot(left, slot_bytes) + _encode_slot(right, slot_bytes)


def generate_sequence(frame_count: int, start_index: int = 0, slot_bytes: int = 3) -> bytes:
    """Return ``frame_count`` interleaved stereo frames starting at index."""
    if frame_count < 0:
        raise ValueError("frame_count must be non-negative")
    _frame_bytes(slot_bytes)
    start = start_index & UINT32_MASK
    return b"".join(encode_frame(start + offset, slot_bytes) for offset in range(frame_count))


def _decode_frame(frame: bytes, slot_bytes: int = 3) -> int | None:
    """Decode an index, returning None if either PCM24 container is malformed."""
    frame_bytes = _frame_bytes(slot_bytes)
    if len(frame) != frame_bytes:
        raise ValueError(f"a stereo frame must contain exactly {frame_bytes} bytes")
    shift = 8 * (slot_bytes - 3)
    left_wire = int.from_bytes(frame[0:slot_bytes], "little")
    right_wire = int.from_bytes(frame[slot_bytes : 2 * slot_bytes], "little")
    pad_mask = (1 << shift) - 1
    if (left_wire & pad_mask) or (right_wire & pad_mask):
        return None
    left = left_wire >> shift
    right = right_wire >> shift
    if (left & 0xFF0000) or (right & 0xFF0000):
        return None
    low = left & UINT16_MASK
    high = (right & UINT16_MASK) ^ CHANNEL_XOR
    return ((high << 16) | low) & UINT32_MASK


def _index_offset(index: int, start_index: int) -> int:
    return (index - start_index) & UINT32_MASK


def _orientation_score(
    decoded: Sequence[int | None], start_index: int, expected_frames: int | None
) -> tuple[int, int, int, int, int]:
    """Score a channel orientation by range, continuity, and expected start."""
    offsets = [
        _index_offset(index, start_index)
        for index in decoded
        if index is not None
    ]
    forward = [offset for offset in offsets if offset < HALF_UINT32]
    if expected_frames is None:
        in_range = forward
    else:
        in_range = [offset for offset in offsets if offset < expected_frames]

    adjacent = sum(1 for before, after in zip(offsets, offsets[1:]) if after == before + 1)
    monotonic = sum(1 for before, after in zip(offsets, offsets[1:]) if after > before)
    begins_at_start = int(bool(offsets) and offsets[0] == 0)
    # The first two terms dominate: prefer the orientation that forms the
    # longest expected sequence, then prefer its exact +1 progression.
    return (
        len(in_range),
        adjacent,
        begins_at_start,
        monotonic,
        len(forward),
    )


def _in_expected_range(index: int | None, start_index: int, frame_count: int | None) -> bool:
    if index is None:
        return False
    offset = _index_offset(index, start_index)
    if frame_count is None:
        return offset < HALF_UINT32
    return offset < frame_count


def _trim_leading_prefill(
    frames: Sequence[bytes], expected_start_index: int, slot_bytes: int
) -> tuple[list[bytes], int]:
    """Trim leading zero frames, preserving a legitimate zero-valued first ID."""
    leading_zero_count = 0
    for frame in frames:
        if frame != bytes(_frame_bytes(slot_bytes)):
            break
        leading_zero_count += 1

    # There is exactly one valid zero-valued encoded frame in the 2^32 sample
    # cycle. Preserve that expected first sample if the requested start is it;
    # any additional zero frames before it are prefill. For other starts, every
    # leading zero frame is prefill.
    preserve = int(
        encode_frame(expected_start_index, slot_bytes) == bytes(_frame_bytes(slot_bytes))
        and leading_zero_count > 0
    )
    trim_count = max(0, leading_zero_count - preserve)
    return list(frames[trim_count:]), trim_count


def verify_sequence(
    data: bytes,
    expected_start_index: int = 0,
    expected_frames: int | None = None,
    slot_bytes: int = 3,
) -> dict[str, object]:
    """Return a JSON-ready report for packed or padded PCM24 stereo capture.

    ``missing_count`` counts expected indices absent from the usable capture;
    ``duplicate_count`` counts extra copies of expected indices;
    ``reordered_count`` counts unique received frames participating in at least
    one ordering inversion; ``corrupt_count`` counts frames whose PCM24
    container upper bytes are nonzero; ``channel_mismatch_count`` counts
    frames whose left/right channels are reversed; and ``truncated_frames``
    counts the absent expected suffix after the largest valid received index.
    ``truncated_bytes`` reports any final partial stereo frame. Some error
    classes naturally overlap (for example, a skipped frame is both missing
    and may contribute to a truncated suffix if it is at EOF).
    """
    if expected_start_index < 0 or expected_start_index > UINT32_MASK:
        raise ValueError("expected_start_index must be between 0 and 0xFFFFFFFF")
    if expected_frames is not None and expected_frames < 0:
        raise ValueError("expected_frames must be non-negative")
    if expected_frames is not None and expected_frames > HALF_UINT32:
        raise ValueError("expected_frames must be no greater than 0x80000000")

    frame_bytes = _frame_bytes(slot_bytes)
    aligned_byte_count = len(data) - (len(data) % frame_bytes)
    truncated_bytes = len(data) - aligned_byte_count
    frames = [
        data[offset : offset + frame_bytes]
        for offset in range(0, aligned_byte_count, frame_bytes)
    ]
    input_frame_count = len(frames)
    frames, prefill_trimmed = _trim_leading_prefill(frames, expected_start_index, slot_bytes)

    direct_decoded = [_decode_frame(frame, slot_bytes) for frame in frames]
    swapped_decoded = [
        _decode_frame(frame[slot_bytes:] + frame[:slot_bytes], slot_bytes)
        for frame in frames
    ]

    direct_score = _orientation_score(direct_decoded, expected_start_index, expected_frames)
    swapped_score = _orientation_score(swapped_decoded, expected_start_index, expected_frames)
    use_swapped_orientation = swapped_score > direct_score

    if use_swapped_orientation:
        chosen_decoded: list[int | None] = list(swapped_decoded)
        channel_flags = [index is not None for index in direct_decoded]
    else:
        chosen_decoded = list(direct_decoded)
        channel_flags = [False] * len(frames)
        # Catch isolated channel reversals in an otherwise correctly routed
        # capture when only the reversed interpretation fits the requested
        # sequence window.
        for position, (normal, reversed_index) in enumerate(
            zip(direct_decoded, swapped_decoded)
        ):
            if not _in_expected_range(normal, expected_start_index, expected_frames) and _in_expected_range(
                reversed_index, expected_start_index, expected_frames
            ):
                chosen_decoded[position] = reversed_index
                channel_flags[position] = True

    if expected_frames is None:
        forward_offsets = [
            _index_offset(index, expected_start_index)
            for index in chosen_decoded
            if index is not None
            and _index_offset(index, expected_start_index) < HALF_UINT32
        ]
        inferred_frames = max(forward_offsets, default=-1) + 1
        # A completely undecodable or wrong-start capture still has a useful
        # bounded report extent; it cannot establish an omitted EOF tail.
        effective_expected_frames = inferred_frames if inferred_frames > 0 else len(frames)
        expected_frames_source = "inferred_from_largest_forward_index"
    else:
        effective_expected_frames = expected_frames
        expected_frames_source = "explicit"

    shift = 8 * (slot_bytes - 3)
    pad_mask = (1 << shift) - 1
    corrupt_count = 0
    for frame in frames:
        left_wire = int.from_bytes(frame[:slot_bytes], "little")
        right_wire = int.from_bytes(frame[slot_bytes:], "little")
        left = left_wire >> shift
        right = right_wire >> shift
        if ((left_wire & pad_mask) or (right_wire & pad_mask) or
                (left & 0xFF0000) or (right & 0xFF0000)):
            corrupt_count += 1
    channel_mismatch_count = sum(1 for flag in channel_flags if flag)
    usable_offsets: list[tuple[int, int]] = []
    unexpected_count = 0
    for capture_position, index in enumerate(chosen_decoded):
        if index is None:
            continue
        offset = _index_offset(index, expected_start_index)
        if offset < effective_expected_frames:
            usable_offsets.append((capture_position, offset))
        else:
            unexpected_count += 1

    counts = Counter(offset for _, offset in usable_offsets)
    duplicate_count = sum(count - 1 for count in counts.values() if count > 1)
    missing_count = max(0, effective_expected_frames - len(counts))
    highest_received = max(counts, default=-1)
    truncated_frames = max(0, effective_expected_frames - (highest_received + 1))

    # Count unique received records that participate in at least one inversion.
    # Duplicate copies are reported separately and do not inflate this count.
    unique_offsets: list[int] = []
    seen_offsets: set[int] = set()
    for _, offset in usable_offsets:
        if offset not in seen_offsets:
            unique_offsets.append(offset)
            seen_offsets.add(offset)
    prefix_max: list[int] = []
    highest = -1
    for offset in unique_offsets:
        prefix_max.append(highest)
        highest = max(highest, offset)
    suffix_min = [effective_expected_frames + 1] * len(unique_offsets)
    lowest = effective_expected_frames + 1
    for position in range(len(unique_offsets) - 1, -1, -1):
        suffix_min[position] = lowest
        lowest = min(lowest, unique_offsets[position])
    reordered_count = sum(
        1
        for position, offset in enumerate(unique_offsets)
        if prefix_max[position] > offset or suffix_min[position] < offset
    )

    zero_frame = bytes(frame_bytes)
    has_signal = any(frame != zero_frame for frame in frames)
    is_silence = not has_signal
    failures: list[str] = []
    if is_silence:
        failures.append("silence")
    if truncated_bytes:
        failures.append("trailing_partial_frame")
    if missing_count:
        failures.append("missing_samples")
    if duplicate_count:
        failures.append("duplicate_samples")
    if reordered_count:
        failures.append("reordered_samples")
    if corrupt_count:
        failures.append("corrupt_pcm24_container")
    if channel_mismatch_count:
        failures.append("channel_mismatch")
    if unexpected_count:
        failures.append("unexpected_sample_indices")

    return {
        "verdict": "PASS" if not failures else "FAIL",
        "command": "verify-sequence",
        "expected_start_index": expected_start_index,
        "sample_slot_bytes": slot_bytes,
        "expected_frames": effective_expected_frames,
        "expected_frames_source": expected_frames_source,
        "input_bytes": len(data),
        "input_frames_aligned": input_frame_count,
        "prefill_frames_trimmed": prefill_trimmed,
        "frames_analyzed": len(frames),
        "missing_count": missing_count,
        "duplicate_count": duplicate_count,
        "reordered_count": reordered_count,
        "corrupt_count": corrupt_count,
        "channel_mismatch_count": channel_mismatch_count,
        "unexpected_count": unexpected_count,
        "truncated_frames": truncated_frames,
        "truncated_bytes": truncated_bytes,
        "silence": is_silence,
        "channel_orientation": "swapped" if use_swapped_orientation else "normal",
        "failures": failures,
    }


def _byte_mismatch_count(left: bytes, right: bytes) -> tuple[int, int | None]:
    mismatch_count = 0
    first_mismatch: int | None = None
    shared_length = min(len(left), len(right))
    for offset in range(shared_length):
        if left[offset] != right[offset]:
            mismatch_count += 1
            if first_mismatch is None:
                first_mismatch = offset
    length_difference = abs(len(left) - len(right))
    if length_difference:
        mismatch_count += length_difference
        if first_mismatch is None:
            first_mismatch = shared_length
    return mismatch_count, first_mismatch


def verify_identity(source: bytes, capture: bytes, slot_bytes: int = 3) -> dict[str, object]:
    """Require frame-aligned inputs and exact byte-for-byte equality."""
    frame_bytes = _frame_bytes(slot_bytes)
    source_remainder = len(source) % frame_bytes
    capture_remainder = len(capture) % frame_bytes
    mismatch_count, first_mismatch = _byte_mismatch_count(source, capture)
    failures: list[str] = []
    if source_remainder:
        failures.append("source_not_frame_aligned")
    if capture_remainder:
        failures.append("capture_not_frame_aligned")
    if source != capture:
        failures.append("byte_mismatch")
    return {
        "verdict": "PASS" if not failures else "FAIL",
        "command": "verify-identity",
        "sample_slot_bytes": slot_bytes,
        "source_bytes": len(source),
        "capture_bytes": len(capture),
        "source_frames": len(source) // frame_bytes,
        "capture_frames": len(capture) // frame_bytes,
        "source_truncated_bytes": source_remainder,
        "capture_truncated_bytes": capture_remainder,
        "mismatched_bytes": mismatch_count,
        "first_mismatch_offset": first_mismatch,
        "failures": failures,
    }


def _parse_uint32(text: str) -> int:
    try:
        value = int(text, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {text}") from exc
    if not 0 <= value <= UINT32_MASK:
        raise argparse.ArgumentTypeError("value must be between 0 and 0xFFFFFFFF")
    return value


def _parse_nonnegative(text: str) -> int:
    try:
        value = int(text, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {text}") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return value


def _emit(report: dict[str, object]) -> None:
    print(json.dumps(report, sort_keys=True))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate or verify raw interleaved stereo packed or padded PCM24 TOP-01 data."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate-sequence", help="write a channel-unique sample-index vector")
    generate.add_argument("output", type=Path, help="output raw file")
    generate.add_argument("--frames", type=_parse_nonnegative, required=True, help="number of stereo sample frames")
    generate.add_argument("--start-index", type=_parse_uint32, default=0, help="first 32-bit sample index (decimal or 0x-prefixed)")
    generate.add_argument("--prefill-frames", type=_parse_nonnegative, default=0, help="optional leading all-zero frames")
    generate.add_argument("--slot-bytes", type=int, choices=SUPPORTED_SLOT_BYTES, default=3, help="3 for packed24 or 4 for padded24")

    verify = subparsers.add_parser("verify-sequence", help="check a raw capture against the encoded sample indices")
    verify.add_argument("capture", type=Path, help="raw interleaved stereo PCM24 capture")
    verify.add_argument("--start-index", type=_parse_uint32, default=0, help="expected first sample index (decimal or 0x-prefixed)")
    verify.add_argument("--frames", type=_parse_nonnegative, help="expected sequence frame count; enables exact EOF truncation counts")
    verify.add_argument("--slot-bytes", type=int, choices=SUPPORTED_SLOT_BYTES, default=3, help="3 for packed24 or 4 for padded24")

    identity = subparsers.add_parser("verify-identity", help="require exact frame-aligned byte identity")
    identity.add_argument("source", type=Path, help="raw source file")
    identity.add_argument("capture", type=Path, help="raw captured file")
    identity.add_argument("--slot-bytes", type=int, choices=SUPPORTED_SLOT_BYTES, default=3, help="3 for packed24 or 4 for padded24")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "generate-sequence":
            frame_bytes = _frame_bytes(args.slot_bytes)
            prefill = bytes(frame_bytes) * args.prefill_frames
            vector = prefill + generate_sequence(args.frames, args.start_index, args.slot_bytes)
            args.output.write_bytes(vector)
            _emit(
                {
                    "verdict": "PASS",
                    "command": "generate-sequence",
                    "output": str(args.output),
                    "start_index": args.start_index,
                    "sample_slot_bytes": args.slot_bytes,
                    "frames": args.frames,
                    "prefill_frames": args.prefill_frames,
                    "bytes_written": len(vector),
                }
            )
            return 0

        if args.command == "verify-sequence":
            report = verify_sequence(
                args.capture.read_bytes(),
                expected_start_index=args.start_index,
                expected_frames=args.frames,
                slot_bytes=args.slot_bytes,
            )
        else:
            report = verify_identity(
                args.source.read_bytes(), args.capture.read_bytes(), args.slot_bytes
            )
        _emit(report)
        return 0 if report["verdict"] == "PASS" else 1
    except (OSError, ValueError) as exc:
        _emit({"verdict": "FAIL", "command": args.command, "error": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
