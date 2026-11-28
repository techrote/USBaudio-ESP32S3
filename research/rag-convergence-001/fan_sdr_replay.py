"""Read-only fan cohort replay: independent native unpack and payload oracle,
same pinned upstream decoder algorithm rebuilt on host; not independent demod design.
"""
import binascii, csv, hashlib, json, math, struct, subprocess, sys, zipfile
from pathlib import Path
E=Path(sys.argv[1]); O=Path(sys.argv[2]); O.mkdir(parents=True,exist_ok=True)
ROOT=E.parent
def sha(b):return hashlib.sha256(b).hexdigest()
def j(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def archived(z,n):
    matches=[x for x in z.namelist() if x==n or x.endswith("/"+n)]
    assert len(matches)==1,(n,matches)
    return z.read(matches[0])
def manifest_archive(z,receipt):
    members=receipt.get("members")
    if not isinstance(members,dict):return 0
    actual={i.filename for i in z.infolist() if not i.is_dir()}
    assert actual==set(members),(len(actual),len(members))
    for n,m in members.items():
        b=z.read(n)
        assert len(b)==m["bytes"] and sha(b)==m["sha256"],n
    return len(members)
receipt=j(E/"metal-fan-archive-receipt.json")
rawpath=E/receipt["archive"]; assert sha(rawpath.read_bytes())==receipt["sha256"]
derived=j(E/"derived-analyses-metal-fan-receipt.json"); dp=E/derived["archive"]
assert dp.stat().st_size==derived["archive_bytes"] and sha(dp.read_bytes())==derived["archive_sha256"]
manifest=j(ROOT/"experiments/sdr/protocol-manifest-metal.json")
for p in ("experiments/sdr/protocol.h","experiments/sdr/protocol.cpp","experiments/sdr/test_protocol.cpp"):
    assert sha((ROOT/p).read_bytes())==manifest["files_sha256"][p],p
core=O/"fan-rebuilt-core"
cmd=["g++","-std=c++17","-O2","-g","-Wall","-Wextra","-Werror",str(ROOT/"experiments/sdr/protocol.cpp"),str(ROOT/"experiments/sdr/test_protocol.cpp"),"-o",str(core)]
subprocess.run(cmd,check=True,timeout=90)
core=core.resolve()
# Independently derive payload bytes from MSB-first on-wire bits, regroup LSB-first.
def payload_map(data,meta):
    bits="".join(format(x,"08b") for x in data); span=112+meta["payload_bits"]
    assert len(bits)==span*meta["frame_count"] and span%8==0
    expected={}
    for i in range(meta["frame_count"]):
        start=i*span; frame=data[start//8:(start+span)//8]
        assert frame[:8]==bytes.fromhex("55555555d391c5a7")
        seq=int.from_bytes(frame[8:10],"little")
        body=bits[start+112:start+span]
        expected[seq]=bytes(int(body[k:k+8][::-1],2) for k in range(0,len(body),8))
    assert set(expected)==set(range(meta["frame_count"]))
    return expected
stim=j(E/"sdr-metal-fast-demod-stimuli/manifest.json")
by_digest={}
for record in stim["records"]:
    prefix=record["prefix"]; name=prefix+"-symbols.bits"
    b=(E/"sdr-metal-fast-demod-stimuli"/name).read_bytes()
    assert sha(b)==record["files"][name]
    by_digest[sha(b)]=(record["metadata"],b)
def signed10(v):return v-1024 if v>=512 else v
def convert(data):
    assert len(data)%4==0
    out=bytearray(); mins=[512,512]; maxs=[-513,-513]; metadata=set()
    for (word,) in struct.iter_unpack("<I",data):
        fields=(signed10(word%1024),signed10((word//1024)%1024))
        for k,v in enumerate(fields):out.append((v//4)%256);mins[k]=min(mins[k],v);maxs[k]=max(maxs[k],v)
        metadata.add(word//1048576)
    return bytes(out),dict(samples=len(data)//4,I10_range=[mins[0],maxs[0]],native_minus_Q10_range=[mins[1],maxs[1]],metadata_values=len(metadata))
published={(r["receiver"],r["run_id"]):r for r in csv.DictReader((E/"FAN-FRAMED-REPEAT.csv").open(newline="")) if r["cohort"]=="fan"}
results=[]
with zipfile.ZipFile(rawpath) as z,zipfile.ZipFile(dp) as d:
    count=manifest_archive(z,receipt)
    assert sha(archived(d,derived["manifest_member"]))==derived["manifest_sha256"]
    assert d.testzip() is None
    for receiver in ("rx","rx2"):
        prefix="physical/metal-dual-fan-framed-01/"+receiver
        capture=json.loads(archived(z,prefix+"/results.json"))
        assert capture["status"]=="CAPTURE COMPLETE"
        demod_prefix="evidence/metal-fan-framed-"+receiver+"-demod"
        demod_manifest=j(E/demod_prefix/"manifest.json") if (E/demod_prefix/"manifest.json").is_file() else j(E/("metal-fan-framed-"+receiver+"-demod")/"manifest.json")
        assert sha(archived(z,prefix+"/results.json"))==demod_manifest["input_results_sha256"]
        assert sha(archived(z,prefix+"/artifact-hashes.json"))==demod_manifest["input_artifact_manifest_sha256"]
        assert sha((E/"sdr-metal-fast-demod-stimuli/manifest.json").read_bytes())==demod_manifest["input_stimulus_manifest_sha256"]
        for run in capture["runs"]:
            assert run["status"]=="ACQUIRED" and len(run["snapshots"])==1
            rid=run["run_id"]; snap=run["snapshots"][0]; hdr=snap["header"]
            data=archived(z,prefix+"/"+rid+"/"+snap["file"])
            uploaded=archived(z,prefix+"/"+rid+"/uploaded-bits.bin")
            assert sha(data)==snap["sha256"] and len(data)==hdr["sample_count"]*4==hdr["raw_bytes"]
            assert f"{binascii.crc32(data)&0xffffffff:08x}"==hdr["crc32"]
            assert sha(uploaded)==run["uploaded_bits_sha256"]
            meta,source=by_digest[sha(uploaded)]; assert uploaded==source
            expected=payload_map(uploaded,meta)
            iq,stats=convert(data)
            rel=rid+"/"+Path(snap["file"]).stem+"/native-shift2.i8"
            assert sha(iq)==demod_manifest["outputs"][rel],(receiver,rid,"conversion hash")
            assert iq==archived(d,demod_prefix+"/"+rel)
            work=O/(receiver+"-"+rid); work.mkdir(exist_ok=True)
            (work/"iq.i8").write_bytes(iq)
            baud=run["settings"]["baud"]; rate=hdr["nominal_rate_hz"]
            assert baud>0 and rate==run["settings"]["rate_hz"]
            proc=subprocess.run([str(core),"--demod-i8",str(work/"iq.i8"),str(rate),str(baud),str(work/"decoded.pcm"),str(work/"frames.jsonl"),str(meta["stream_id"])],capture_output=True,text=True,timeout=60)
            (work/"decoder-stdout.txt").write_text(proc.stdout);(work/"decoder-stderr.txt").write_text(proc.stderr)
            frames=[json.loads(l) for l in (work/"frames.jsonl").read_text().splitlines() if l.strip()]
            receipt_core=json.loads(proc.stdout)
            assert receipt_core["schema"]=="greenfield_sdr_demod/1" and receipt_core["evidence_class"]=="HOST_DEMODULATION"
            assert receipt_core["input_iq_samples"]==hdr["sample_count"] and receipt_core["sample_rate_hz"]==rate and receipt_core["requested_symbol_rate"]==baud
            assert receipt_core["stream_id"]==meta["stream_id"] and receipt_core["frames_decoded"]==len(frames)
            assert receipt_core["pcm_bytes"]==(work/"decoded.pcm").stat().st_size
            # Pinned core defines 3 for zero frames or a configuration change;
            # only the zero-frame case is expected in this paced cohort.
            assert proc.returncode==0 or (proc.returncode==3 and not frames and receipt_core["config_changes"]==0),(receiver,rid,proc.returncode,proc.stdout,proc.stderr)
            fields=("source_rate_hz","channels","oversample","payload_bits","stream_id")
            matching=[f for f in frames if f.get("header_crc_valid") is True and all(f.get(k)==meta[k] for k in fields)]
            seen=set(); n=errors=0
            for f in matching:
                seq=f["sequence"]
                if seq in seen or seq not in expected:continue
                seen.add(seq);actual=bytes.fromhex(f["payload_hex"]); ref=expected[seq]
                assert len(actual)==len(ref)
                n+=8*len(actual);errors+=sum((a^b).bit_count() for a,b in zip(actual,ref))
            pub=published[(receiver,rid)]
            assert bool(matching)==(pub["matching_headers"]=="True"),(receiver,rid,len(matching))
            assert len(seen)==int(pub["unique_known_frames"])
            assert n==int(pub["conditional_payload_bits"] or 0) and errors==int(pub["conditional_payload_errors"] or 0),(receiver,rid,n,errors)
            results.append(dict(receiver=receiver,run_id=rid,requested_baud=baud,nominal_rate_hz=rate,raw_sha256=sha(data),conversion_sha256=sha(iq),decoder_exit=proc.returncode,matching_headers=len(matching),unique_known_frames=len(seen),conditional_bits=n,conditional_errors=errors,conditional_BER=errors/n if n else None,**stats))
assert len(results)==12==len(published)
summary=dict(evidence_class="HOST-REPRODUCED",scope="Fan cohort only: independent signed-field conversion and known-sequence payload XOR; same pinned upstream demodulator rebuilt, not independent algorithm. No new physical measurement, calibrated clock, RF loss, continuous audio or thermal causality.",raw_member_sha256_checks=count,cohort_snapshots=len(results),core_sha256=sha(core.read_bytes()),core_source_revision="771064d419c4391f8252a31107606f4a801e8186",results=results)
(O/"fan-sdr-replay.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps(summary,indent=2))
