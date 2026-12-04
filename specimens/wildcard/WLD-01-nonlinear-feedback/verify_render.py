from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import wave
from dataclasses import replace
from pathlib import Path

from wld01_feedback import Knotfield, Parameters, SAFE_PEAK_Q15, pcm16le_bytes


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect(path: Path) -> tuple[dict[str, int], bytes]:
    with wave.open(str(path), "rb") as source:
        if source.getnchannels() != 2 or source.getsampwidth() != 2:
            raise ValueError("expected stereo PCM16")
        if source.getcomptype() != "NONE":
            raise ValueError("expected uncompressed PCM")
        frames = source.getnframes()
        sample_rate = source.getframerate()
        pcm = source.readframes(frames)
    if len(pcm) != frames * 4:
        raise ValueError("truncated PCM payload")
    samples = [sample for pair in struct.iter_unpack("<hh", pcm) for sample in pair]
    square_sum = sum(sample * sample for sample in samples)
    return {
        "frames": frames,
        "sample_rate_hz": sample_rate,
        "channels": 2,
        "bits_per_sample": 16,
        "peak_abs_pcm16": max((abs(sample) for sample in samples), default=0),
        "rms_pcm16_integer": math.isqrt(square_sum // max(1, len(samples))),
        "nonzero_sample_values": sum(sample != 0 for sample in samples),
    }, pcm


def frame_metrics(frames: list[tuple[int, int]]) -> dict[str, int]:
    samples = [sample for frame in frames for sample in frame]
    if not samples:
        raise ValueError("render must contain samples")
    square_sum = sum(sample * sample for sample in samples)
    return {
        "frames": len(frames),
        "sample_values": len(samples),
        "peak_abs_pcm16": max(abs(sample) for sample in samples),
        "rms_pcm16_integer": math.isqrt(square_sum // len(samples)),
        "nonzero_sample_values": sum(sample != 0 for sample in samples),
        "safe_peak_limit_pcm16": SAFE_PEAK_Q15,
    }


def recompute_tail_probe() -> dict[str, int | bool]:
    parameters = Parameters(
        sample_rate=8_000,
        feedback_percent=98,
        damping_percent=100,
        saturation_percent=0,
        output_gain_percent=40,
        excitation_gain_percent=100,
        excitation_milliseconds=1,
        excitation_kind="impulse",
        seed=42,
    )
    engine = Knotfield(parameters)
    maximum_frames = parameters.sample_rate * 30
    last_nonzero_frame = -1
    peak = 0
    while engine.frame_index < maximum_frames and not engine.tail_silenced:
        left, right = engine.process_frame()
        peak = max(peak, abs(left), abs(right))
        if left != 0 or right != 0:
            last_nonzero_frame = engine.frame_index - 1
    return {
        "sample_rate_hz": parameters.sample_rate,
        "maximum_probe_frames": maximum_frames,
        "tail_silence_floor_internal_q15": engine.tail_silence_floor_q15,
        "feedback_percent": parameters.feedback_percent,
        "damping_percent": parameters.damping_percent,
        "saturation_percent": parameters.saturation_percent,
        "excitation_kind": parameters.excitation_kind,
        "seed": parameters.seed,
        "tail_latched": engine.tail_silenced,
        "frames_until_tail_latched": engine.frame_index,
        "last_nonzero_output_frame": last_nonzero_frame,
        "peak_output_pcm16": peak,
    }


def verify(manifest: Path, expected: Path, generated: Path) -> dict[str, object]:
    receipt = json.loads(manifest.read_text(encoding="utf-8"))
    if receipt.get("schema") != "WLD01-HOST-001/v1":
        raise ValueError("unexpected evidence schema")
    if receipt.get("evidence_class") != "HOST-REPRODUCED" or receipt.get("physical") != "NOT-RUN":
        raise ValueError("evidence scope must remain host-only")
    expected_info, expected_pcm = inspect(expected)
    generated_info, generated_pcm = inspect(generated)
    try:
        parameters = Parameters(**receipt["parameters"])
        parameters.validate()
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("receipt parameters are invalid") from error
    if receipt["format"] != {
        "sample_rate_hz": parameters.sample_rate,
        "channels": 2,
        "encoding": "signed PCM16 little-endian",
    }:
        raise ValueError("receipt format does not match its parameters")
    frame_count = expected_info["frames"]
    if (
        not parameters.sample_rate <= frame_count <= parameters.sample_rate * 30
        or frame_count % parameters.sample_rate != 0
    ):
        raise ValueError("render frame count must be an integer number of seconds in [1, 30]")
    mute_at_ms = receipt.get("mute_at_ms")
    mute_at_frame = None
    if mute_at_ms is not None:
        if not isinstance(mute_at_ms, int) or not 0 <= mute_at_ms <= frame_count * 1000 // parameters.sample_rate:
            raise ValueError("receipt mute position is outside the render")
        mute_at_frame = (parameters.sample_rate * mute_at_ms + 500) // 1000

    expected_metrics = receipt["nonlinear_render"]
    for label, info in (("expected", expected_info), ("generated", generated_info)):
        for field in ("frames", "peak_abs_pcm16", "rms_pcm16_integer", "nonzero_sample_values"):
            if info[field] != expected_metrics[field]:
                raise ValueError(f"{label} {field} does not match the committed receipt")
        if info["sample_rate_hz"] != receipt["format"]["sample_rate_hz"]:
            raise ValueError(f"{label} sample rate does not match the receipt")
        if info["peak_abs_pcm16"] > expected_metrics["safe_peak_limit_pcm16"]:
            raise ValueError(f"{label} exceeds the safe output ceiling")
    expected_wav_sha = sha256(expected.read_bytes())
    generated_wav_sha = sha256(generated.read_bytes())
    expected_pcm_sha = sha256(expected_pcm)
    generated_pcm_sha = sha256(generated_pcm)
    if expected_wav_sha != expected_metrics["wav_sha256"]:
        raise ValueError("committed WAV hash does not match its receipt")
    if expected_pcm_sha != expected_metrics["pcm_sha256"]:
        raise ValueError("committed PCM hash does not match its receipt")
    if generated_wav_sha != expected_wav_sha or generated_pcm_sha != expected_pcm_sha:
        raise ValueError("rerender is not byte-identical to the committed example")

    nonlinear_frames = Knotfield(parameters).render(frame_count, mute_at_frame=mute_at_frame)
    nonlinear_pcm = pcm16le_bytes(nonlinear_frames)
    if nonlinear_pcm != expected_pcm:
        raise ValueError("committed WAV is not the deterministic nonlinear render")
    if frame_metrics(nonlinear_frames) != {
        key: expected_metrics[key]
        for key in (
            "frames",
            "sample_values",
            "peak_abs_pcm16",
            "rms_pcm16_integer",
            "nonzero_sample_values",
            "safe_peak_limit_pcm16",
        )
    }:
        raise ValueError("nonlinear metrics do not match an independent rerender")

    linear_frames = Knotfield(replace(parameters, saturation_percent=0)).render(
        frame_count, mute_at_frame=mute_at_frame
    )
    linear_metrics = frame_metrics(linear_frames)
    recorded_linear = receipt["linear_reference"]
    if recorded_linear.get("saturation_percent") != 0:
        raise ValueError("linear control must use zero saturation blend")
    for field, value in linear_metrics.items():
        if recorded_linear.get(field) != value:
            raise ValueError(f"linear {field} does not match the independent control render")
    delta = [
        nonlinear_frames[index][channel] - linear_frames[index][channel]
        for index in range(frame_count)
        for channel in range(2)
    ]
    delta_square_sum = sum(value * value for value in delta)
    computed_delta = {
        "rms_pcm16_integer": math.isqrt(delta_square_sum // len(delta)),
        "max_abs_pcm16": max(abs(value) for value in delta),
        "sample_values_changed": sum(value != 0 for value in delta),
    }
    delta = receipt["nonlinearity_delta"]
    if delta != computed_delta:
        raise ValueError("nonlinearity comparison receipt does not match independent A/B renders")
    if delta["rms_pcm16_integer"] <= 100 or delta["max_abs_pcm16"] <= 500:
        raise ValueError("nonlinear network did not separate sufficiently from its linear reference")
    if expected_metrics["safe_peak_limit_pcm16"] != 26214:
        raise ValueError("unexpected output limiter contract")
    tail = receipt["maximum_feedback_tail_probe"]
    if tail != recompute_tail_probe():
        raise ValueError("maximum-feedback tail receipt does not match an independent replay")
    if (
        not tail["tail_latched"]
        or tail["last_nonzero_output_frame"] < 0
        or tail["last_nonzero_output_frame"] >= tail["frames_until_tail_latched"]
        or tail["frames_until_tail_latched"] > tail["maximum_probe_frames"]
    ):
        raise ValueError("maximum-feedback tail did not reach the declared silence floor")
    return {
        "outcome": "PASS",
        "wav_sha256": expected_wav_sha,
        "pcm_sha256": expected_pcm_sha,
        "frames": expected_info["frames"],
        "sample_rate_hz": expected_info["sample_rate_hz"],
        "peak_abs_pcm16": expected_info["peak_abs_pcm16"],
        "nonlinearity_delta_rms_pcm16": delta["rms_pcm16_integer"],
        "max_feedback_tail_frames": tail["frames_until_tail_latched"],
        "physical": "NOT-RUN",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the committed WLD-01 audio witness.")
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--generated", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.receipt, args.expected, args.generated), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
