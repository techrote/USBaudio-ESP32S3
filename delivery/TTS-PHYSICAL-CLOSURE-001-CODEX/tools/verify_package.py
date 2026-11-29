#!/usr/bin/env python3
"""Prepare and verify the GitHub-edition Codex package. Never performs device I/O."""
import argparse, hashlib, json, pathlib, stat, subprocess, zipfile, shutil, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
REPO="techrote/USBaudio-ESP32S3"
HEAD="beb2ec2848fc8a38d6114e6a23272c74b08365f1"
TREE="c9588ad33e058078e8e6457d195b7f980646cf16"
IDF="880a203ae603d08a94d06aa01e0d6761958e5e9e"
RUN=46262599470
ARTIFACTS={
 "TTS-01-microvox":(15310607513,"tts-target-TTS-01-microvox.zip","b64019cb34a7f2a917ab570a4752042690c60da6fe2cd9321815869ee5d5782b"),
 "TTS-02-lpc-speak":(15310722092,"tts-target-TTS-02-lpc-speak.zip","83f38112fd5d55dac94167b1db7a4e99e1f990996a041b7bb526584102964fd4"),
 "native":(15310697923,"tts-native-gcc-O2.zip","fd06e3633c37add2e82d33ad13d69d558cd73087eb327fa1d6847e06fe8fc736"),
}
JOBS={"Native / gcc-O2","Native / clang-O3","Native / sanitizers","Native / transport ThreadSanitizer","ESP32-S3 / TTS-01-microvox","ESP32-S3 / TTS-02-lpc-speak"}
APP={"TTS-01-microvox":"8fa1b50111bc09c8bdd7d26ff51489ce98c9194a809541a4e3a77142cf21eed6","TTS-02-lpc-speak":"1f5a31c313e1fec7019944043b96bb3c8ee31449cdc072524459fd106c3c5b4b"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def digest(data): return hashlib.sha256(data).hexdigest()
def safe(root,name):
    p=pathlib.PurePosixPath(name)
    require(p.parts and not p.is_absolute() and not any(x in (".","..") or ":" in x for x in p.parts) and "\\" not in name,"unsafe path "+name)
    dest=root.joinpath(*p.parts).resolve()
    require(dest.is_relative_to(root.resolve()),"path escaped "+name)
    return dest
def check_zip(z):
    names=z.namelist()
    require(len(names)==len(set(n.casefold() for n in names)),"duplicate ZIP names")
    for i in z.infolist():
        safe(ROOT,i.filename)
        require(not stat.S_ISLNK(i.external_attr>>16),"symlink in ZIP")
    require(z.testzip() is None,"ZIP CRC failed")
def gh(path): return json.loads(subprocess.check_output(["gh","api",f"repos/{REPO}/{path}"]))
def download():
    run=gh(f"actions/runs/{RUN}")
    require(run["head_sha"]==HEAD and run["status"]=="completed" and run["conclusion"]=="success","run identity/result mismatch")
    jobs=gh(f"actions/runs/{RUN}/jobs?per_page=100")["jobs"]
    require({j["name"] for j in jobs}==JOBS and len(jobs)==6 and all(j["conclusion"]=="success" for j in jobs),"six-job gate failed")
    require(gh(f"git/commits/{HEAD}")["tree"]["sha"]==TREE,"tree mismatch")
    (ROOT/"inputs").mkdir(exist_ok=True)
    for key,(aid,name,sha) in ARTIFACTS.items():
        meta=gh(f"actions/artifacts/{aid}")
        require(meta["workflow_run"]["id"]==RUN and not meta["expired"] and meta["digest"]=="sha256:"+sha,"artifact metadata mismatch "+name)
        dst=ROOT/"inputs"/name
        if dst.exists():
            require(digest(dst.read_bytes())==sha,"existing archive mismatch "+name)
            continue
        tmp=dst.with_suffix(".part")
        try:
            with tmp.open("wb") as f:
                subprocess.run(["gh","api",f"repos/{REPO}/actions/artifacts/{aid}/zip"],stdout=f,check=True)
            require(digest(tmp.read_bytes())==sha,"archive digest mismatch "+name)
            tmp.replace(dst)
        finally:
            tmp.unlink(missing_ok=True)
def verify_inputs():
    q={"schema":1,"edition":"github-hosted native evidence; not original local evidence ZIP","repository":REPO,"pr":30,"issue":34,"head":HEAD,"tree":TREE,"sdk_commit":IDF,"run_id":RUN,"software":"PASS","physical":"NOT RUN","intelligibility":"NOT RUN","disposition":"Draft/HOLD","targets":[]}
    for key,(aid,name,sha) in ARTIFACTS.items():
        p=ROOT/"inputs"/name
        require(p.is_file() and digest(p.read_bytes())==sha,"archive digest mismatch "+name)
        with zipfile.ZipFile(p) as z:
            check_zip(z)
            if key=="native":
                names=z.namelist()
                require(sum(n.lower().endswith(".wav") for n in names)==50,"expected 50 WAV files")
                require(sum(pathlib.PurePosixPath(n).name.startswith("plan-") and n.endswith(".json") for n in names)==17,"expected 17 plan files")
                for n in names:
                    if n.endswith(".json"): json.loads(z.read(n))
                q["native_evidence"]={"artifact_id":aid,"package_path":"inputs/"+name,"archive_sha256":sha,"bytes":p.stat().st_size,"kind":"hosted native render, not USB capture"}
                continue
            r=json.loads(z.read(key+"-target-receipt.json"))
            require((r["schema"],r["specimen"],r["source_sha"],r["target"],r["no_psram"])==(2,key,HEAD,"esp32s3",True),"target identity mismatch")
            require(z.read("source.txt").decode().strip()==HEAD and z.read("idf-commit.txt").decode().strip()==IDF,"source/SDK mismatch")
            require("14.2.0" in z.read("compiler.txt").decode(),"compiler mismatch")
            require(r["write_flash_args"]==["--flash_mode","dio","--flash_size","4MB","--flash_freq","80m"],"flash args mismatch")
            require(r["extra_esptool_args"].get("chip")=="esp32s3" and r["extra_esptool_args"].get("before")=="default_reset" and r["extra_esptool_args"].get("after")=="hard_reset","esptool args mismatch")
            flash=r["flash_tuple"]
            require(len(flash)==3 and {int(f["offset"],0) for f in flash}=={0,0x8000,0x10000},"flash tuple mismatch")
            for f in flash:
                data=z.read(f["artifact_path"])
                require(len(data)==f["bytes"] and digest(data)==f["sha256"],"flash image mismatch")
                if int(f["offset"],0)==0x10000: require(f["sha256"]==APP[key],"application mismatch")
            q["targets"].append({"specimen":key,"artifact_id":aid,"archive_sha256":sha,"bytes":p.stat().st_size,"package_path":"inputs/"+name,"receipt":r})
    return q
def payload():
    return sorted(p for p in ROOT.rglob("*") if p.is_file() and p.name!="SHA256SUMS.txt" and "__pycache__" not in p.parts and "verified-inputs" not in p.parts)
def write_metadata(q):
    (ROOT/"qualification.json").write_text(json.dumps(q,indent=2)+"\n",encoding="utf-8")
    # Explicit package payload list; never hash arbitrary local evidence/worktrees.
    files=[ROOT/"qualification.json",ROOT/"CODEX-MISSION.md",ROOT/"START-HERE.md"]
    for d in ["tools","templates","inputs","corpus"]:
        files.extend(p for p in (ROOT/d).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    (ROOT/"SHA256SUMS.txt").write_text("".join(digest(p.read_bytes())+"  "+p.relative_to(ROOT).as_posix()+"\n" for p in sorted(set(files))),encoding="utf-8")
def extract(q,dest):
    dest=dest.resolve()
    dest.mkdir(parents=True,exist_ok=False)
    commands={}
    for key,(aid,name,sha) in ARTIFACTS.items():
        root=dest/key
        root.mkdir()
        with zipfile.ZipFile(ROOT/"inputs"/name) as z:
            check_zip(z)
            for info in z.infolist():
                p=safe(root,info.filename)
                if info.is_dir(): p.mkdir(parents=True,exist_ok=True)
                else:
                    p.parent.mkdir(parents=True,exist_ok=True)
                    with p.open("xb") as f: f.write(z.read(info))
        if key=="native": continue
        r=next(t["receipt"] for t in q["targets"] if t["specimen"]==key)
        argv=["python","-m","esptool","--chip","esp32s3","--port","AUTHORIZED_ROM_COM","--before","default_reset","--after","hard_reset","write_flash",*r["write_flash_args"]]
        for f in sorted(r["flash_tuple"],key=lambda f:int(f["offset"],0)): argv.extend([f["offset"],str(safe(root,f["artifact_path"]))])
        commands[key]={"argv_review_only":argv,"powershell_review_only":" ".join("'"+x.replace("'","''")+"'" for x in argv),"authorization":"NOT AUTHORIZED; do not execute before owner device-specific permission and recovery checks"}
    (dest/"verified-preflight.json").write_text(json.dumps({"head":HEAD,"run":RUN,"flash_executed":False,"commands":commands},indent=2)+"\n",encoding="utf-8")
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--download",action="store_true")
    ap.add_argument("--extract",type=pathlib.Path)
    a=ap.parse_args()
    if a.download: download()
    q=verify_inputs()
    if a.download: write_metadata(q)
    require(json.loads((ROOT/"qualification.json").read_text(encoding="utf-8"))==q,"qualification metadata mismatch")
    for line in (ROOT/"SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        sha,name=line.split("  ",1)
        require(digest(safe(ROOT,name).read_bytes())==sha,"package file mismatch "+name)
    if a.extract: extract(q,a.extract)
    print("PASS: exact firmware archives and images, hosted native corpus and package integrity. No device I/O.")
if __name__=="__main__":
    try: main()
    except (ValueError,OSError,KeyError,zipfile.BadZipFile,subprocess.CalledProcessError) as e:
        print("HOLD:",e,file=sys.stderr);sys.exit(1)
