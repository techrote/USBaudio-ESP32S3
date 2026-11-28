#!/usr/bin/env python3
"""Compile/run independent engines and actual adapters, and optionally render auditions."""
import argparse
import hashlib
import json
import os
import pathlib
import platform
import re
import shlex
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOLS = ROOT/"tools/fx_population"


def run(command, log):
    completed = subprocess.run([str(c) for c in command], cwd=ROOT, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(completed.stdout)
    if completed.returncode:
        raise RuntimeError(f"Exit {completed.returncode}: {shlex.join(map(str,command))}\n{completed.stdout[-8000:]}")
    return completed.stdout


def counts(text):
    try:
        result = json.loads(text)
        return {"checks":result.get("total", result.get("checks")), "failures":result.get("failed",result.get("failures"))}
    except json.JSONDecodeError:
        match = re.search(r"^SUMMARY (\d+) (\d+)", text, re.M)
        assert match, "Test suite omitted its summary"
        return {"checks":int(match[1]),"failures":int(match[2])}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--compiler", default="g++")
    p.add_argument("--flags", default="-O2")
    p.add_argument("--out", type=pathlib.Path, required=True)
    p.add_argument("--audio", action="store_true")
    p.add_argument("--sanitizers", action="store_true")
    args = p.parse_args()
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit("Output must be a new or empty directory; never mix evidence runs")
    out.mkdir(parents=True, exist_ok=True)
    receipt = {
        "schema":"fx-native-qualification-v1",
        "source_commit":subprocess.check_output(["git","rev-parse","HEAD"], cwd=ROOT, text=True).strip(),
        "working_tree_dirty":bool(subprocess.check_output(["git","status","--porcelain"], cwd=ROOT)),
        "host":platform.platform(), "machine":platform.machine(), "python":platform.python_version(),
        "compiler":subprocess.check_output([args.compiler,"--version"], text=True).splitlines()[0],
        "flags":args.flags, "ASAN_OPTIONS":os.getenv("ASAN_OPTIONS"),
        "physical_usb_streaming":"NOT-RUN", "target_cpu_time":"NOT-RUN", "specimens":[]}
    receipt["status"]="IN-PROGRESS"
    receipt["audition_audit"]="NOT-RUN"
    def persist():
        (out/"native-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
    persist()
    index = json.loads((TOOLS/"specimens.json").read_text())
    try:
        if args.audio:
            run([sys.executable,TOOLS/"stimuli.py",out/"audio"],out/"stimulus-generation.txt")
        for spec in index["specimens"]:
            directory = ROOT/"specimens/fx"/spec["directory"]
            dest = out/spec["id"]
            dest.mkdir(exist_ok=True)
            options = [args.compiler,"-std=c++17","-Wall","-Wextra","-Wpedantic","-ffp-contract=off",
                       *shlex.split(args.flags),"-I",directory]
            suites = {
                "numerical":(directory/"tests.cpp",[]),
                "cross-checks":(TOOLS/"cross_checks.cpp",[f"-DFX_NAMESPACE={spec['namespace']}"]),
                "frame-queue":(TOOLS/"transport_tests.cpp",["-I",directory/"firmware/main"]),
                "firmware-adapter":(TOOLS/"firmware_harness.cpp",[
                    "-I",TOOLS/"hal_mocks",f'-DFX_MAIN="{directory}/firmware/main/main.cpp"'])}
            if spec["id"] == "FX-10":
                suites["firmware-adapter"][1].append("-DFX_TEST_GRANULAR")
            row = {"id":spec["id"],"dsp_sha256":hashlib.sha256((directory/"dsp.hpp").read_bytes()).hexdigest(),
                   "suites":{}, "status":"IN-PROGRESS"}
            receipt["specimens"].append(row)
            persist()
            for name,(source,extra) in suites.items():
                exe = dest/name
                run([*options,*extra,source,"-o",exe],dest/(name+"-compile.txt"))
                text = run([exe],dest/(name+"-results.txt"))
                summary = counts(text)
                assert summary["checks"] and summary["failures"] == 0, (spec["id"],name,summary)
                row["suites"][name] = {"status":"PASS",**summary}
            renderer = dest/"render"
            run([*options,f"-DFX_NAMESPACE={spec['namespace']}",TOOLS/"render.cpp","-o",renderer],
                dest/"render-compile.txt")
            row["engine"] = json.loads(run([renderer,"--info"],dest/"engine-info.json"))
            if not args.sanitizers and (directory/"study.cpp").exists():
                exe = dest/"study"
                run([*options,directory/"study.cpp","-o",exe],dest/"study-compile.txt")
                text = run([exe,dest/"study-raw-timings.csv"],dest/"study.json")
                json.loads(text)  # valid machine-readable source study
            if args.audio:
                for preset in range(3):
                    for source,target in [("dry-demo.wav",f"preset-{preset}.wav"),
                                          ("impulse-left.wav",f"impulse-left-preset-{preset}.wav")]:
                        run([renderer,out/"audio"/source,dest/target,preset],dest/(target+".json"))
                for source,target in [("silence.wav","silence.wav"),("sweep-stereo.wav","sweep.wav"),
                                      ("sine-stereo.wav","sine.wav"),("impulse-right.wav","impulse-right.wav")]:
                    run([renderer,out/"audio"/source,dest/target,0],dest/(target+".json"))
                run([renderer,out/"audio/dry-demo.wav",dest/"bypass.wav",0,"--bypass"],dest/"bypass.wav.json")
                run([renderer,"--benchmark",out/"audio/dry-demo.wav",dest/"host-timing.csv",0],dest/"benchmark.json")
            row["status"]="PASS"
            (out/"native-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
            print(json.dumps({"specimen":spec["id"],"status":"PASS","numerical_checks":row["suites"]["numerical"]["checks"],
                              "engine_bytes":row["engine"]["engine_bytes"]}),flush=True)
        if args.audio:
            receipt["audition_audit"]="IN-PROGRESS"
            persist()
            run([sys.executable,TOOLS/"audit_audio.py",out],out/"audition-audit.txt")
            receipt["audition_audit"]="PASS"
        receipt["status"]="PASS"
        receipt["total_algorithm_checks"]=sum(s["suites"]["numerical"]["checks"] for s in receipt["specimens"])
        persist()
    except BaseException as exc:
        receipt["status"]="FAIL"
        receipt["failure"]=str(exc)
        persist()
        raise



if __name__ == "__main__":
    main()
