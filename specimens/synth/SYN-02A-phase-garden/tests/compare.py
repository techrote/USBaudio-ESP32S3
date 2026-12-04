#!/usr/bin/env python3
"""Compile and measure the actual oscillator alternatives; host evidence only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cc", default=os.environ.get("CC", "gcc"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    records = []
    configurations = [("table-256", ["-DPG_TABLE_BITS=8"]),
                      ("table-1024", ["-DPG_TABLE_BITS=10"]),
                      ("table-4096", ["-DPG_TABLE_BITS=12"]),
                      ("libm-sinf", ["-DPG_USE_LIBM_SINE=1"])]
    with tempfile.TemporaryDirectory(prefix="phase-garden-comparison-") as work:
        for name, options in configurations:
            binary = Path(work) / name
            command = [args.cc, "-std=c11", "-O3", "-Wall", "-Wextra", "-Wpedantic",
                       "-Werror", "-ffp-contract=off", *options, str(root / "synth.c"),
                       str(root / "tests/benchmark_sine.c"), "-lm", "-o", str(binary)]
            subprocess.run(command, check=True)
            record = json.loads(subprocess.check_output([str(binary)], text=True))
            record["name"] = name
            record["median_seconds"] = statistics.median(record["repeat_seconds"])
            record["quality_gate_max_error_5e-6"] = record["lookup_max_error"] <= 5e-6
            record["compile_options"] = command[1:command.index(str(root / "synth.c"))]
            records.append(record)
    result = {"schema": 1, "specimen": "SYN-02A", "evidence": "HOST-REPRODUCED",
              "target_timing": "NOT-RUN", "host": platform.platform(),
              "compiler": subprocess.check_output([args.cc, "--version"], text=True).splitlines()[0],
              "source_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                                for name in ["synth.c", "synth.h", "tests/benchmark_sine.c", "tests/compare.py"]},
              "records": records,
              "interpretation": "Same phase vectors, calls and error metric. Timing ranks apply to this host only. Table-256 is retained even if it misses the 5e-6 quality gate."}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"specimen": "SYN-02A", "configurations": len(records), "output": str(args.output)}))


if __name__ == "__main__":
    main()
