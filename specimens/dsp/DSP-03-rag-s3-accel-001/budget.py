#!/usr/bin/env python3
"""Strictly validate target timing captures before deriving isolated budgets."""
import argparse
import csv
import io
import json
import math
import re
from pathlib import Path

REPETITIONS = 101
EXPECTED_TIMER_RESOLUTION_NS = 1000
EXPECTED_AUDIO_CORE = 0
DEFAULT_CLOCK_MHZ = 240
BENCH_BLOCKS = (32, 64, 128, 256, 512)
MEMORY_SIZES = (512, 2048, 8192, 32768)
MEMORY_REGIONS = ("internal", "psram")

EXPECTED_SCHEMAS = {
    ("SCHEMA", "CHECK", "id", "status", "max_or_indicator", "limit"),
    ("SCHEMA", "QUALITY", "id", "count", "max_abs", "rmse", "bias", "signal_to_error_dB"),
    ("SCHEMA", "RAW", "id", "block", "work_units", "repetition", "elapsed_ns", "cycles_or_NA"),
    ("SCHEMA", "BENCH", "id", "block", "work_units", "reps", "median_ns", "p95_ns", "p99_ns", "max_ns"),
    ("SCHEMA", "CYCLES", "id", "block", "work_units", "reps", "median_cycles", "p95_cycles", "p99_cycles", "max_cycles"),
}

ROW_LENGTHS = {
    "META": 6,
    "CORE": 5,
    "HEAP": 7,
    "CHECK": 5,
    "QUALITY": 7,
    "RAW": 7,
    "BENCH": 9,
    "CYCLES": 9,
    "SKIP": 4,
    "MEMORY_FAIL": 5,
    "SUMMARY": 3,
    "END": 1,
}


def _uint(value, where):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)", value):
        raise ValueError(f"{where}: expected an unsigned decimal integer")
    return int(value)


def _finite(value, where):
    try:
        result = float(value)
    except ValueError as exc:
        raise ValueError(f"{where}: expected a number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{where}: expected a finite number")
    return result


def _nearest_rank(values, numerator, denominator):
    ordered = sorted(values)
    index = (numerator * len(ordered) + denominator - 1) // denominator - 1
    return ordered[index]


def _percentiles(values):
    return [
        _nearest_rank(values, 1, 2),
        _nearest_rank(values, 19, 20),
        _nearest_rank(values, 99, 100),
        max(values),
    ]


def expected_workloads():
    """Return the deterministic workload inventory emitted by qualify.cpp.

    AES3 dot workloads are required on ESP32-S3: their inputs are 16-byte
    aligned and every configured block is a positive multiple of four. Memory
    workloads are handled separately because each region/size pair may emit a
    documented allocation SKIP instead of its two benchmark records.
    """
    expected = {
        ("observer_empty", 0, 0),
        ("life_scalar", 64 * 48, 64 * 48),
        ("life_interior", 64 * 48, 64 * 48),
    }
    for block in BENCH_BLOCKS:
        expected.update({
            ("dot_f32", block, block),
            ("dot4_f32", block, block),
            ("dot_q15_q30_i64", block, block),
            ("dot_f32_aes3", block, block),
            ("osc_float", block, block),
            ("osc_q15", block, block),
            ("pm_direct", block, block),
            ("pm_table", block, block),
            ("biquad_df1_reset", block, block),
            ("biquad_df2_reset", block, block),
            ("biquad_df2_aes3_reset", block, block),
            ("biquad_tdf2_reset", block, block),
            ("svf_reset", block, block),
            ("ladder4_reset", block, block * 4),
            ("modal_aos_32", block, block * 32),
            ("modal_soa_32", block, block * 32),
            ("fir64", block, block * 64),
            ("fir64_unroll", block, block * 64),
            ("decimate2_fir64", block, block * 64),
            ("fft_including_input_copy", block, block),
            ("fft_aes3_including_input_copy_bitrev", block, block),
            ("spectral_features", block, block // 2 + 1),
            ("delay_modulo_1024", block, block),
            ("delay_mask_1024", block, block),
            ("envelope_compressor_reset", block, block),
            ("tanh_libm", block, block),
            ("tanh_rational", block, block),
            ("particle_aos", block, block),
            ("particle_soa", block, block),
        })
    return expected


def expected_memory_workloads():
    return {
        (region, size): {
            (f"memory_{region}_dot", size, size),
            (f"memory_{region}_aes3", size, size),
        }
        for region in MEMORY_REGIONS
        for size in MEMORY_SIZES
    }


EXPECTED_QUALITY = {
    # Ordered per-report sample counts, followed by the Stats::report tolerance.
    "dot_float": ((10,), 2e-5),
    "dot_unroll4": ((10,), 2e-5),
    "dot_q15_quantized_inputs": ((10,), 0.0),
    "aes3_dot": ((5,), 2e-5),
    "osc_float_linear": ((48000,), 6e-6),
    "osc_q15_linear": ((48000,), 5e-5),
    "pm_table": ((48000,), 2e-5),
    "pm_direct_float": ((48000,), 3e-6),
    "biquad_df2": ((48000,), 2e-6),
    "biquad_df1": ((48000,), 2e-6),
    "biquad_tdf2": ((48000,), 2e-6),
    "svf_tpt": ((48000,), 2e-6),
    "ladder_linear_control": ((48000,), 2e-6),
    "aes3_biquad_vs_df2": ((4096,), 3e-6),
    "modal_aos": ((8192,), 2e-5),
    "modal_soa": ((8192,), 2e-5),
    "fir_scalar": ((512,), 2e-6),
    "fir_unroll": ((512,), 2e-6),
    "fir_decimate2": ((512,), 2e-6),
    "fft_vs_direct_dft": ((64, 128, 256, 512, 1024), 1e-4),
    "aes3_fft_vs_direct_dft": ((64, 128, 256, 512, 1024), 1e-4),
    "fractional_delay_modulo": ((8192,), 1e-7),
    "fractional_delay_mask": ((8192,), 1e-7),
    "linear_interp": ((8192,), 1e-7),
    "envelope": ((8192,), 1e-6),
    "compressor": ((8192,), 1e-6),
    "softclip": ((8192,), 1e-7),
    "rational_tanh_approx": ((8192,), 0.025),
    "particle_aos": ((1024,), 1e-7),
    "particle_soa": ((1024,), 1e-7),
}


def expected_quality_counts():
    """Return the per-ID QUALITY row multiplicity emitted by numerical()."""
    return {quality_id: len(samples) for quality_id, (samples, _limit) in EXPECTED_QUALITY.items()}


def expected_quality_sample_counts():
    """Return ordered per-report sample counts emitted by numerical()."""
    return {quality_id: samples for quality_id, (samples, _limit) in EXPECTED_QUALITY.items()}


def expected_quality_limits():
    """Return authoritative Stats::report tolerances for QUALITY IDs."""
    return {quality_id: limit for quality_id, (_samples, limit) in EXPECTED_QUALITY.items()}


# Non-QUALITY gates in the pinned ESP32-S3 qualify.cpp profile. Loop
# multiplicities are explicit so a capture cannot replace an omitted gate with
# an unrelated passing CHECK and keep SUMMARY internally consistent.
EXPECTED_TARGET_NON_QUALITY_CHECK_COUNTS = {
    "q15_fullscale": 1,
    "q15_limits": 1,
    "aes3_aligned_dispatch": 5,
    "aes3_refuse_misaligned_or_tail": 1,
    "phase_wrap_and_block_state": 1,
    "aes3_biquad_dispatch": 8,
    "aes3_biquad_refuse_unpadded": 1,
    "aes3_biquad_refuse_overlap": 1,
    "aes3_dot_refuse_null": 1,
    "aes3_fft_init": 1,
    "decimator_dc": 1,
    "decimator_nyquist": 1,
    "fft_accept_power2": 5,
    "aes3_fft_dispatch": 5,
    "spectral_centroid_bin": 1,
    "spectral_parseval": 1,
    "fft_refuse_invalid_length": 1,
    "life_seeded_equivalence": 1,
    "life_blinker": 1,
}

EXPECTED_TARGET_NON_QUALITY_CHECK_LIMITS = {
    **{check_id: 0.0 for check_id in EXPECTED_TARGET_NON_QUALITY_CHECK_COUNTS},
    "memory_dot_numeric": 0.0,
    "decimator_dc": 1e-6,
    "decimator_nyquist": 1e-6,
    "spectral_centroid_bin": 1e-4,
    "spectral_parseval": 1e-6,
}


def expected_check_limits():
    """Return target-pinned limits for every CHECK ID."""
    return {
        **expected_quality_limits(),
        **EXPECTED_TARGET_NON_QUALITY_CHECK_LIMITS,
    }


def expected_check_counts(skipped_memory_pairs=0):
    """Return pinned target CHECK multiplicities for this capture's SKIPs.

    Each allocated (region, size) pair in memory_bench emits one
    memory_dot_numeric CHECK. An explicit allocation SKIP emits no such CHECK.
    """
    memory_pair_count = len(expected_memory_workloads())
    if not 0 <= skipped_memory_pairs <= memory_pair_count:
        raise ValueError("Invalid number of skipped memory workload pairs")
    counts = {
        **expected_quality_counts(),
        **EXPECTED_TARGET_NON_QUALITY_CHECK_COUNTS,
    }
    allocated_memory_pairs = memory_pair_count - skipped_memory_pairs
    if allocated_memory_pairs:
        counts["memory_dot_numeric"] = allocated_memory_pairs
    return counts


def validate_text(text):
    """Validate a captured ESP32-S3 stream and return its benchmark details.

    Validation recomputes every nearest-rank time and cycle summary from the
    101 paired RAW observations. It checks transport-level capture structure,
    but it cannot authenticate which board or firmware produced the text.
    """
    try:
        rows = list(csv.reader(io.StringIO(text), strict=True))
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV: {exc}") from exc
    if not rows or any(not row for row in rows):
        raise ValueError("Empty capture or blank CSV row")

    allowed = set(ROW_LENGTHS) | {"SCHEMA"}
    for line_number, row in enumerate(rows, 1):
        if not row or row[0] not in allowed:
            kind = row[0] if row else "<blank>"
            raise ValueError(f"Line {line_number}: unknown record {kind!r}")
        if row[0] != "SCHEMA" and len(row) != ROW_LENGTHS[row[0]]:
            raise ValueError(f"Line {line_number}: malformed {row[0]} row")

    meta = [row for row in rows if row[0] == "META"]
    if len(meta) != 1 or meta[0][1:3] != ["physical-target", "esp32s3"]:
        raise ValueError("Require exactly one physical ESP32-S3 firmware capture; host data is not accepted")
    if meta[0][4] != "timer_ns_resolution" or not meta[0][3]:
        raise ValueError("Malformed target timer metadata")
    timer_resolution_ns = _uint(meta[0][5], "META timer resolution")
    if timer_resolution_ns != EXPECTED_TIMER_RESOLUTION_NS:
        raise ValueError(f"Expected {EXPECTED_TIMER_RESOLUTION_NS} ns target timer resolution")

    schema_rows = [tuple(row) for row in rows if row[0] == "SCHEMA"]
    if len(schema_rows) != len(EXPECTED_SCHEMAS) or set(schema_rows) != EXPECTED_SCHEMAS:
        raise ValueError("Missing, duplicated, or unexpected output schema declaration")

    core_rows = [row for row in rows if row[0] == "CORE"]
    if len(core_rows) != 1 or core_rows[0][1] != "main_task" or core_rows[0][3] != "configured_cpu_mhz":
        raise ValueError("Require exactly one well-formed main-task core record")
    core_id = _uint(core_rows[0][2], "CORE id")
    if core_id != EXPECTED_AUDIO_CORE:
        raise ValueError(f"DSP-03 target profile requires the main task on CPU{EXPECTED_AUDIO_CORE}")
    configured_cpu_mhz = _uint(core_rows[0][4], "CORE configured MHz")
    if configured_cpu_mhz == 0:
        raise ValueError("CORE configured frequency must be positive")

    heap_rows = [row for row in rows if row[0] == "HEAP"]
    if len(heap_rows) != 1 or heap_rows[0][1::2] != ["internal_free", "largest", "spiram_free"]:
        raise ValueError("Require exactly one well-formed target heap record")
    internal_free = _uint(heap_rows[0][2], "HEAP internal free")
    largest = _uint(heap_rows[0][4], "HEAP largest block")
    _uint(heap_rows[0][6], "HEAP PSRAM free")
    if largest > internal_free:
        raise ValueError("HEAP largest block exceeds internal free heap")

    checks = []
    checks_by_id = {}
    quality_by_id = {}
    for row in rows:
        if row[0] == "CHECK":
            if not row[1] or row[2] not in ("PASS", "FAIL"):
                raise ValueError("Malformed CHECK row")
            metric = _finite(row[3], f"CHECK {row[1]} metric")
            limit = _finite(row[4], f"CHECK {row[1]} limit")
            if metric < 0 or limit < 0:
                raise ValueError(f"CHECK {row[1]} metric and limit must be nonnegative")
            if row[2] == "PASS" and metric > limit:
                raise ValueError(f"CHECK {row[1]} reports PASS above its limit")
            checks.append(row)
            checks_by_id.setdefault(row[1], []).append(row)
        elif row[0] == "QUALITY":
            if not row[1]:
                raise ValueError("Empty QUALITY id")
            sample_count = _uint(row[2], f"QUALITY {row[1]} count")
            if sample_count == 0:
                raise ValueError(f"QUALITY {row[1]} has no samples")
            for field, value in zip(("max abs", "RMSE", "bias"), row[3:6]):
                number = _finite(value, f"QUALITY {row[1]} {field}")
                if field != "bias" and number < 0:
                    raise ValueError(f"QUALITY {row[1]} {field} must be nonnegative")
            try:
                signal_error_db = float(row[6])
            except ValueError as exc:
                raise ValueError(f"QUALITY {row[1]} signal/error ratio is not numeric") from exc
            if math.isnan(signal_error_db) or signal_error_db == -math.inf:
                raise ValueError(f"QUALITY {row[1]} signal/error ratio is invalid")
            quality_by_id.setdefault(row[1], []).append(row)

    actual_quality_counts = {quality_id: len(values) for quality_id, values in quality_by_id.items()}
    if actual_quality_counts != expected_quality_counts():
        missing_quality = expected_quality_counts().items() - actual_quality_counts.items()
        unexpected_quality = actual_quality_counts.items() - expected_quality_counts().items()
        raise ValueError(
            f"QUALITY inventory differs from target numerical checks; missing={sorted(missing_quality)}, "
            f"unexpected={sorted(unexpected_quality)}"
        )

    raw = {}
    raw_order = {}
    raw_positions = {}
    bench = {}
    bench_positions = {}
    cycles = {}
    cycle_positions = {}
    skipped = []
    skipped_by_key = {}
    memory_failures = []

    for position, row in enumerate(rows):
        kind = row[0]
        if kind == "RAW":
            if not row[1]:
                raise ValueError("RAW row has an empty benchmark id")
            key = (row[1], _uint(row[2], "RAW block"), _uint(row[3], "RAW work units"))
            index = _uint(row[4], f"RAW {key} repetition")
            elapsed_ns = _uint(row[5], f"RAW {key} elapsed ns")
            if elapsed_ns % timer_resolution_ns:
                raise ValueError(f"RAW {key} elapsed time is not a multiple of the {timer_resolution_ns} ns timer resolution")
            cycle_count = _uint(row[6], f"RAW {key} cycles")
            samples = raw.setdefault(key, {})
            order = raw_order.setdefault(key, [])
            positions = raw_positions.setdefault(key, [])
            if index in samples:
                raise ValueError(f"Duplicate RAW sample {key} repetition {index}")
            if index != len(order):
                raise ValueError(f"Reordered or missing RAW sample {key}: expected index {len(order)}, got {index}")
            samples[index] = (elapsed_ns, cycle_count)
            order.append(index)
            positions.append(position)
        elif kind in ("BENCH", "CYCLES"):
            if not row[1]:
                raise ValueError(f"{kind} row has an empty benchmark id")
            key = (row[1], _uint(row[2], f"{kind} block"), _uint(row[3], f"{kind} work units"))
            reps = _uint(row[4], f"{kind} repetitions")
            values = [_uint(value, f"{kind} {key} percentile") for value in row[5:9]]
            if reps != REPETITIONS or values != sorted(values):
                raise ValueError(f"Invalid {kind} repetition count or percentile ordering for {key}")
            table, positions = (bench, bench_positions) if kind == "BENCH" else (cycles, cycle_positions)
            if key in table:
                raise ValueError(f"Duplicate {kind} row for {key}")
            table[key] = values
            positions[key] = position
        elif kind == "SKIP":
            size = _uint(row[2], "SKIP size")
            if row[1] not in ("memory_internal", "memory_psram") or size not in MEMORY_SIZES or row[3] != "allocation_unavailable":
                raise ValueError("Malformed SKIP row")
            skip_key = (row[1], size)
            if skip_key in skipped_by_key:
                raise ValueError(f"Duplicate SKIP row for {skip_key}")
            skipped_by_key[skip_key] = row[3]
            skipped.append(row[1:])
        elif kind == "MEMORY_FAIL":
            if not row[1] or _uint(row[2], "MEMORY_FAIL size") == 0:
                raise ValueError("Malformed MEMORY_FAIL row")
            _finite(row[3], "MEMORY_FAIL reference")
            _finite(row[4], "MEMORY_FAIL result")
            memory_failures.append(row[1:])

    if not raw or not bench or not cycles:
        raise ValueError("Target capture must contain RAW, BENCH, and CYCLES rows")
    if set(raw) != set(bench) or set(cycles) != set(bench):
        raise ValueError("RAW, BENCH, and CYCLES workload keys do not match")

    actual_workloads = set(bench)
    required_workloads = expected_workloads()
    memory_workloads = expected_memory_workloads()
    all_expected_workloads = required_workloads | set().union(*memory_workloads.values())
    unexpected_workloads = actual_workloads - all_expected_workloads
    if unexpected_workloads:
        raise ValueError(f"Unexpected target benchmark workload keys: {sorted(unexpected_workloads)}")
    missing_required = required_workloads - actual_workloads
    if missing_required:
        raise ValueError(f"Missing required target benchmark workloads: {sorted(missing_required)}")
    for (region, size), workloads in memory_workloads.items():
        present = actual_workloads & workloads
        skip_key = (f"memory_{region}", size)
        if present == workloads:
            if skip_key in skipped_by_key:
                raise ValueError(f"Memory workload is both benchmarked and skipped: {skip_key}")
        elif not present and skip_key in skipped_by_key:
            continue
        else:
            raise ValueError(f"Incomplete or unaccounted memory workload pair for {skip_key}")
    expected_skip_keys = {
        (f"memory_{region}", size)
        for region, size in memory_workloads
    }
    unexpected_skips = set(skipped_by_key) - expected_skip_keys
    if unexpected_skips:
        raise ValueError(f"Unexpected target workload SKIP records: {sorted(unexpected_skips)}")

    actual_check_counts = {check_id: len(values) for check_id, values in checks_by_id.items()}
    required_check_counts = expected_check_counts(skipped_memory_pairs=len(skipped_by_key))
    if actual_check_counts != required_check_counts:
        missing_checks = required_check_counts.items() - actual_check_counts.items()
        unexpected_checks = actual_check_counts.items() - required_check_counts.items()
        raise ValueError(
            f"CHECK inventory differs from target qualification gates; "
            f"missing={sorted(missing_checks)}, unexpected={sorted(unexpected_checks)}"
        )

    expected_limits = expected_check_limits()
    for check in checks:
        expected_limit = expected_limits[check[1]]
        actual_limit = _finite(check[4], f"CHECK {check[1]} limit")
        if actual_limit != expected_limit:
            raise ValueError(f"CHECK {check[1]} limit differs from target qualification threshold")

    results = {}
    for key, samples in raw.items():
        if len(samples) != REPETITIONS or set(samples) != set(range(REPETITIONS)):
            raise ValueError(f"Incomplete RAW samples for {key}: expected repetitions 0..{REPETITIONS - 1}")
        if not (max(raw_positions[key]) < bench_positions[key] < cycle_positions[key]):
            raise ValueError(f"BENCH/CYCLES summary precedes RAW samples for {key}")
        elapsed = [samples[index][0] for index in range(REPETITIONS)]
        cycle_counts = [samples[index][1] for index in range(REPETITIONS)]
        if bench[key] != _percentiles(elapsed):
            raise ValueError(f"BENCH percentiles do not reproduce RAW elapsed times for {key}")
        if cycles[key] != _percentiles(cycle_counts):
            raise ValueError(f"CYCLES percentiles do not reproduce RAW cycle counts for {key}")

        public_key = (key[0], key[1])
        if public_key in results:
            raise ValueError(f"Ambiguous budget key {public_key}: multiple work-unit counts")
        results[public_key] = bench[key]

    summary = [row for row in rows if row[0] == "SUMMARY"]
    ends = [position for position, row in enumerate(rows) if row[0] == "END"]
    if len(summary) != 1 or len(ends) != 1:
        raise ValueError("Capture must contain exactly one final END and one SUMMARY")
    if ends[0] != len(rows) - 1 or ends[0] == 0 or rows[ends[0] - 1][0] != "SUMMARY":
        raise ValueError("SUMMARY must immediately precede the final END")
    checks_count = _uint(summary[0][1], "SUMMARY check count")
    failures_count = _uint(summary[0][2], "SUMMARY failure count")
    check_failures = sum(row[2] == "FAIL" for row in checks)
    if checks_count == 0 or checks_count != len(checks) or failures_count != check_failures:
        raise ValueError("SUMMARY counters do not agree with CHECK rows")

    for quality_id, quality_rows in quality_by_id.items():
        expected_samples = expected_quality_sample_counts()[quality_id]
        actual_samples = tuple(_uint(row[2], f"QUALITY {quality_id} count") for row in quality_rows)
        if actual_samples != expected_samples:
            raise ValueError(f"QUALITY sample counts do not match target numerical checks for {quality_id}")
        matching_checks = checks_by_id.get(quality_id, [])
        if len(matching_checks) != len(quality_rows):
            raise ValueError(f"QUALITY/CHECK row counts do not match for {quality_id}")
        for check, quality in zip(matching_checks, quality_rows):
            if check[3] != quality[3]:
                raise ValueError(f"CHECK metric and QUALITY max_abs disagree for {quality_id}")
            max_abs = _finite(quality[3], f"QUALITY {quality_id} max abs")
            limit = _finite(check[4], f"CHECK {quality_id} limit")
            expected_status = "PASS" if max_abs <= limit else "FAIL"
            if check[2] != expected_status:
                raise ValueError(f"CHECK status does not agree with QUALITY max_abs for {quality_id}")

    if failures_count != 0 or memory_failures:
        raise ValueError("Capture contains one or more failed qualification checks")

    return {
        "results": results,
        "benchmark_rows": len(bench),
        "raw_observations": sum(len(values) for values in raw.values()),
        "skipped_workloads": skipped,
        "checks": checks_count,
        "failures": failures_count,
        "core_id": core_id,
        "configured_cpu_mhz": configured_cpu_mhz,
        "timer_resolution_ns": timer_resolution_ns,
    }


def validate_capture(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"Cannot read capture: {exc}") from exc
    return validate_text(text)


def load(path):
    """Return measured ns percentiles keyed by (benchmark id, block frames)."""
    return validate_capture(path)["results"]


def model(fs, block, clock, reserve, items, values):
    if fs <= 0 or block <= 0 or clock <= 0 or not 0 <= reserve < 1:
        raise ValueError("Invalid parameters")
    period = 1e9 * block / fs
    costs = []
    for name, count in items:
        if count < 1:
            raise ValueError("Invalid multiplicity")
        p = values[(name, block)]
        costs.append({"kernel": name, "count": count, "observed_max_ns": p[-1], "sum_max_ns": count * p[-1]})
    total = sum(cost["sum_max_ns"] for cost in costs)
    return {
        "class": "DERIVED",
        "period_ns": period,
        "nominal_cycles_per_core": clock * 1e6 * period / 1e9,
        "reserve_fraction": reserve,
        "budget_ns": period * (1 - reserve),
        "sum_isolated_max_ns": total,
        "remaining_ns": period * (1 - reserve) - total,
        "fits_model": total <= period * (1 - reserve),
        "items": costs,
        "limitations": "Sum of isolated observed maxima, not a bound or a measured combined workload. No USB/ISR/RTOS/clock or cache contention guarantee.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--sample-rate", type=int, default=48000)
    parser.add_argument("--block", type=int, default=64)
    parser.add_argument("--clock-mhz", type=int, help="override only for no-capture model runs; target captures supply their configured clock")
    parser.add_argument("--reserve", type=float, default=0.5)
    parser.add_argument("--kernel", action="append", default=[], help="benchmark_id:count")
    args = parser.parse_args()
    try:
        items = [(item.rsplit(":", 1)[0], int(item.rsplit(":", 1)[1])) for item in args.kernel]
        if items and not args.capture:
            raise ValueError("Measured costs require capture")
        details = validate_capture(args.capture) if args.capture else None
        if details:
            values = details["results"]
            if args.clock_mhz is not None and args.clock_mhz != details["configured_cpu_mhz"]:
                raise ValueError("--clock-mhz must match the configured frequency recorded in the target capture")
            clock_mhz = details["configured_cpu_mhz"]
        else:
            values = {}
            clock_mhz = args.clock_mhz if args.clock_mhz is not None else DEFAULT_CLOCK_MHZ
        result = model(args.sample_rate, args.block, clock_mhz, args.reserve, items, values)
        if details:
            result["capture_validation"] = {
                "class": "PHYSICAL-UNVERIFIED-CAPTURE",
                "benchmark_rows": details["benchmark_rows"],
                "raw_observations": details["raw_observations"],
                "skipped_workloads": details["skipped_workloads"],
                "checks": details["checks"],
                "failures": details["failures"],
                "core_id": details["core_id"],
                "configured_cpu_mhz": details["configured_cpu_mhz"],
                "timer_resolution_ns": details["timer_resolution_ns"],
            }
        print(json.dumps(result, indent=2))
    except (KeyError, ValueError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
