#!/usr/bin/env python3
"""Matched AoS/SoA recurrence comparison with exact arithmetic ordering."""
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
    with tempfile.TemporaryDirectory(prefix="modal-glass-comparison-") as work:
        binary = Path(work) / "compare"
        options = ["-std=c11", "-O3", "-Wall", "-Wextra", "-Wpedantic", "-Werror", "-ffp-contract=off"]
        subprocess.run([args.cc, *options, str(root / "tests/benchmark_layout.c"), "-lm", "-o", str(binary)], check=True)
        result = json.loads(subprocess.check_output([str(binary)], text=True))
    result.update(schema=1, evidence="HOST-REPRODUCED", host=platform.platform(),
                  compiler=subprocess.check_output([args.cc, "--version"], text=True).splitlines()[0],
                  compile_options=options,
                  source_sha256={name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                                 for name in ["tests/benchmark_layout.c", "tests/compare.py"]})
    result["median_aos_seconds"] = statistics.median(x["aos_seconds"] for x in result["repeats"])
    result["median_soa_seconds"] = statistics.median(x["soa_seconds"] for x in result["repeats"])
    result["interpretation"] = "Identical 64-mode recurrence and accumulation order. No S3 vectorization, timing or sustainable capacity demonstrated. Arrays expose an optimization opportunity; the host result does not select an S3 winner."
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"specimen": "SYN-03A", "layouts": 2, "output": str(args.output)}))


if __name__ == "__main__":
    main()
