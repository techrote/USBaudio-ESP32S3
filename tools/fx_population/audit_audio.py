#!/usr/bin/env python3
"""Independent PCM-file and sonic-transformation audit; requires pinned NumPy."""
import argparse
import csv
import hashlib
import json
import pathlib
import wave

import numpy as np

INDEX=json.loads(pathlib.Path(__file__).with_name("specimens.json").read_text())
EXPECTED_IDS={spec["id"] for spec in INDEX["specimens"]}


def wav(path):
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (2,2,48000)
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1,2).astype(np.float64)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=pathlib.Path)
    args = p.parse_args()
    root = args.directory
    source = wav(root/"audio"/"dry-demo.wav")
    report = {"schema":"fx-offline-audition-audit-v1","physical_capture":False,
              "sample_rate":48000,"numpy_version":np.__version__,"specimens":[]}
    for spec in sorted(root.glob("FX-*")):
        if not spec.is_dir():
            continue
        row = {"id":spec.name[:5],"presets":[]}
        previous = []
        for preset in range(3):
            path = spec/f"preset-{preset}.wav"
            samples = wav(path)
            assert samples.shape == source.shape
            assert np.any(samples != source), (spec.name,preset,"identity only")
            assert np.max(np.abs(samples)) > 100, (spec.name,preset,"inaudible output")
            assert all(np.any(samples != old) for old in previous), "Duplicate presets"
            previous.append(samples)
            row["presets"].append({
                "index":preset, "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                "peak_dbfs":float(20*np.log10(max(1,np.max(np.abs(samples)))/32768)),
                "active_rms_dbfs":float(20*np.log10(max(1e-10,np.sqrt(np.mean(samples[:8*48000]**2)))/32768)),
                "tail_rms_dbfs":float(20*np.log10(max(1e-10,np.sqrt(np.mean(samples[8*48000:]**2)))/32768)),
                "full_scale_codes":int(np.count_nonzero((samples == -32768)|(samples == 32767))),
                "changed_pcm_samples":int(np.count_nonzero(samples != source)),
                "stereo_distinct":bool(np.any(samples[:,0] != samples[:,1]))})
        assert np.array_equal(wav(spec/"bypass.wav"),source), f"{spec.name} offline bypass"
        assert not np.any(wav(spec/"silence.wav")), f"{spec.name} silence after reset"
        timing = spec/"host-timing.csv"
        if timing.exists():
            with timing.open() as f:
                values=np.array([int(r["nanoseconds"]) for r in csv.DictReader(f)])
            row["host_benchmark_48_frame_block_ns"]={
                "samples":len(values),"median":float(np.median(values)),
                "p95":float(np.percentile(values,95)),"p99":float(np.percentile(values,99)),
                "max":int(values.max()),"scope":"host steady_clock; includes timer overhead; not S3 timing"}
        report["specimens"].append(row)
    actual_ids={row["id"] for row in report["specimens"]}
    assert actual_ids == EXPECTED_IDS, (actual_ids,EXPECTED_IDS)
    report["status"]="PASS"
    report["limitations"]=[
        "Audible differences are objectively present; subjective listening and physical USB audition remain owner gates",
        "PCM16 impulse response includes quantization; algorithm-specific float decay/oracle tests are separate",
        "Native throughput must not be extrapolated to ESP32-S3"]
    (root/"audition-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"status":"PASS","specimens":len(EXPECTED_IDS),
                      "preset_wavs":3*len(EXPECTED_IDS),"physical_capture":False}))


if __name__ == "__main__":
    main()
