from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import sys
import time
import wave
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from wld01_feedback import Knotfield, Parameters, SAFE_PEAK_Q15, pcm16le_bytes


def _metrics(frames: list[tuple[int, int]]) -> dict[str, int]:
    samples = [sample for frame in frames for sample in frame]
    if not samples:
        raise ValueError("render must contain at least one sample frame")
    square_sum = sum(sample * sample for sample in samples)
    return {
        "frames": len(frames),
        "sample_values": len(samples),
        "peak_abs_pcm16": max(abs(sample) for sample in samples),
        "rms_pcm16_integer": math.isqrt(square_sum // len(samples)),
        "nonzero_sample_values": sum(sample != 0 for sample in samples),
        "safe_peak_limit_pcm16": SAFE_PEAK_Q15,
    }


def _write_wave(path: Path, sample_rate: int, frames: list[tuple[int, int]]) -> bytes:
    pcm = pcm16le_bytes(frames)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm)
    return pcm


def _render_with_timing(
    parameters: Parameters, frames: int, mute_at_frame: int | None
) -> tuple[list[tuple[int, int]], int]:
    started = time.perf_counter_ns()
    result = Knotfield(parameters).render(frames, mute_at_frame=mute_at_frame)
    return result, time.perf_counter_ns() - started


def _measure_tail_floor() -> dict[str, int | bool]:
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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render the deterministic four-loop Knotfield nonlinear feedback instrument."
    )
    parser.add_argument("--output", type=Path, default=Path("examples/wld01-knotfield-seed42-4s.wav"))
    parser.add_argument("--receipt", type=Path, default=Path("evidence/wld01-knotfield-seed42-4s.json"))
    parser.add_argument("--sample-rate", type=int, default=48_000)
    parser.add_argument("--seconds", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--feedback", type=int, default=98, help="bounded feedback percent, maximum 98")
    parser.add_argument("--damping", type=int, default=72, help="one-pole coefficient percent")
    parser.add_argument("--saturation", type=int, default=100, help="soft-saturation blend percent")
    parser.add_argument("--output-gain", type=int, default=40, help="bounded output gain percent, maximum 40")
    parser.add_argument("--excitation-gain", type=int, default=100)
    parser.add_argument("--excitation-ms", type=int, default=100)
    parser.add_argument("--excitation", choices=("noise", "impulse", "pluck"), default="pluck")
    parser.add_argument("--mute-at-ms", type=int, help="hard-mute and clear loop state at this render time")
    args = parser.parse_args()

    if not 1 <= args.seconds <= 30:
        parser.error("--seconds must be in [1, 30]")
    try:
        parameters = Parameters(
            sample_rate=args.sample_rate,
            feedback_percent=args.feedback,
            damping_percent=args.damping,
            saturation_percent=args.saturation,
            output_gain_percent=args.output_gain,
            excitation_gain_percent=args.excitation_gain,
            excitation_milliseconds=args.excitation_ms,
            excitation_kind=args.excitation,
            seed=args.seed,
        )
        parameters.validate()
    except ValueError as error:
        parser.error(str(error))

    frame_count = args.seconds * parameters.sample_rate
    mute_at_frame: int | None = None
    if args.mute_at_ms is not None:
        if not 0 <= args.mute_at_ms <= args.seconds * 1000:
            parser.error("--mute-at-ms must be within the requested render")
        mute_at_frame = (parameters.sample_rate * args.mute_at_ms + 500) // 1000

    rendered, render_ns = _render_with_timing(parameters, frame_count, mute_at_frame)
    pcm = _write_wave(args.output, parameters.sample_rate, rendered)
    wav_bytes = args.output.read_bytes()

    linear_parameters = replace(parameters, saturation_percent=0)
    linear, linear_render_ns = _render_with_timing(linear_parameters, frame_count, mute_at_frame)
    delta = [
        rendered[index][channel] - linear[index][channel]
        for index in range(frame_count)
        for channel in range(2)
    ]
    delta_square_sum = sum(value * value for value in delta)
    receipt: dict[str, Any] = {
        "schema": "WLD01-HOST-001/v1",
        "candidate": "WLD-01",
        "instrument": "Knotfield nonlinear feedback network",
        "evidence_class": "HOST-REPRODUCED",
        "physical": "NOT-RUN",
        "source_commit": os.environ.get("GIT_COMMIT", "working-tree"),
        "runtime": platform.python_implementation() + " " + platform.python_version(),
        "format": {"sample_rate_hz": parameters.sample_rate, "channels": 2, "encoding": "signed PCM16 little-endian"},
        "parameters": asdict(parameters),
        "mute_at_ms": args.mute_at_ms,
        "nonlinear_render": {
            **_metrics(rendered),
            "render_elapsed_ns": render_ns,
            "pcm_sha256": hashlib.sha256(pcm).hexdigest(),
            "wav_sha256": hashlib.sha256(wav_bytes).hexdigest(),
            "wav_bytes": len(wav_bytes),
        },
        "linear_reference": {
            **_metrics(linear),
            "saturation_percent": 0,
            "render_elapsed_ns": linear_render_ns,
        },
        "nonlinearity_delta": {
            "rms_pcm16_integer": math.isqrt(delta_square_sum // max(1, len(delta))),
            "max_abs_pcm16": max((abs(value) for value in delta), default=0),
            "sample_values_changed": sum(value != 0 for value in delta),
        },
        "maximum_feedback_tail_probe": _measure_tail_floor(),
        "timing_scope": "host render duration; not firmware execution time or audio-device latency",
    }
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
