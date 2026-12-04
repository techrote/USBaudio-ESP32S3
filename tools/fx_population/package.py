#!/usr/bin/env python3
"""Assemble exact-source native, target, audition and source artifacts after gates."""
import argparse
import hashlib
import html
import json
import pathlib
import shutil
import subprocess
import zipfile

ROOT=pathlib.Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_checksums(directory):
    names=set()
    for line in (directory/"SHA256SUMS").read_text().splitlines():
        expected,name=line.split("  ",1)
        rel=pathlib.PurePosixPath(name)
        assert not rel.is_absolute() and ".." not in rel.parts, name
        assert expected==digest(directory/pathlib.Path(name)), name
        names.add(name)
    return names


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--artifacts",type=pathlib.Path,required=True)
    p.add_argument("--out",type=pathlib.Path,required=True)
    args=p.parse_args()
    source=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    subprocess.run(["git","diff","--exit-code","HEAD","--"],cwd=ROOT,check=True,
                   stdout=subprocess.DEVNULL)
    source_files=[pathlib.Path(p) for p in subprocess.check_output(
        ["git","ls-files","-z"],cwd=ROOT,text=True).split("\0") if p]
    index=json.loads((ROOT/"tools/fx_population/specimens.json").read_text())
    native=args.artifacts/"fx-native-gcc-o2"
    native_receipt=json.loads((native/"native-receipt.json").read_text())
    assert native_receipt["source_commit"]==source and native_receipt["status"]=="PASS"
    assert not native_receipt["working_tree_dirty"], "Native evidence must come from clean source"
    receipts=[native_receipt]
    for name in ["fx-native-clang-o3","fx-native-sanitizers"]:
        other=json.loads((args.artifacts/name/"native-receipt.json").read_text())
        assert other["source_commit"]==source and other["status"]=="PASS"
        assert not other["working_tree_dirty"]
        receipts.append(other)
    expected_ids={spec["id"] for spec in index["specimens"]}
    for receipt in receipts:
        assert len(receipt["specimens"])==len(expected_ids)
        assert {s["id"] for s in receipt["specimens"]}==expected_ids
        for spec in index["specimens"]:
            row=next(s for s in receipt["specimens"] if s["id"]==spec["id"])
            assert row["status"]=="PASS"
            assert row["dsp_sha256"]==digest(ROOT/"specimens/fx"/spec["directory"]/"dsp.hpp")
    audition=json.loads((native/"audition-audit.json").read_text())
    assert audition["status"]=="PASS" and len(audition["specimens"])==len(expected_ids)
    assert {s["id"] for s in audition["specimens"]}==expected_ids
    for row in audition["specimens"]:
        assert len(row["presets"])==3 and {p["index"] for p in row["presets"]}=={0,1,2}
        for preset in row["presets"]:
            assert preset["sha256"]==digest(native/row["id"]/f'preset-{preset["index"]}.wav')
    stimuli=json.loads((native/"audio/stimuli.json").read_text())
    for item in stimuli["files"]:
        assert item["sha256"]==digest(native/"audio"/item["filename"])
    out=args.out
    if out.exists():
        raise SystemExit("Refuse to mix an existing delivery with a new source")
    out.mkdir(parents=True)
    # Preserve the exact repository layout so relative links and all reproduction
    # commands work without cloning. Only committed, unchanged files are copied.
    source_hashes={}
    for rel in source_files:
        dest=out/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/rel,dest)
        source_hashes[rel.as_posix()]=digest(dest)
    (out/"source-manifest.json").write_text(json.dumps({
        "schema":"usb-fx-source-snapshot-v1","source_commit":source,
        "files":source_hashes},indent=2)+"\n")
    shutil.copytree(native/"audio",out/"audio")
    records=[]
    cards=[]
    for spec in index["specimens"]:
        ident=spec["id"]
        target=args.artifacts/("fx-target-"+spec["directory"])
        build=json.loads((target/"target-audit.json").read_text())
        linkage=json.loads((target/"linkage-audit.json").read_text())
        assert build["source_commit"]==source and build["status"]=="PASS"
        assert not build["source_files_modified"], "Target source changed during build"
        assert build["specimen"]==ident
        assert (target/"source.txt").read_text().strip()==source
        assert (target/"idf.txt").read_text().strip()==index["idf_commit"]
        assert linkage["status"]=="PASS"
        assert verify_checksums(target)=={spec["namespace"]+"_uac.bin",
            spec["namespace"]+"_uac.elf","bootloader.bin","partition-table.bin"}
        assert linkage["disassembly_sha256"]==digest(target/"disassembly.txt")
        assert build["elf_sha256"]==digest(target/(spec["namespace"]+"_uac.elf"))
        assert build["sdkconfig_sha256"]==digest(target/"sdkconfig")
        assert build["dependency_lock_sha256"]==digest(target/"dependencies.lock")
        assert build["dependency_lock_sha256"]==digest(
            ROOT/"specimens/fx"/spec["directory"]/"firmware/dependencies.lock")
        dest=out/ident
        dest.mkdir()
        for file in (native/ident).iterdir():
            if file.suffix in (".wav",".json",".txt",".csv"):
                shutil.copy2(file,dest/file.name)
        shutil.copytree(target,dest/"firmware")
        firmware=dest/"firmware"
        (firmware/"bootloader").mkdir()
        (firmware/"partition_table").mkdir()
        shutil.move(firmware/"bootloader.bin",firmware/"bootloader/bootloader.bin")
        shutil.move(firmware/"partition-table.bin",firmware/"partition_table/partition-table.bin")
        # Build artifact paths were flat; retain that receipt and re-hash the
        # final flasher-compatible layout rather than ship broken checksum paths.
        shutil.move(firmware/"SHA256SUMS",firmware/"BUILD-SHA256SUMS.original.txt")
        payloads=sorted(p for p in firmware.rglob("*") if p.is_file() and p.suffix in (".bin",".elf"))
        (firmware/"SHA256SUMS").write_text("".join(
            f"{digest(p)}  {p.relative_to(firmware).as_posix()}\n" for p in payloads))
        flash=json.loads((firmware/"flasher_args.json").read_text())
        for value in flash["flash_files"].values():
            rel=pathlib.PurePosixPath(value)
            assert not rel.is_absolute() and ".." not in rel.parts, value
            assert (firmware/pathlib.Path(value)).is_file(), value
        actual=digest(firmware/(spec["namespace"]+"_uac.bin"))
        assert actual==build["application"]["sha256"]
        info=json.loads((native/ident/"engine-info.json").read_text())
        record={"id":ident,"directory":spec["directory"],"purpose":spec["title"],
                "source_commit":source,"application":build["application"],
                "target_state_bytes":build["actual_target_state_bytes"],
                "presets":info["presets"],"native_numerical":"PASS","target_build":"PASS",
                "compiled_descriptors":"PASS","actual_linkage":"PASS",
                "physical_usb_streaming":"NOT-RUN"}
        records.append(record)
        players="".join(f'<div class="preset"><label>{i} · {html.escape(name)}</label>'
                        f'<audio controls preload="none" src="{ident}/preset-{i}.wav"></audio></div>'
                        for i,name in enumerate(info["presets"]))
        cards.append(f'<article><span class="tag">{ident}</span><h2>{html.escape(spec["title"])}</h2>'
                     f'<p>DSP state {build["actual_target_state_bytes"]["fx_engine_state_bytes"]:,} bytes · '
                     f'app {build["application"]["bytes"]:,} bytes</p>{players}'
                     f'<p class="links"><a href="specimens/fx/{spec["directory"]}/README.md">Controls &amp; source</a> · '
                     f'<a href="{ident}/firmware/target-audit.json">Firmware receipt</a> · '
                     f'<a href="{ident}/firmware/linkage-audit.json">Linkage gate</a> · '
                     f'<a href="{ident}/firmware/{spec["namespace"]}_uac.bin">Application image</a></p></article>')
    for name in ["fx-native-gcc-o2","fx-native-clang-o3","fx-native-sanitizers"]:
        dest=out/"qualification"/name
        shutil.copytree(args.artifacts/name,dest,
                        ignore=shutil.ignore_patterns("*.wav","host-timing.csv","study-raw-timings.csv",
                                                     "render","study","numerical","cross-checks","frame-queue","firmware-adapter"))
    shutil.copy2(native/"audition-audit.json",out/"audition-audit.json")
    manifest={"schema":"usb-fx-delivery-v1","source_commit":source,"specimens":records,
              "transport_source":index["transport_source"],"idf_commit":index["idf_commit"],
              "disposition":"DRAFT/HOLD","physical_usb_streaming":"NOT-RUN",
              "audio":"Original deterministic native/offline renders, not board captures",
              "flashing":"No automatic installer. Owner authorization and transport qualification required."}
    (out/"delivery.json").write_text(json.dumps(manifest,indent=2)+"\n")
    (out/"index.html").write_text("""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>USB FX — first population</title>
<style>
:root{color-scheme:dark}body{margin:0;background:#101518;color:#eaf2f0;font:16px/1.55 system-ui,sans-serif}
main{max-width:1160px;margin:auto;padding:42px 28px 70px}h1{font-size:clamp(34px,5vw,62px);letter-spacing:-.04em;line-height:1.05;margin:14px 0}
.eyebrow,.tag{color:#9ae4ce;font-size:13px;letter-spacing:.1em;text-transform:uppercase}header p{max-width:850px;color:#b7c7c3}
.notice{padding:16px 20px;border:1px solid #685638;background:#29241a;border-radius:10px;color:#e9d4ab;margin:24px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:20px}article{background:#192226;border:1px solid #2d3d41;border-radius:14px;padding:24px}
h2{font-size:24px;line-height:1.2;margin:10px 0}article p{font-size:14px;color:#adc0bb}.preset{margin:17px 0}.preset label{display:block;margin:0 0 7px}
audio{width:100%;height:36px}a{color:#9ae4ce}code{word-break:break-all;font-size:12px}.links{line-height:1.9}.dry{max-width:700px;margin:28px 0}
footer{margin-top:30px;color:#9eb3ad}button{font:inherit}
</style><main><header><div class="eyebrow">USBaudio-ESP32S3 · USB-FX-POPULATION-001</div>
<h1>Seven effects.<br>One board at a time.</h1>
<p>A stereo delay, orbital modulation, nonlinear saturation, resonant filtering, a feedback-delay reverb, a granular cloud and a stereo-linked compressor.
Each has its own DSP and buildable firmware. These auditions use the same original stereo source, with eight seconds of silence at the end to expose tails.</p>
</header><div class="notice"><strong>Draft / HOLD.</strong> Native numerical tests, firmware compilation, compiled descriptors and actual linkage have passed.
Physical USB streaming, Windows routing, target deadlines and latency remain <strong>NOT-RUN</strong>.
Every WAV here is a native/offline render. No physical board was accessed or flashed.</div>
<div class="dry"><h2>Dry source</h2><audio controls preload="none" src="audio/dry-demo.wav"></audio>
<p>Start at a low listening level. Compare the preset outputs at unchanged playback volume; levels differ by design.</p></div>
<section class="grid">"""+"".join(cards)+"""</section><footer>
<p><a href="research/usb-fx-population-001/OWNER-EVALUATION.md">Owner evaluation &amp; recovery</a> ·
<a href="research/usb-fx-population-001/README.md">Evidence and reproduction guide</a> ·
<a href="delivery.json">Delivery manifest</a> · <a href="audition-audit.json">Audio analysis</a> ·
<a href="SHA256SUMS">Checksums</a></p><p>Exact source <code>"""+source+"""</code>.
Default firmware uses internal RAM, 48 kHz stereo PCM16 UAC2, ordinary playback/capture, and no radio, external codec or custom DAW plugin.</p>
</footer></main></html>""")
    paths=sorted(p for p in out.rglob("*") if p.is_file())
    (out/"SHA256SUMS").write_text("".join(f"{digest(p)}  {p.relative_to(out).as_posix()}\n" for p in paths))
    archive=out.with_suffix(".zip")
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for file in sorted(out.rglob("*")):
            if file.is_file():z.write(file,file.relative_to(out.parent))
    archive.with_suffix(".zip.sha256").write_text(f"{digest(archive)}  {archive.name}\n")
    print(json.dumps({"archive":str(archive),"sha256":digest(archive),"source":source,
                      "specimens":len(records),"physical_usb":"NOT-RUN"}))


if __name__=="__main__":
    main()
