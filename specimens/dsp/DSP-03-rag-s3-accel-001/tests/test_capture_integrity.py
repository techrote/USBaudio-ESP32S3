import json
import hashlib
import re
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import budget
import capture


SCHEMAS = [
    "SCHEMA,CHECK,id,status,max_or_indicator,limit",
    "SCHEMA,QUALITY,id,count,max_abs,rmse,bias,signal_to_error_dB",
    "SCHEMA,RAW,id,block,work_units,repetition,elapsed_ns,cycles_or_NA",
    "SCHEMA,BENCH,id,block,work_units,reps,median_ns,p95_ns,p99_ns,max_ns",
    "SCHEMA,CYCLES,id,block,work_units,reps,median_cycles,p95_cycles,p99_cycles,max_cycles",
]


def nearest(values, numerator, denominator):
    ordered = sorted(values)
    return ordered[(numerator * len(ordered) + denominator - 1) // denominator - 1]


def percentile_fields(values):
    return [nearest(values, 1, 2), nearest(values, 19, 20), nearest(values, 99, 100), max(values)]


def synthetic_check_count():
    return sum(budget.expected_check_counts(skipped_memory_pairs=1).values())


def valid_capture_lines():
    times = [1000000 + index * 1000 for index in range(101)]
    cycles = [2400 + index * 3 for index in range(101)]
    lines = [
        "META,physical-target,esp32s3,5.5.6,timer_ns_resolution,1000",
        "CORE,main_task,0,configured_cpu_mhz,240",
        "HEAP,internal_free,180000,largest,120000,spiram_free,2000000",
        *SCHEMAS,
    ]
    quality_pairs = [
        (quality_id, 0, 0)
        for quality_id, count in budget.expected_quality_counts().items()
        for _ in range(count)
    ]
    for quality_id, maximum, limit in quality_pairs:
        status = "PASS" if maximum <= limit else "FAIL"
        lines.append(f"CHECK,{quality_id},{status},{maximum},{limit}")
        lines.append(f"QUALITY,{quality_id},512,{maximum},0,0,inf")
    non_quality_checks = {
        **budget.EXPECTED_TARGET_NON_QUALITY_CHECK_COUNTS,
        "memory_dot_numeric": len(budget.expected_memory_workloads()) - 1,
    }
    for check_id, count in non_quality_checks.items():
        lines.extend(f"CHECK,{check_id},PASS,0,0" for _ in range(count))

    workloads = budget.expected_workloads() | set().union(*budget.expected_memory_workloads().values())
    skipped_memory = ("memory_psram", 32768)
    lines.append("SKIP,memory_psram,32768,allocation_unavailable")
    for benchmark_id, block, work_units in sorted(workloads):
        if benchmark_id.startswith("memory_psram_") and block == skipped_memory[1]:
            continue
        for index, (elapsed, cycle_count) in enumerate(zip(times, cycles)):
            lines.append(f"RAW,{benchmark_id},{block},{work_units},{index},{elapsed},{cycle_count}")
        p = percentile_fields(times)
        c = percentile_fields(cycles)
        lines.append(f"BENCH,{benchmark_id},{block},{work_units},101," + ",".join(map(str, p)))
        lines.append(f"CYCLES,{benchmark_id},{block},{work_units},101," + ",".join(map(str, c)))
    lines.extend((f"SUMMARY,{synthetic_check_count()},0", "END"))
    return lines


def capture_text(lines=None):
    return "\n".join(valid_capture_lines() if lines is None else lines) + "\n"


class CaptureIntegrityTests(unittest.TestCase):
    def test_validator_inventory_tracks_qualifier_source_ids(self):
        source = (Path(__file__).resolve().parents[1] / "qualify.cpp").read_text(encoding="utf-8")
        reported_ids = set(re.findall(r'\.report\("([^"]+)"', source))
        benchmark_ids = set(re.findall(r'bench\("([^"]+)"', source))
        benchmark_ids.update(re.findall(r'"(memory_(?:internal|psram)_(?:dot|aes3))"', source))
        self.assertEqual(reported_ids, set(budget.expected_quality_counts()))
        self.assertEqual(benchmark_ids, {workload[0] for workload in budget.expected_workloads()} | {
            workload[0]
            for workloads in budget.expected_memory_workloads().values()
            for workload in workloads
        })

    def test_target_workload_inventory_matches_pinned_profile(self):
        expected_ids = set(
            "observer_empty life_scalar life_interior dot_f32 dot4_f32 dot_q15_q30_i64 dot_f32_aes3 "
            "osc_float osc_q15 pm_direct pm_table biquad_df1_reset biquad_df2_reset biquad_df2_aes3_reset "
            "biquad_tdf2_reset svf_reset ladder4_reset modal_aos_32 modal_soa_32 fir64 fir64_unroll "
            "decimate2_fir64 fft_including_input_copy fft_aes3_including_input_copy_bitrev spectral_features "
            "delay_modulo_1024 delay_mask_1024 envelope_compressor_reset tanh_libm tanh_rational particle_aos particle_soa"
            .split()
        )
        workloads = budget.expected_workloads()
        self.assertEqual(len(workloads), 148)
        self.assertEqual({workload[0] for workload in workloads}, expected_ids)
        self.assertEqual({workload[1] for workload in workloads}, {0, 32, 64, 128, 256, 512, 3072})
        linear_ids = {
            "dot_f32", "dot4_f32", "dot_q15_q30_i64", "dot_f32_aes3", "osc_float", "osc_q15",
            "pm_direct", "pm_table", "biquad_df1_reset", "biquad_df2_reset", "biquad_df2_aes3_reset",
            "biquad_tdf2_reset", "svf_reset", "fft_including_input_copy",
            "fft_aes3_including_input_copy_bitrev", "delay_modulo_1024", "delay_mask_1024",
            "envelope_compressor_reset", "tanh_libm", "tanh_rational", "particle_aos", "particle_soa",
        }
        pinned_inventory = {
            ("observer_empty", 0, 0), ("life_scalar", 3072, 3072), ("life_interior", 3072, 3072),
        }
        for block in budget.BENCH_BLOCKS:
            pinned_inventory.update((benchmark_id, block, block) for benchmark_id in linear_ids)
            pinned_inventory.update({
                ("ladder4_reset", block, block * 4),
                ("modal_aos_32", block, block * 32),
                ("modal_soa_32", block, block * 32),
                ("fir64", block, block * 64),
                ("fir64_unroll", block, block * 64),
                ("decimate2_fir64", block, block * 64),
                ("spectral_features", block, block // 2 + 1),
            })
        self.assertEqual(workloads, pinned_inventory)
        quality_counts = budget.expected_quality_counts()
        self.assertEqual(sum(quality_counts.values()), 38)
        self.assertEqual(set(quality_counts), set(
            "dot_float dot_unroll4 dot_q15_quantized_inputs aes3_dot osc_float_linear osc_q15_linear "
            "pm_table pm_direct_float biquad_df2 biquad_df1 biquad_tdf2 svf_tpt ladder_linear_control "
            "aes3_biquad_vs_df2 modal_aos modal_soa fir_scalar fir_unroll fir_decimate2 "
            "fft_vs_direct_dft aes3_fft_vs_direct_dft fractional_delay_modulo fractional_delay_mask "
            "linear_interp envelope compressor softclip rational_tanh_approx particle_aos particle_soa".split()
        ))
        self.assertEqual(quality_counts["fft_vs_direct_dft"], 5)
        self.assertEqual(quality_counts["aes3_fft_vs_direct_dft"], 5)
        memory = budget.expected_memory_workloads()
        self.assertEqual(len(memory), 8)
        self.assertEqual(sum(len(workloads) for workloads in memory.values()), 16)

    def test_replays_raw_time_and_cycle_summaries(self):
        details = budget.validate_text(capture_text())
        self.assertEqual(details["benchmark_rows"], len(budget.expected_workloads()) + len(set().union(*budget.expected_memory_workloads().values())) - 2)
        self.assertEqual(details["raw_observations"], details["benchmark_rows"] * 101)
        self.assertEqual(details["results"][("osc_float", 64)], percentile_fields([1000000 + i * 1000 for i in range(101)]))
        self.assertEqual(details["checks"], synthetic_check_count())
        self.assertEqual(details["failures"], 0)
        self.assertEqual(details["core_id"], 0)
        self.assertEqual(details["configured_cpu_mhz"], 240)
        self.assertEqual(details["timer_resolution_ns"], 1000)
        self.assertEqual(details["skipped_workloads"], [["memory_psram", "32768", "allocation_unavailable"]])

    def test_target_check_inventory_matches_pinned_qualifier(self):
        source = (Path(__file__).resolve().parents[1] / "qualify.cpp").read_text(encoding="utf-8")
        source_gate_ids = set(re.findall(r'\bgate\("([^"]+)"', source))
        expected_non_quality_counts = {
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
        self.assertEqual(budget.EXPECTED_TARGET_NON_QUALITY_CHECK_COUNTS, expected_non_quality_counts)
        self.assertEqual(
            source_gate_ids,
            set(expected_non_quality_counts) | {"memory_dot_numeric"},
        )
        self.assertEqual(budget.expected_check_counts(skipped_memory_pairs=0)["memory_dot_numeric"], 8)
        self.assertEqual(budget.expected_check_counts(skipped_memory_pairs=1)["memory_dot_numeric"], 7)
        self.assertNotIn("memory_dot_numeric", budget.expected_check_counts(skipped_memory_pairs=8))
        self.assertEqual(synthetic_check_count(), 83)

    def test_rejects_missing_target_check_replaced_by_arbitrary_pass(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("CHECK,decimator_dc,"))
        lines[index] = "CHECK,arbitrary_replacement,PASS,0,0"
        self.assertRaisesRegex(
            ValueError,
            "CHECK inventory differs from target qualification gates",
            budget.validate_text,
            capture_text(lines),
        )

    def test_accepts_repeated_target_quality_ids(self):
        details = budget.validate_text(capture_text())
        self.assertEqual(details["checks"], synthetic_check_count())

    def test_rejects_missing_complete_benchmark_workload(self):
        lines = valid_capture_lines()
        missing = ("dot_f32", 64, 64)
        lines = [
            line for line in lines
            if not (
                line.startswith(("RAW,", "BENCH,", "CYCLES,"))
                and tuple([line.split(",")[1], int(line.split(",")[2]), int(line.split(",")[3])]) == missing
            )
        ]
        self.assertRaisesRegex(ValueError, "Missing required target benchmark workloads", budget.validate_text, capture_text(lines))

    def test_rejects_quality_max_abs_mismatch(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("QUALITY,fft_vs_direct_dft,"))
        fields = lines[index].split(",")
        fields[3] = "0.25"
        lines[index] = ",".join(fields)
        self.assertRaisesRegex(ValueError, "CHECK metric and QUALITY max_abs disagree", budget.validate_text, capture_text(lines))

    def test_rejects_missing_quality_and_matching_check_pair(self):
        lines = valid_capture_lines()
        lines = [
            line for line in lines
            if not line.startswith(("CHECK,dot_float,", "QUALITY,dot_float,"))
        ]
        summary = next(i for i, line in enumerate(lines) if line.startswith("SUMMARY,"))
        lines[summary] = f"SUMMARY,{synthetic_check_count() - 1},0"
        self.assertRaisesRegex(ValueError, "QUALITY inventory differs", budget.validate_text, capture_text(lines))

    def test_rejects_quality_derived_status_mismatch(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("CHECK,fft_vs_direct_dft,"))
        lines[index] = lines[index].replace(",PASS,", ",FAIL,")
        summary = next(i for i, line in enumerate(lines) if line.startswith("SUMMARY,"))
        lines[summary] = f"SUMMARY,{synthetic_check_count()},1"
        self.assertRaisesRegex(ValueError, "CHECK status does not agree with QUALITY", budget.validate_text, capture_text(lines))

    def test_rejects_numeric_only_check_passing_above_limit(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("CHECK,decimator_dc,"))
        lines[index] = "CHECK,decimator_dc,PASS,0.1,0.000001"
        self.assertRaisesRegex(ValueError, "reports PASS above its limit", budget.validate_text, capture_text(lines))

    def test_rejects_non_cpu0_target_profile(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("CORE,"))
        lines[index] = "CORE,main_task,1,configured_cpu_mhz,240"
        self.assertRaisesRegex(ValueError, "requires the main task on CPU0", budget.validate_text, capture_text(lines))

    def test_rejects_unpinned_timer_resolution_and_impossible_samples(self):
        lines = valid_capture_lines()
        lines[0] = lines[0].rsplit(",", 1)[0] + ",500"
        self.assertRaisesRegex(ValueError, "Expected 1000 ns target timer resolution", budget.validate_text, capture_text(lines))

        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("RAW,"))
        fields = lines[index].split(",")
        fields[5] = "1000001"
        lines[index] = ",".join(fields)
        self.assertRaisesRegex(ValueError, "not a multiple of the 1000 ns timer resolution", budget.validate_text, capture_text(lines))

    def test_budget_uses_only_validated_maximum(self):
        values = budget.validate_text(capture_text())["results"]
        result = budget.model(48000, 64, 240, 0.5, [("osc_float", 2)], values)
        self.assertEqual(result["sum_isolated_max_ns"], 2 * 1100000)

    def test_rejects_missing_raw_sample(self):
        lines = valid_capture_lines()
        del lines[next(i for i, line in enumerate(lines) if line.startswith("RAW,"))]
        self.assertRaisesRegex(ValueError, "Reordered or missing RAW sample|Incomplete RAW samples", budget.validate_text, capture_text(lines))

    def test_rejects_duplicate_raw_index(self):
        lines = valid_capture_lines()
        first = next(line for line in lines if line.startswith("RAW,"))
        insert_at = next(i for i, line in enumerate(lines) if line.startswith("BENCH,"))
        lines.insert(insert_at, first)
        self.assertRaisesRegex(ValueError, "Duplicate RAW sample", budget.validate_text, capture_text(lines))

    def test_rejects_reordered_raw_indices(self):
        lines = valid_capture_lines()
        raw_indexes = [i for i, line in enumerate(lines) if line.startswith("RAW,")]
        lines[raw_indexes[0]], lines[raw_indexes[1]] = lines[raw_indexes[1]], lines[raw_indexes[0]]
        self.assertRaisesRegex(ValueError, "Reordered or missing RAW sample", budget.validate_text, capture_text(lines))

    def test_rejects_summaries_that_precede_raw_samples(self):
        lines = valid_capture_lines()
        raw_rows = [line for line in lines if line.startswith("RAW,")]
        remaining = [line for line in lines if not line.startswith("RAW,")]
        cycle_index = next(i for i, line in enumerate(remaining) if line.startswith("CYCLES,"))
        remaining[cycle_index + 1:cycle_index + 1] = raw_rows
        self.assertRaisesRegex(ValueError, "summary precedes RAW samples", budget.validate_text, capture_text(remaining))

    def test_rejects_elapsed_percentile_mismatch(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("BENCH,"))
        fields = lines[index].split(",")
        fields[-1] = str(int(fields[-1]) + 1)
        lines[index] = ",".join(fields)
        self.assertRaisesRegex(ValueError, "BENCH percentiles do not reproduce", budget.validate_text, capture_text(lines))

    def test_rejects_cycle_percentile_mismatch(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("CYCLES,"))
        fields = lines[index].split(",")
        fields[-1] = str(int(fields[-1]) + 1)
        lines[index] = ",".join(fields)
        self.assertRaisesRegex(ValueError, "CYCLES percentiles do not reproduce", budget.validate_text, capture_text(lines))

    def test_rejects_missing_cycle_summary(self):
        lines = [line for line in valid_capture_lines() if not line.startswith("CYCLES,")]
        self.assertRaisesRegex(ValueError, "RAW, BENCH, and CYCLES", budget.validate_text, capture_text(lines))

    def test_rejects_capture_without_complete_end_marker(self):
        lines = valid_capture_lines()[:-1]
        self.assertRaisesRegex(ValueError, "final END", budget.validate_text, capture_text(lines))

    def test_rejects_failure_counter_and_check_row_disagreement(self):
        lines = valid_capture_lines()
        summary = next(i for i, line in enumerate(lines) if line.startswith("SUMMARY,"))
        lines[summary] = "SUMMARY,1,1"
        self.assertRaisesRegex(ValueError, "SUMMARY counters", budget.validate_text, capture_text(lines))

    def test_rejects_silent_check_failure(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("CHECK,"))
        lines[index] = lines[index].replace(",PASS,", ",FAIL,")
        lines[next(i for i, line in enumerate(lines) if line.startswith("SUMMARY,"))] = f"SUMMARY,{synthetic_check_count()},1"
        self.assertRaisesRegex(ValueError, "CHECK status does not agree with QUALITY", budget.validate_text, capture_text(lines))

    def test_rejects_quality_failure_even_when_rows_agree(self):
        lines = valid_capture_lines()
        check_index = next(i for i, line in enumerate(lines) if line.startswith("CHECK,dot_float,"))
        quality_index = next(i for i, line in enumerate(lines) if line.startswith("QUALITY,dot_float,"))
        lines[check_index] = "CHECK,dot_float,FAIL,1,0"
        lines[quality_index] = "QUALITY,dot_float,512,1,0,0,inf"
        lines[next(i for i, line in enumerate(lines) if line.startswith("SUMMARY,"))] = f"SUMMARY,{synthetic_check_count()},1"
        self.assertRaisesRegex(ValueError, "failed qualification checks", budget.validate_text, capture_text(lines))

    def test_rejects_truncated_or_malformed_raw_row(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("RAW,"))
        lines[index] = "RAW,osc_float,64,64,0,not-a-time,2400"
        self.assertRaisesRegex(ValueError, "unsigned decimal integer", budget.validate_text, capture_text(lines))

    def test_rejects_host_capture_for_target_budget(self):
        lines = valid_capture_lines()
        lines[0] = "META,host-native,not-target,5.5.6,timer_ns_resolution,1000"
        self.assertRaisesRegex(ValueError, "physical ESP32-S3", budget.validate_text, capture_text(lines))

    def test_rejects_wrong_or_duplicate_schema(self):
        lines = valid_capture_lines()
        lines[3] = "SCHEMA,RAW,id,block,work_units,iteration,elapsed_ns,cycles_or_NA"
        self.assertRaisesRegex(ValueError, "schema declaration", budget.validate_text, capture_text(lines))
        lines = valid_capture_lines()
        lines.insert(4, lines[3])
        self.assertRaisesRegex(ValueError, "schema declaration", budget.validate_text, capture_text(lines))

    def test_capture_writes_hash_receipt_for_valid_log(self):
        source = "ROM boot text\nI (100) ignored debug line\n" + capture_text()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log_path = root / "serial.log"
            output_path = root / "target.csv"
            source_bytes = source.encode("utf-8")
            log_path.write_bytes(source_bytes)
            receipt = capture.run(log_path, output_path)
            self.assertEqual(receipt["validation"], "PASS")
            self.assertEqual(receipt["source_log_sha256"], hashlib.sha256(source_bytes).hexdigest())
            self.assertEqual(receipt["csv_sha256"], hashlib.sha256(output_path.read_bytes()).hexdigest())
            self.assertEqual(receipt["raw_observations"], receipt["benchmark_rows"] * 101)
            self.assertEqual(receipt["core_id"], 0)
            self.assertEqual(receipt["configured_cpu_mhz"], 240)
            self.assertNotIn("ignored debug line", output_path.read_text(encoding="utf-8"))

    def test_capture_preserves_rejected_csv_but_raises(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("BENCH,"))
        fields = lines[index].split(",")
        fields[-1] = str(int(fields[-1]) + 1)
        lines[index] = ",".join(fields)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log_path = root / "bad.log"
            output_path = root / "rejected.csv"
            log_path.write_text(capture_text(lines), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "percentiles do not reproduce"):
                capture.run(log_path, output_path)
            self.assertTrue(output_path.exists())
            self.assertIn("BENCH,", output_path.read_text(encoding="utf-8"))

    def test_capture_cli_emits_success_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log_path = root / "serial.log"
            output_path = root / "target.csv"
            log_path.write_text(capture_text(), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(Path(capture.__file__)), str(log_path), str(output_path)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            receipt = json.loads(completed.stdout)
            self.assertEqual(receipt["validation"], "PASS")
            self.assertEqual(receipt["class"], "PHYSICAL-UNVERIFIED-CAPTURE")

    def test_capture_cli_returns_failure_and_keeps_rejected_file(self):
        lines = valid_capture_lines()
        index = next(i for i, line in enumerate(lines) if line.startswith("BENCH,"))
        fields = lines[index].split(",")
        fields[-1] = str(int(fields[-1]) + 1)
        lines[index] = ",".join(fields)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log_path = root / "bad.log"
            output_path = root / "rejected.csv"
            log_path.write_text(capture_text(lines), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(Path(capture.__file__)), str(log_path), str(output_path)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 2, completed.stdout)
            self.assertIn("BENCH percentiles do not reproduce", completed.stderr)
            self.assertTrue(output_path.exists())

    def test_budget_cli_emits_validated_capture_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            capture_path = Path(directory) / "target.csv"
            capture_path.write_text(capture_text(), encoding="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    str(Path(budget.__file__)),
                    "--capture", str(capture_path),
                    "--block", "64",
                    "--kernel", "osc_float:2",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads(completed.stdout)
            self.assertEqual(result["class"], "DERIVED")
            self.assertEqual(result["capture_validation"]["class"], "PHYSICAL-UNVERIFIED-CAPTURE")
            self.assertEqual(
                result["capture_validation"]["raw_observations"],
                result["capture_validation"]["benchmark_rows"] * 101,
            )
            self.assertEqual(result["capture_validation"]["core_id"], 0)
            self.assertEqual(result["capture_validation"]["configured_cpu_mhz"], 240)
            self.assertEqual(result["sum_isolated_max_ns"], 2200000)

    def test_budget_cli_rejects_clock_override_that_disagrees_with_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            capture_path = Path(directory) / "target.csv"
            capture_path.write_text(capture_text(), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(Path(budget.__file__)), "--capture", str(capture_path), "--clock-mhz", "160"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 2, completed.stdout)
            self.assertIn("must match the configured frequency", completed.stderr)


if __name__ == "__main__":
    unittest.main()
