#!/usr/bin/env python3
"""Build and compare PR #30 float engines with a research tanh LUT variant."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import platform
import shutil
import shlex
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
MANIFEST_PATH = HERE / "source_manifest.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
REFERENCE_COMMIT = MANIFEST["reference_commit"]
SOURCE_PATHS = tuple(MANIFEST["reference_files"].keys())
ENGINE_FILES = (
    "support/tts-frontend/tts_frontend.c",
    "specimens/tts/TTS-01-microvox/microvox.c",
    "specimens/tts/TTS-02-lpc-speak/lpc_speak.c",
)
INCLUDE_DIRS = (
    "support/tts-frontend",
    "specimens/tts/TTS-01-microvox",
    "specimens/tts/TTS-02-lpc-speak",
)
PACKET_FRAMES = 48
SAMPLE_RATE = 48000
VARIANTS = ("float_reference", "q15_tanh_lut")


def git_output(reference: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(reference), *args], text=True).strip()


def git_blob(reference: Path, relpath: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(reference), "cat-file", "blob", f"HEAD:{relpath}"])


def verify_reference(reference: Path, commit: str | None = None) -> dict[str, Any]:
    actual_commit = git_output(reference, "rev-parse", "HEAD")
    expected_commit = commit or REFERENCE_COMMIT
    if actual_commit != expected_commit:
        raise ValueError(f"reference commit mismatch: expected {expected_commit}, got {actual_commit}")

    source_hashes: dict[str, str] = {}
    for relpath in SOURCE_PATHS:
        path = reference / relpath
        if not path.is_file():
            raise ValueError(f"pinned reference file is missing: {relpath}")
        dirty = git_output(reference, "status", "--porcelain", "--", relpath)
        if dirty:
            raise ValueError(f"pinned reference working file is modified: {relpath}")
        actual_blob = git_output(reference, "rev-parse", f"HEAD:{relpath}")
        expected_blob = MANIFEST["reference_files"][relpath]
        if actual_blob != expected_blob:
            raise ValueError(f"reference source blob mismatch for {relpath}: expected {expected_blob}, got {actual_blob}")
        raw = git_blob(reference, relpath)
        source_hashes[relpath] = hashlib.sha256(raw).hexdigest()
    return {"commit": actual_commit, "git_blob_ids": dict(MANIFEST["reference_files"]), "sha256": source_hashes}


def nearest_rank(values: Iterable[int], quantile: float) -> int:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("percentiles require at least one sample")
    if not 0.0 < quantile <= 1.0:
        raise ValueError("quantile must be in (0, 1]")
    rank = max(1, math.ceil(quantile * len(ordered)))
    return ordered[rank - 1]


def distribution(values: Iterable[int]) -> dict[str, int]:
    samples = list(values)
    return {
        "samples": len(samples),
        "p50_ns": nearest_rank(samples, 0.50),
        "p95_ns": nearest_rank(samples, 0.95),
        "p99_ns": nearest_rank(samples, 0.99),
        "max_ns": max(samples),
    }


def paired_measurement_order(rounds: int, first_variant: str) -> list[tuple[str, str]]:
    """Alternate variant order by one-round block, starting as assigned per pair."""
    if rounds < 1:
        raise ValueError("paired measurement rounds must be positive")
    if first_variant not in VARIANTS:
        raise ValueError(f"unknown starting variant: {first_variant}")
    other_variant = next(variant for variant in VARIANTS if variant != first_variant)
    return [
        (first_variant, other_variant) if round_index % 2 == 0 else (other_variant, first_variant)
        for round_index in range(rounds)
    ]


def audio_metrics(reference: Iterable[float], candidate: Iterable[float]) -> dict[str, Any]:
    ref = list(reference)
    cand = list(candidate)
    if len(ref) != len(cand) or not ref:
        raise ValueError("audio vectors must have the same non-zero length")
    error_power = 0.0
    reference_power = 0.0
    max_error = 0.0
    ref_peak = 0.0
    cand_peak = 0.0
    cand_power = 0.0
    for x, y in zip(ref, cand):
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("audio vector contains a non-finite sample")
        error = abs(y - x)
        max_error = max(max_error, error)
        error_power += error * error
        reference_power += x * x
        cand_power += y * y
        ref_peak = max(ref_peak, abs(x))
        cand_peak = max(cand_peak, abs(y))
    count = len(ref)
    rms_error = math.sqrt(error_power / count)
    snr_db = None if error_power == 0.0 else 10.0 * math.log10(reference_power / error_power) if reference_power else None
    return {
        "frames": count,
        "max_abs_error_fs": max_error,
        "rms_error_fs": rms_error,
        "snr_db": snr_db,
        "snr_infinite": error_power == 0.0,
        "reference_peak_fs": ref_peak,
        "candidate_peak_fs": cand_peak,
        "reference_rms_fs": math.sqrt(reference_power / count),
        "candidate_rms_fs": math.sqrt(cand_power / count),
    }


def load_corpus(reference: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    text_raw = git_blob(reference, "tools/tts/corpus.txt")
    comparative_raw = git_blob(reference, "tools/tts/comparative_corpus.json")
    text_lines = text_raw.decode("utf-8").splitlines()
    comparative = json.loads(comparative_raw.decode("utf-8"))
    if comparative.get("schema") != 1 or comparative.get("sample_rate") != SAMPLE_RATE:
        raise ValueError("unsupported pinned comparative corpus schema or sample rate")

    cases: list[dict[str, Any]] = []
    for index, payload in enumerate(text_lines, start=1):
        payload = payload.strip()
        if payload:
            cases.append({"id": f"common-{index:02d}", "mode": "text", "payload": payload, "controls": {}})
    for item in comparative.get("items", []):
        case = {
            "id": "cmp-" + item["id"],
            "mode": item["mode"],
            "payload": item["payload"],
            "controls": dict(item.get("controls", {})),
            "category": item.get("category", "unspecified"),
        }
        cases.append(case)
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("corpus is empty or contains duplicate case IDs")

    corpus_digest = hashlib.sha256()
    file_hashes = {}
    for name, raw in (("tools/tts/corpus.txt", text_raw), ("tools/tts/comparative_corpus.json", comparative_raw)):
        file_hashes[name] = hashlib.sha256(raw).hexdigest()
        corpus_digest.update(name.encode("utf-8") + b"\0" + raw + b"\0")
    identity = {
        "name": comparative.get("name", "tts-foundry-common-corpus"),
        "schema": comparative["schema"],
        "files": file_hashes,
        "combined_sha256": corpus_digest.hexdigest(),
        "case_count": len(cases),
        "cases": [
            {
                "id": case["id"],
                "mode": case["mode"],
                "category": case.get("category", "common-corpus"),
                "payload_sha256": hashlib.sha256(case["payload"].encode("utf-8")).hexdigest(),
                "controls": case.get("controls", {}),
            }
            for case in cases
        ],
    }
    return cases, identity


def compiler_argv(compiler: str) -> list[str]:
    argv = shlex.split(compiler, posix=os.name != "nt")
    if not argv:
        raise ValueError("compiler command is empty")
    return argv


def host_executable_path(out_dir: Path, stem: str, *, windows: bool | None = None) -> Path:
    """Return an executable filename that Windows can launch reliably."""
    is_windows = os.name == "nt" if windows is None else windows
    return out_dir / f"{stem}{'.exe' if is_windows else ''}"


def resolve_executable(command: str) -> Path | None:
    candidate = Path(command)
    if candidate.is_file():
        return candidate.resolve()
    located = shutil.which(command)
    return Path(located).resolve() if located else None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tool_identity(path: Path) -> dict[str, Any]:
    version = subprocess.check_output([str(path), "--version"], text=True).splitlines()[0]
    return {
        "name": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "version": version,
    }


def compile_command(compiler: list[str], reference: Path, output: Path, candidate: bool) -> list[str]:
    argv = compiler + ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-builtin-tanhf", "-D_POSIX_C_SOURCE=200809L"]
    for include in INCLUDE_DIRS:
        argv.extend(["-I", str(reference / include)])
    renderer = HERE / "renderer.c"
    argv.extend(str(reference / path) for path in ENGINE_FILES)
    if candidate:
        argv.extend(["-DTTS_CANDIDATE_TANH=1"])
        argv.append(str(HERE / "tanh_q15.c"))
    argv.append(str(renderer))
    if candidate:
        argv.append("-Wl,--wrap=tanhf")
    argv.extend(["-lm", "-o", str(output)])
    return argv


def build_renderer(compiler: list[str], reference: Path, out_dir: Path, candidate: bool) -> Path:
    exe = host_executable_path(
        out_dir,
        "render_q15_tanh_lut" if candidate else "render_float_reference",
    )
    subprocess.run(compile_command(compiler, reference, exe, candidate), check=True)
    return exe


def build_and_test_tanh(compiler: list[str], out_dir: Path) -> str:
    exe = host_executable_path(out_dir, "test_tanh_q15")
    command = compiler + [
        "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
        "-I", str(HERE), str(HERE / "tanh_q15.c"), str(HERE / "test_tanh_q15.c"),
        "-lm", "-o", str(exe),
    ]
    subprocess.run(command, check=True)
    result = subprocess.run([str(exe)], check=True, text=True, capture_output=True)
    return result.stdout.strip()


def safe_id(value: str) -> str:
    result = "".join(c.lower() if c.isalnum() else "-" for c in value)
    while "--" in result:
        result = result.replace("--", "-")
    return result.strip("-") or "case"


def run_renderer(exe: Path, case: dict[str, Any], engine: str, rounds: int,
                 warmups: int, work: Path,
                 expected_variant: str | None = None) -> dict[str, Any]:
    stem = f"{safe_id(case['id'])}-{engine}"
    float_path = work / (stem + ".f32le")
    pcm_path = work / (stem + ".s16le")
    timing_path = work / (stem + ".csv")
    controls = case.get("controls", {})
    command = [
        str(exe), "--engine", engine, "--mode", case["mode"], "--payload", case["payload"],
        "--rate", str(controls.get("rate", 100)), "--pitch", str(controls.get("pitch", 0)),
        "--stress", str(controls.get("stress", 100)), "--voice", str(controls.get("voice", 1)),
        "--rounds", str(rounds), "--warmups", str(warmups),
        "--float-out", str(float_path), "--pcm-out", str(pcm_path), "--timings-out", str(timing_path),
    ]
    subprocess.run(command, check=True)
    float_raw = float_path.read_bytes()
    pcm_raw = pcm_path.read_bytes()
    if len(float_raw) % 4 or len(pcm_raw) % 2 or len(float_raw) // 4 != len(pcm_raw) // 2:
        raise ValueError(f"invalid renderer output length for {case['id']} / {engine}")
    frame_count = len(float_raw) // 4
    if frame_count == 0 or frame_count % PACKET_FRAMES:
        raise ValueError(f"renderer output is not a non-empty 48-frame packet sequence: {case['id']}")
    float_samples = struct.unpack("<%df" % frame_count, float_raw)
    pcm_samples = struct.unpack("<%dh" % frame_count, pcm_raw)
    with timing_path.open("r", newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["variant", "round", "packet", "render_ns"]:
            raise ValueError(f"unexpected renderer timing CSV header: {reader.fieldnames}")
        rows = list(reader)
    variant, timings = validate_timing_rows(
        rows,
        expected_variant=expected_variant,
        expected_rounds=rounds,
        packets_per_round=frame_count // PACKET_FRAMES,
    )
    return {
        "variant": variant,
        "float_samples": float_samples,
        "pcm_samples": pcm_samples,
        "frame_count": frame_count,
        "timings_ns": timings,
        "timing_rows": rows,
        "wav_bytes": pcm_raw,
    }


def validate_timing_rows(rows: list[dict[str, str]], expected_variant: str | None,
                         expected_rounds: int, packets_per_round: int) -> tuple[str, list[int]]:
    """Require a complete, correctly labeled timing trace in emission order."""
    if expected_rounds < 1 or packets_per_round < 1:
        raise ValueError("timing trace dimensions must be positive")
    if expected_variant is not None and expected_variant not in VARIANTS:
        raise ValueError(f"unknown expected timing variant: {expected_variant}")
    expected_count = expected_rounds * packets_per_round
    if len(rows) != expected_count:
        raise ValueError(f"expected {expected_count} timed packets, got {len(rows)}")

    variant: str | None = None
    timings: list[int] = []
    for row_index, row in enumerate(rows):
        if None in row or any(row.get(field) is None for field in ("variant", "round", "packet", "render_ns")):
            raise ValueError(f"incomplete timing row at index {row_index}")
        row_variant = row["variant"]
        if row_variant not in VARIANTS:
            raise ValueError(f"unknown timing variant at row {row_index}: {row_variant}")
        if variant is None:
            variant = row_variant
        elif row_variant != variant:
            raise ValueError(f"mixed timing variants in trace: {variant} and {row_variant}")
        if expected_variant is not None and row_variant != expected_variant:
            raise ValueError(
                f"timing variant mismatch: expected {expected_variant}, got {row_variant}"
            )

        expected_round, expected_packet = divmod(row_index, packets_per_round)
        for field, expected in (("round", expected_round), ("packet", expected_packet)):
            raw = row[field]
            if not raw.isdecimal() or int(raw) != expected:
                raise ValueError(
                    f"unexpected {field} in timing row {row_index}: expected {expected}, got {raw!r}"
                )
        raw_timing = row["render_ns"]
        if not raw_timing.isdecimal():
            raise ValueError(f"invalid packet timing at row {row_index}: {raw_timing!r}")
        timings.append(int(raw_timing))

    assert variant is not None
    return variant, timings


def run_renderer_pair(ref_exe: Path, cand_exe: Path, case: dict[str, Any], engine: str,
                      rounds: int, warmups: int, work: Path,
                      first_variant: str) -> dict[str, Any]:
    """Run one measured block per variant and alternate which one runs first."""
    executables = {
        "float_reference": ref_exe,
        "q15_tanh_lut": cand_exe,
    }
    order = paired_measurement_order(rounds, first_variant)
    results: dict[str, dict[str, Any]] = {}
    execution_blocks: list[dict[str, Any]] = []
    for round_index, variants in enumerate(order):
        for variant in variants:
            block = run_renderer(
                executables[variant], case, engine, rounds=1,
                warmups=warmups, work=work, expected_variant=variant,
            )
            normalized_rows = [
                {**row, "round": round_index} for row in block["timing_rows"]
            ]
            execution_blocks.append({
                "round": round_index,
                "variant": variant,
                # The aggregated result below grows across later rounds; keep
                # a separate list so exported blocks do not grow with it.
                "timing_rows": list(normalized_rows),
            })
            previous = results.get(variant)
            if previous is None:
                block["timing_rows"] = normalized_rows
                results[variant] = block
                continue

            for key in ("frame_count", "float_samples", "pcm_samples", "wav_bytes"):
                if previous[key] != block[key]:
                    raise ValueError(
                        f"non-deterministic {key} across paired blocks for "
                        f"{case['id']} / {engine} / {variant}"
                    )
            previous["timings_ns"].extend(block["timings_ns"])
            previous["timing_rows"].extend(normalized_rows)

    return {
        "float_reference": results["float_reference"],
        "q15_tanh_lut": results["q15_tanh_lut"],
        "measurement_order": [list(pair) for pair in order],
        "execution_blocks": execution_blocks,
    }


def write_wav(path: Path, pcm_bytes: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm_bytes)


def verify_malformed_input(exe: Path, work: Path) -> dict[str, Any]:
    command = [
        # An unsupported ASCII punctuation byte is rejected by the frontend on every host.
        # Non-ASCII Windows argv conversion can replace an unrepresentable
        # character with '?' before the renderer sees it, turning this into a
        # valid punctuation-only input and making the negative test host-dependent.
        str(exe), "--engine", "microvox", "--mode", "text", "--payload", "@",
        "--float-out", str(work / "invalid.f32le"), "--pcm-out", str(work / "invalid.s16le"),
        "--timings-out", str(work / "invalid.csv"),
    ]
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode != 3:
        raise ValueError(f"malformed reference input was not rejected as expected (exit={result.returncode})")
    return {"case": "unsupported ASCII punctuation", "result": "REJECTED", "exit_code": result.returncode}


def measure_timer_overhead_ns() -> int:
    # The report records the measured host clock-call baseline; packet values
    # are raw timings and are deliberately not adjusted by this estimate.
    values = []
    for _ in range(10000):
        start = subprocess_time_ns()
        end = subprocess_time_ns()
        values.append(end - start)
    return nearest_rank(values, 0.50)


def subprocess_time_ns() -> int:
    import time
    return time.perf_counter_ns()


def summarize_case(case_id: str, engine: str, ref: dict[str, Any], cand: dict[str, Any],
                   out_dir: Path) -> dict[str, Any]:
    if ref["frame_count"] != cand["frame_count"]:
        raise ValueError(f"reference/candidate frame count differs for {case_id}")
    quality = audio_metrics(ref["float_samples"], cand["float_samples"])
    changed = sum(1 for x, y in zip(ref["pcm_samples"], cand["pcm_samples"]) if x != y)
    quality["pcm16_changed_samples"] = changed
    quality["pcm16_changed_fraction"] = changed / quality["frames"]
    if quality["max_abs_error_fs"] > 0.002 or (quality["snr_db"] is not None and quality["snr_db"] < 40.0):
        raise ValueError(f"candidate audio error exceeded research limit for {case_id} / {engine}: {quality}")

    ref_wav = out_dir / "audio" / f"{safe_id(case_id)}-{engine}-float-reference.wav"
    cand_wav = out_dir / "audio" / f"{safe_id(case_id)}-{engine}-q15-tanh-lut.wav"
    write_wav(ref_wav, ref["wav_bytes"])
    write_wav(cand_wav, cand["wav_bytes"])
    ref_timing = distribution(ref["timings_ns"])
    cand_timing = distribution(cand["timings_ns"])
    return {
        "case_id": case_id,
        "engine": engine,
        "frame_count": ref["frame_count"],
        "packet_count": ref["frame_count"] // PACKET_FRAMES,
        "packet_timing": {
            "float_reference": ref_timing,
            "q15_tanh_lut": cand_timing,
        },
        "median_host_speedup": ref_timing["p50_ns"] / cand_timing["p50_ns"],
        "audio_quality": quality,
        "wav": {
            "float_reference": {"path": str(ref_wav.relative_to(out_dir)), "sha256": hashlib.sha256(ref_wav.read_bytes()).hexdigest()},
            "q15_tanh_lut": {"path": str(cand_wav.relative_to(out_dir)), "sha256": hashlib.sha256(cand_wav.read_bytes()).hexdigest()},
        },
        "_timings": {"float_reference": ref["timings_ns"], "q15_tanh_lut": cand["timings_ns"]},
    }


def markdown_report(report: dict[str, Any]) -> str:
    lines = [
        "# TTS target optimization 001 — hosted result",
        "",
        "**HOST-ONLY. Target firmware, physical audio, and USB continuity: NOT-RUN.**",
        "",
        f"- Reference commit: `{report['reference']['commit']}`",
        f"- Corpus cases: {report['corpus']['case_count']}",
        f"- Corpus identity SHA-256: `{report['corpus']['combined_sha256']}`",
        f"- Host clock API: `{report['host']['clock_api']}`",
        f"- Compiler: `{report['host']['compiler']}`; SHA-256 `{report['host']['compiler_sha256']}`",
        f"- Linker: `{report['host']['linker']['version']}`; SHA-256 `{report['host']['linker']['sha256']}`",
        f"- Timer baseline p50: {report['host']['clock_pair_p50_ns']} ns (raw packet times are not corrected)",
        "- Execution order: one-round blocks alternate reference/candidate and candidate/reference; the starting variant alternates across case/engine pairs.",
        "- Timing samples within a block are correlated; pooled percentiles are descriptive host measurements, not independent-sample confidence bounds.",
        "",
        "| Engine | Variant | Packets | p50 ns | p95 ns | p99 ns | max ns |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for engine, variants in report["aggregate_packet_timing"].items():
        for variant, stats in variants.items():
            lines.append(f"| {engine} | {variant} | {stats['samples']} | {stats['p50_ns']} | {stats['p95_ns']} | {stats['p99_ns']} | {stats['max_ns']} |")
    lines.extend([
        "",
        "| Engine | Cases | Max absolute error (FS) | Weighted RMS error (FS) | Minimum finite SNR (dB) | PCM16 samples changed |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for engine in ("microvox", "lpc"):
        rows = [case for case in report["cases"] if case["engine"] == engine]
        frames = sum(case["audio_quality"]["frames"] for case in rows)
        error_energy = sum(case["audio_quality"]["rms_error_fs"] ** 2 * case["audio_quality"]["frames"] for case in rows)
        rms_error = math.sqrt(error_energy / frames) if frames else 0.0
        finite_snr = [case["audio_quality"]["snr_db"] for case in rows if case["audio_quality"]["snr_db"] is not None]
        snr = f"{min(finite_snr):.2f}" if finite_snr else "infinite"
        max_error = max((case["audio_quality"]["max_abs_error_fs"] for case in rows), default=0.0)
        changed = sum(case["audio_quality"]["pcm16_changed_samples"] for case in rows)
        lines.append(f"| {engine} | {len(rows)} | {max_error:.8g} | {rms_error:.8g} | {snr} | {changed} |")
    lines.extend(["", "These host timings measure 48-frame engine calls with host monotonic-clock reads. They do not measure the ESP32-S3, USB/UAC, first-audio latency, target heap/stack, or acoustic continuity.", ""])
    return "\n".join(lines)


def run(args: argparse.Namespace) -> dict[str, Any]:
    reference = Path(args.reference).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    build_dir = out_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    source_evidence = verify_reference(reference)
    cases, corpus = load_corpus(reference)
    compiler = compiler_argv(args.compiler)
    compiler_version = subprocess.check_output(compiler + ["--version"], text=True).splitlines()[0]
    compiler_path = resolve_executable(compiler[0])
    if compiler_path is None:
        raise FileNotFoundError(f"compiler executable not found: {compiler[0]}")
    linker_name = subprocess.check_output(
        compiler + ["-print-prog-name=ld"], text=True
    ).strip()
    linker_path = resolve_executable(linker_name)
    if linker_path is None:
        raise FileNotFoundError(f"compiler-selected linker not found: {linker_name}")
    compiler_target = subprocess.check_output(
        compiler + ["-dumpmachine"], text=True
    ).strip()
    linker_identity = tool_identity(linker_path)
    tanh_test_stdout = build_and_test_tanh(compiler, build_dir)
    ref_exe = build_renderer(compiler, reference, build_dir, candidate=False)
    cand_exe = build_renderer(compiler, reference, build_dir, candidate=True)
    clock_pair_p50 = measure_timer_overhead_ns()

    case_reports: list[dict[str, Any]] = []
    aggregate: dict[str, dict[str, list[int]]] = {}
    timing_file = out_dir / "packet-timings.csv.gz"
    with tempfile.TemporaryDirectory(prefix="tts-target-opt-") as temp_name:
        temp = Path(temp_name)
        negative = verify_malformed_input(ref_exe, temp)
        with gzip.open(timing_file, "wt", newline="", encoding="utf-8") as compressed:
            writer = csv.writer(compressed)
            writer.writerow(["case_id", "engine", "variant", "round", "packet", "render_ns"])
            for case in cases:
                for engine in ("microvox", "lpc"):
                    pair_index = len(case_reports)
                    first_variant = VARIANTS[pair_index % len(VARIANTS)]
                    paired = run_renderer_pair(
                        ref_exe, cand_exe, case, engine, args.rounds,
                        args.warmups, temp, first_variant,
                    )
                    ref = paired["float_reference"]
                    cand = paired["q15_tanh_lut"]
                    result = summarize_case(case["id"], engine, ref, cand, out_dir)
                    result["measurement_order"] = paired["measurement_order"]
                    for variant, data in (("float_reference", ref), ("q15_tanh_lut", cand)):
                        aggregate.setdefault(engine, {}).setdefault(variant, []).extend(data["timings_ns"])
                    for block in paired["execution_blocks"]:
                        for row in block["timing_rows"]:
                            writer.writerow([
                                case["id"], engine, block["variant"], row["round"],
                                row["packet"], row["render_ns"],
                            ])
                    result.pop("_timings", None)
                    case_reports.append(result)

    aggregate_timing = {
        engine: {variant: distribution(samples) for variant, samples in variants.items()}
        for engine, variants in aggregate.items()
    }
    ratios = {
        engine: aggregate_timing[engine]["float_reference"]["p50_ns"] / aggregate_timing[engine]["q15_tanh_lut"]["p50_ns"]
        for engine in aggregate_timing
    }
    report = {
        "schema": 1,
        "title": "TTS target optimization 001 — portable tanh table comparison",
        "status": "HOST-ONLY; Draft/HOLD",
        "harness_source": {
            "repository_root": str(REPO_ROOT),
            "commit": git_output(REPO_ROOT, "rev-parse", "HEAD"),
        },
        "reference": {
            "repository": MANIFEST["reference_repository"],
            "pull_request": MANIFEST["reference_pull_request"],
            **source_evidence,
        },
        "candidate": {
            "name": "Q1.15 tanh table with linear interpolation",
            "range": [-8.0, 8.0],
            "step": "1/32",
            "entries": 513,
            "table_bytes": 513 * 2,
            "linker_wrap": "GNU ld --wrap=tanhf -> __wrap_tanhf",
            "audio_gate": {"max_abs_error_fs_at_most": 0.002, "finite_snr_db_at_least": 40.0},
            "function_test": tanh_test_stdout,
        },
        "corpus": corpus,
        "measurement": {
            "sample_rate_hz": SAMPLE_RATE,
            "packet_frames": PACKET_FRAMES,
            "packet_quantum_ms": 1.0,
            "rounds": args.rounds,
            "warmup_rounds_per_block": args.warmups,
            "order_policy": (
                "one measured round per variant block; order alternates AB/BA within each "
                "case and engine, with the starting variant alternating across pairs"
            ),
            "samples_within_block_are_correlated": True,
            "pooled_percentile_interpretation": "descriptive host timing only; not independent-sample confidence bounds",
            "percentile_method": "nearest-rank: ceil(p*n)-1",
            "timer_scope": "host monotonic clock around each engine render call; raw values include timer/call overhead",
            "audio_metrics": "float sample difference and PR #30-style clamped PCM16 sample changes",
            "malformed_input_check": negative,
        },
        "host": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "compiler": compiler_version,
            "compiler_sha256": sha256_file(compiler_path),
            "compiler_bytes": compiler_path.stat().st_size,
            "compiler_target": compiler_target,
            "linker": linker_identity,
            "clock_api": (
                "QueryPerformanceCounter/QueryPerformanceFrequency"
                if os.name == "nt"
                else "clock_gettime(CLOCK_MONOTONIC)"
            ),
            "runner_image": {
                "image_os": os.environ.get("ImageOS"),
                "image_version": os.environ.get("ImageVersion"),
            },
            "clock_pair_p50_ns": clock_pair_p50,
            "scope": "HOST-ONLY; no target interpretation",
        },
        "target": "NOT-RUN",
        "usb_uac": "NOT-RUN",
        "physical_audio": "NOT-RUN",
        "first_audio_latency": "NOT-RUN",
        "heap_stack_flash": "NOT-RUN",
        "aggregate_packet_timing": aggregate_timing,
        "aggregate_p50_host_speedup": ratios,
        "cases": case_reports,
        "raw_packet_timing_artifact": "packet-timings.csv.gz",
    }
    (out_dir / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    (out_dir / "report.md").write_text(markdown_report(report), encoding="utf-8")
    print(json.dumps({"report": str(out_dir / "report.json"), "cases": corpus["case_count"], "aggregate": aggregate_timing, "status": report["status"]}, indent=2))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, help="clean checkout of pinned PR #30 source")
    parser.add_argument("--out", required=True, help="directory for reports, WAV pairs, and timing evidence")
    parser.add_argument("--compiler", default=os.environ.get("CC", "cc"), help="GCC/Clang-compatible C compiler command")
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    args = parser.parse_args()
    if args.rounds < 1 or args.rounds > 100 or args.warmups < 0 or args.warmups > 20:
        parser.error("rounds must be 1..100 and warmups 0..20")
    try:
        run(args)
    except (OSError, ValueError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        print(f"TTS target optimization research failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
