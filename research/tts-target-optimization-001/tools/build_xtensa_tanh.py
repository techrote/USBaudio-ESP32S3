#!/usr/bin/env python3
"""Cross-compile the research Q1.15 tanh kernel for the pinned ESP32-S3 toolchain."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent.parent
REPO_ROOT = HERE.parents[1]
PINNED_IDF_COMMIT = "880a203ae603d08a94d06aa01e0d6761958e5e9e"
EXPECTED_COMPILER = "xtensa-esp-elf-gcc.exe (crosstool-NG esp-14.2.0_20260121) 14.2.0"
TABLE_BYTES = 513 * 2
SIZE_LINE = re.compile(r"^\s*(\.[A-Za-z0-9_.]+)\s+(\d+)\s+(?:0x[0-9a-fA-F]+|\d+)\s*$")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_sections(text: str) -> dict[str, int]:
    sections: dict[str, int] = {}
    for line in text.splitlines():
        match = SIZE_LINE.match(line)
        if match:
            sections[match.group(1)] = int(match.group(2))
    if not sections:
        raise ValueError("xtensa-esp32s3-elf-size output contained no section rows")
    return sections


def git_text(*args: str) -> str | None:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain-bin", type=Path, required=True,
                        help="ESP-IDF xtensa-esp-elf/bin directory")
    parser.add_argument("--out-dir", type=Path, required=True,
                        help="directory for the retained object and build logs")
    parser.add_argument("--receipt", type=Path, required=True,
                        help="machine-readable JSON receipt path")
    args = parser.parse_args(argv)

    toolchain = args.toolchain_bin.resolve()
    out_dir = args.out_dir.resolve()
    receipt_path = args.receipt.resolve()
    gcc = toolchain / "xtensa-esp32s3-elf-gcc.exe"
    size = toolchain / "xtensa-esp32s3-elf-size.exe"
    objdump = toolchain / "xtensa-esp32s3-elf-objdump.exe"
    source = HERE / "tanh_q15.c"
    inputs = {
        "source": source,
        "header": HERE / "tanh_q15.h",
        "table": HERE / "tanh_q15_table.inc",
    }
    missing = [name for name, path in (("compiler", gcc), ("size tool", size), ("objdump tool", objdump), *inputs.items()) if not path.is_file()]
    if missing:
        print("missing target build input: " + ", ".join(missing), file=sys.stderr)
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    version_lines = subprocess.check_output([str(gcc), "--version"], text=True).splitlines()
    compiler_version = version_lines[0] if version_lines else ""
    if compiler_version != EXPECTED_COMPILER:
        print(f"expected pinned Xtensa compiler {EXPECTED_COMPILER!r}; got {compiler_version!r}", file=sys.stderr)
        return 2

    object_path = out_dir / "tanh_q15_esp32s3.o"
    compiler_flags = [
        "-std=c11", "-O3", "-Wall", "-Wextra", "-Werror",
        "-fno-builtin-tanhf", "-c",
    ]
    compile_command = [
        str(gcc), *compiler_flags, str(source), "-I", str(HERE),
        "-o", str(object_path),
    ]
    subprocess.run(compile_command, check=True)
    size_output = subprocess.check_output([str(size), "-A", str(object_path)], text=True)
    relocation_output = subprocess.check_output([str(objdump), "-r", str(object_path)], text=True)
    has_software_division = "__divsf3" in relocation_output
    if has_software_division:
        raise ValueError("optimized Xtensa kernel object still references __divsf3")
    sections = parse_sections(size_output)
    if sections.get(".text", 0) <= 0 or sections.get(".rodata") != TABLE_BYTES:
        raise ValueError(
            f"unexpected target object sections: .text={sections.get('.text')}, "
            f".rodata={sections.get('.rodata')} (expected {TABLE_BYTES} table bytes)"
        )

    receipt: dict[str, Any] = {
        "schema": "techrote.usbaudio.tts-target-opt.xtensa-kernel-build.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_class": "BUILD-REPORTED",
        "status": "PASS_BUILD_ONLY",
        "source": {
            "repository": "https://github.com/techrote/USBaudio-ESP32S3",
            "harness_commit": git_text("rev-parse", "HEAD"),
            "pinned_tts_reference_commit": "56f01b9a0a1a11b73469cc58bc196d736e70adf3",
            "inputs": {
                name: {"path": path.relative_to(HERE).as_posix(), "sha256": sha256(path)}
                for name, path in inputs.items()
            },
        },
        "build_script": {
            "path": Path(__file__).resolve().relative_to(HERE).as_posix(),
            "sha256": sha256(Path(__file__).resolve()),
        },
        "toolchain": {
            "idf_version": "5.5.6",
            "idf_commit": PINNED_IDF_COMMIT,
            "target": "esp32s3",
            "compiler": gcc.name,
            "compiler_version": compiler_version,
            "optimization": "-O3",
        },
        "command": [
            gcc.name, *compiler_flags, source.relative_to(REPO_ROOT).as_posix(),
            "-I", HERE.relative_to(REPO_ROOT).as_posix(), "-o", "<object-output>",
        ],
        "object": {
            "name": object_path.name,
            "bytes": object_path.stat().st_size,
            "sha256": sha256(object_path),
            "sections_bytes": sections,
            "q15_table_bytes": TABLE_BYTES,
        },
        "codegen_check": {
            "objdump": objdump.name,
            "relocations_sha256": hashlib.sha256(relocation_output.encode("utf-8")).hexdigest(),
            "software_float_division_helper": "__divsf3",
            "software_float_division_helper_found": has_software_division,
        },
        "scope": (
            "Single-kernel ESP32-S3 Xtensa object compilation only. This is not a complete TTS firmware build, "
            "target execution, cycle timing, UAC streaming, or physical qualification."
        ),
        "target_execution": "NOT-RUN",
        "firmware_integration": "NOT-RUN",
        "usb_uac": "NOT-RUN",
        "physical_audio": "NOT-RUN",
    }
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": receipt["status"],
        "object": str(object_path),
        "receipt": str(receipt_path),
        "text_bytes": sections[".text"],
        "rodata_bytes": sections[".rodata"],
    }))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Xtensa kernel build failed: {error}", file=sys.stderr)
        raise SystemExit(1)
