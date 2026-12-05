#!/usr/bin/env python3
"""Run the offline UTL-01 Python/native suites and write JSON receipts."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    specimen = root / "specimens" / "utilities" / "UTL-01-sequence-signal"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", help="C++17 compiler executable")
    parser.add_argument("--c-compiler", help="C11 compiler for the optional TinyUSB FIFO integration test")
    parser.add_argument(
        "--tinyusb-source",
        type=Path,
        help="TinyUSB src directory containing common/tusb_fifo.c and common/tusb_fifo.h",
    )
    parser.add_argument("--skip-native", action="store_true", help="run only the Python/offline suite")
    parser.add_argument("--flags", default="-std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-revision", default="unknown")
    args = parser.parse_args()
    if not args.compiler and not args.skip_native:
        parser.error("--compiler is required unless --skip-native is set")
    if args.tinyusb_source and not args.c_compiler:
        parser.error("--c-compiler is required with --tinyusb-source")
    args.output.mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(specimen))
    sys.path.insert(0, str(root / "tools" / "utl01"))
    suite = unittest.TestSuite()
    suite.addTests(unittest.defaultTestLoader.discover(
        str(specimen / "tests"), top_level_dir=str(specimen)
    ))
    suite.addTests(unittest.defaultTestLoader.discover(
        str(root / "tools" / "utl01"), pattern="test_*.py", top_level_dir=str(root / "tools" / "utl01")
    ))
    py_stream = io.StringIO()
    py_result = unittest.TextTestRunner(stream=py_stream, verbosity=2).run(suite)
    python_report = {
        "verdict": "PASS" if py_result.wasSuccessful() else "FAIL",
        "tests_run": py_result.testsRun,
        "failures": [f"{test.id()}\n{detail}" for test, detail in py_result.failures],
        "errors": [f"{test.id()}\n{detail}" for test, detail in py_result.errors],
        "skipped": [test.id() for test, _reason in py_result.skipped],
        "stdout": py_stream.getvalue(),
    }
    (args.output / "python-tests.json").write_text(
        json.dumps(python_report, indent=2) + "\n", encoding="utf-8"
    )
    print(py_stream.getvalue(), end="")

    if args.skip_native:
        native_ok = True
        native_report = {"verdict": "NOT-RUN", "reason": "native C++ suite was omitted for the Python-only host job"}
    else:
        fifo_source = None
        fifo_hash = None
        if args.tinyusb_source:
            tinyusb_src = args.tinyusb_source.resolve()
            fifo_source = tinyusb_src / "common" / "tusb_fifo.c"
            fifo_header = tinyusb_src / "common" / "tusb_fifo.h"
            if not fifo_source.is_file() or not fifo_header.is_file():
                parser.error(f"--tinyusb-source must contain common/tusb_fifo.c and .h: {tinyusb_src}")
            fifo_hash = hashlib.sha256(fifo_source.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory(prefix="utl01-native-") as temporary:
            temporary_path = Path(temporary)
            executable = temporary_path / ("utl01-tests.exe" if sys.platform == "win32" else "utl01-tests")
            fifo_object = temporary_path / ("tusb_fifo.obj" if sys.platform == "win32" else "tusb_fifo.o")
            fifo_compile_result = None
            if fifo_source:
                c_flags = [
                    flag for flag in shlex.split(args.flags)
                    if flag.startswith(("-O", "-g", "-fsanitize=", "-fno-"))
                ]
                c_compile_command = [
                    args.c_compiler,
                    "-std=gnu11",
                    *c_flags,
                    "-DCFG_TUSB_MCU=OPT_MCU_NONE",
                    "-DCFG_TUSB_OS=OPT_OS_NONE",
                    "-I",
                    str(specimen / "tests" / "tinyusb_config"),
                    "-I",
                    str(args.tinyusb_source.resolve()),
                    "-I",
                    str(args.tinyusb_source.resolve() / "common"),
                ]
                if sys.platform == "win32" and "clang" in Path(args.c_compiler).name.lower():
                    # Windows-target Clang omits GNU compatibility macros that
                    # TinyUSB's compiler-port header uses for Clang's GCC attrs.
                    c_compile_command.append("-D__GNUC__=13")
                    program_files_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
                    windows_kits = program_files_x86 / "Windows Kits" / "10" / "Include"
                    kit_versions = sorted(windows_kits.glob("*"), reverse=True) if windows_kits.is_dir() else []
                    if kit_versions:
                        for subdir in ("ucrt", "shared", "um"):
                            include_dir = kit_versions[0] / subdir
                            if include_dir.is_dir():
                                c_compile_command.extend(["-isystem", str(include_dir)])
                    vs_root = program_files_x86 / "Microsoft Visual Studio"
                    for pattern in ("2022/*/VC/Tools/MSVC/*/include", "2019/*/VC/Tools/MSVC/*/include"):
                        msvc_includes = sorted(vs_root.glob(pattern), reverse=True) if vs_root.is_dir() else []
                        if msvc_includes:
                            c_compile_command.extend(["-isystem", str(msvc_includes[0])])
                            break
                c_compile_command.extend(["-c", str(fifo_source), "-o", str(fifo_object)])
                fifo_compile_result = subprocess.run(
                    c_compile_command, capture_output=True, text=True, check=False
                )
            compile_command = [
                args.compiler,
                *shlex.split(args.flags),
            ]
            if fifo_source:
                compile_command.extend([
                    "-DUTL01_TEST_TINYUSB_FIFO",
                    "-I",
                    str(specimen / "tests" / "tinyusb_config"),
                    "-isystem",
                    str(args.tinyusb_source.resolve()),
                    "-isystem",
                    str(args.tinyusb_source.resolve() / "common"),
                ])
                if sys.platform == "win32" and "clang" in Path(args.compiler).name.lower():
                    compile_command.extend([
                        "-D__GNUC__=13",
                        "-Wno-c2y-extensions",
                        "-Wno-gnu-zero-variadic-macro-arguments",
                    ])
            compile_command.extend([
                str(specimen / "tests.cpp"),
            ])
            if fifo_source and fifo_compile_result and fifo_compile_result.returncode == 0:
                compile_command.append(str(fifo_object))
            compile_command.extend(["-o", str(executable)])
            compile_result = subprocess.run(
                compile_command,
                capture_output=True,
                text=True,
                check=False,
            ) if not fifo_compile_result or fifo_compile_result.returncode == 0 else None
            run_result = None
            if compile_result and compile_result.returncode == 0:
                run_result = subprocess.run([str(executable)], capture_output=True, text=True, check=False)
            version_result = subprocess.run([args.compiler, "--version"], capture_output=True, text=True, check=False)

        native_ok = (
            (fifo_compile_result is None or fifo_compile_result.returncode == 0)
            and compile_result is not None
            and compile_result.returncode == 0
            and run_result is not None
            and run_result.returncode == 0
        )
        native_report = {
            "verdict": "PASS" if native_ok else "FAIL",
            "compiler": args.compiler,
            "c_compiler": args.c_compiler if fifo_source else None,
            "compiler_version": (version_result.stdout or version_result.stderr).splitlines()[:2],
            "flags": shlex.split(args.flags),
            "compile_exit_code": compile_result.returncode if compile_result else None,
            "compile_stdout": compile_result.stdout if compile_result else "",
            "compile_stderr": compile_result.stderr if compile_result else "",
            "tinyusb_fifo": {
                "verdict": "NOT-RUN" if not fifo_source else (
                    "PASS" if fifo_compile_result and fifo_compile_result.returncode == 0 and run_result and run_result.returncode == 0 else "FAIL"
                ),
                "source_sha256": fifo_hash,
                "source_compile_exit_code": fifo_compile_result.returncode if fifo_compile_result else None,
                "source_compile_stdout": fifo_compile_result.stdout if fifo_compile_result else "",
                "source_compile_stderr": fifo_compile_result.stderr if fifo_compile_result else "",
            },
            "run_exit_code": run_result.returncode if run_result else None,
            "run_stdout": run_result.stdout if run_result else "",
            "run_stderr": run_result.stderr if run_result else "",
        }
    (args.output / "native-tests.json").write_text(
        json.dumps(native_report, indent=2) + "\n", encoding="utf-8"
    )
    print(native_report.get("run_stdout", ""), end="")

    receipt = {
        "schema": "utl01-offline-test-receipt-1",
        "source_revision": args.source_revision,
        "verdict": "PASS" if py_result.wasSuccessful() and native_ok else "FAIL",
        "validation_scope": "python-only" if args.skip_native else "python-and-native",
        "python": {key: value for key, value in python_report.items() if key != "stdout"},
        "native": {key: value for key, value in native_report.items() if key not in ("compile_stdout", "compile_stderr", "run_stdout", "run_stderr")},
    }
    (args.output / "offline-tests.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
    )
    return 0 if receipt["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
