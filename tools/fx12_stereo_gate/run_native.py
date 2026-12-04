#!/usr/bin/env python3
"""Compile the independent FX-12 host oracle and write a machine receipt."""
import argparse
import hashlib
import json
import pathlib
import platform
import re
import shlex
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = ROOT / "specimens/fx/FX-12-stereo-noise-gate"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", default="clang++")
    parser.add_argument("--flags", default="-O2")
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit("Output must be a new or empty directory; do not mix test runs")
    out.mkdir(parents=True, exist_ok=True)

    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"],
                                         cwd=ROOT, text=True).strip())
    version = subprocess.check_output([args.compiler, "--version"], text=True).splitlines()[0]
    suffix = ".exe" if platform.system() == "Windows" else ""
    binary = out / ("fx12-tests" + suffix)
    flags = shlex.split(args.flags)
    command = [args.compiler, "-std=c++17", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
               "-ffp-contract=off", *flags, SPEC / "tests.cpp", "-o", binary]
    compile_run = subprocess.run([str(x) for x in command], cwd=ROOT, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (out / "compile.txt").write_text(compile_run.stdout, encoding="utf-8")
    results = ""
    failures = None
    checks = None
    adapter_results = ""
    adapter_checks = None
    adapter_failures = None
    adapter_exit_code = None
    renderer_results = ""
    demo_files = {}
    test_exit_code = None
    renderer_exit_code = None
    renderer_compile_exit_code = None
    compile_exit_code = compile_run.returncode
    adapter_compile_exit_code = None
    failure_reasons = []
    status = "FAIL"
    if compile_run.returncode != 0:
        failure_reasons.append(f"native test compile exited {compile_run.returncode}")
    if compile_run.returncode == 0:
        test_run = subprocess.run([str(binary)], cwd=ROOT, text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        results = test_run.stdout
        test_exit_code = test_run.returncode
        if test_run.returncode != 0 and not results:
            results = f"Test process exited {test_run.returncode} without captured stdout/stderr.\n"
        if test_run.returncode != 0:
            failure_reasons.append(f"native test process exited {test_run.returncode}")
        match = re.search(r"^SUMMARY (\d+) (\d+)\s*$", results, re.M)
        if match:
            checks, failures = map(int, match.groups())
        elif test_run.returncode == 0:
            failure_reasons.append("native test output omitted its SUMMARY line")
        if failures not in (None, 0):
            failure_reasons.append(f"native suite reported {failures} failing checks")
        adapter_binary = out / ("fx12-firmware-harness" + suffix)
        adapter_source = ROOT / "tools/fx12_stereo_gate/firmware_harness.cpp"
        firmware_main = (SPEC / "firmware/main/main.cpp").resolve().as_posix()
        adapter_command = [args.compiler, "-std=c++17", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
                           "-ffp-contract=off", *flags,
                           "-I", ROOT / "tools/fx_population/hal_mocks",
                           f'-DFX_MAIN="{firmware_main}"', adapter_source, "-o", adapter_binary]
        adapter_compile = subprocess.run([str(x) for x in adapter_command], cwd=ROOT, text=True,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        adapter_compile_exit_code = adapter_compile.returncode
        (out / "firmware-harness-compile.txt").write_text(adapter_compile.stdout, encoding="utf-8")
        if adapter_compile.returncode == 0:
            adapter_run = subprocess.run([str(adapter_binary)], cwd=ROOT, text=True,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            adapter_results = adapter_run.stdout
            adapter_exit_code = adapter_run.returncode
            if adapter_run.returncode != 0 and not adapter_results:
                adapter_results = f"Firmware harness exited {adapter_run.returncode} without captured stdout/stderr.\n"
            if adapter_run.returncode != 0:
                failure_reasons.append(f"firmware callback harness exited {adapter_run.returncode}")
            match = re.search(r'"checks":(\d+),"failures":(\d+)', adapter_results)
            if match:
                adapter_checks, adapter_failures = map(int, match.groups())
            if adapter_run.returncode == 0 and (adapter_checks is None or adapter_failures != 0):
                failure_reasons.append("firmware harness omitted a clean machine-readable summary")
            status = "PASS" if (test_run.returncode == 0 and checks and failures == 0 and
                                adapter_run.returncode == 0 and adapter_checks and adapter_failures == 0) else "FAIL"
        else:
            adapter_results = adapter_compile.stdout
            failure_reasons.append(f"firmware callback harness compile exited {adapter_compile.returncode}")
        renderer = out / ("fx12-render" + suffix)
        render_source = ROOT / "tools/fx12_stereo_gate/render_demo.cpp"
        render_command = [args.compiler, "-std=c++17", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
                          "-ffp-contract=off", *flags, render_source, "-o", renderer]
        render_compile = subprocess.run([str(x) for x in render_command], cwd=ROOT, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        renderer_compile_exit_code = render_compile.returncode
        (out / "render-compile.txt").write_text(render_compile.stdout, encoding="utf-8")
        if render_compile.returncode == 0 and status == "PASS":
            audio_dir = out / "audio"
            render_run = subprocess.run([str(renderer), str(audio_dir)], cwd=ROOT, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            renderer_results = render_run.stdout
            renderer_exit_code = render_run.returncode
            if render_run.returncode == 0:
                demo_files = {path.name: sha(path) for path in sorted(audio_dir.glob("*.wav"))}
                status = "PASS" if len(demo_files) == 4 else "FAIL"
                if len(demo_files) != 4:
                    failure_reasons.append(f"renderer produced {len(demo_files)} WAV files, expected 4")
            else:
                failure_reasons.append(f"native WAV renderer exited {render_run.returncode}")
                status = "FAIL"
        else:
            if render_compile.returncode != 0:
                renderer_results = render_compile.stdout
            else:
                renderer_results = "NOT-RUN: prior native suite failed.\n"
            if status == "PASS":
                failure_reasons.append(f"native WAV renderer compile exited {render_compile.returncode}")
            status = "FAIL"
        (out / "render-results.txt").write_text(renderer_results, encoding="utf-8")
    (out / "firmware-harness-results.txt").write_text(adapter_results, encoding="utf-8")
    (out / "native-results.txt").write_text(results or compile_run.stdout, encoding="utf-8")
    receipt = {
        "schema": "fx12-native-v1", "status": status,
        "evidence_class": "HOST-EXECUTED-NATIVE-TESTS",
        "source_commit": source, "working_tree_dirty": dirty,
        "dsp_sha256": sha(SPEC / "dsp.hpp"), "tests_sha256": sha(SPEC / "tests.cpp"),
        "firmware_harness_sha256": sha(ROOT / "tools/fx12_stereo_gate/firmware_harness.cpp"),
        "renderer_sha256": sha(ROOT / "tools/fx12_stereo_gate/render_demo.cpp"),
        "host": platform.platform(), "compiler": version, "flags": flags,
        "checks": checks, "failures": failures,
        "firmware_adapter_checks": adapter_checks, "firmware_adapter_failures": adapter_failures,
        "test_compile_exit_code": compile_exit_code,
        "native_exit_code": test_exit_code, "firmware_adapter_exit_code": adapter_exit_code,
        "firmware_adapter_compile_exit_code": adapter_compile_exit_code,
        "renderer_exit_code": renderer_exit_code, "renderer_compile_exit_code": renderer_compile_exit_code,
        "failure_reasons": failure_reasons,
        "demo_wav_sha256": demo_files, "renderer_output": renderer_results.strip().splitlines(),
        "target_build": "NOT-RUN", "physical_usb": "NOT-RUN",
    }
    (out / "native-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))
    if status != "PASS":
        raise SystemExit("FX-12 native test failed; see native-results.txt")


if __name__ == "__main__":
    main()
