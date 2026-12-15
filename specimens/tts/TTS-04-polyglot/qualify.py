import argparse,copy,hashlib,json,math,os,pathlib,shlex,struct,subprocess,sys,time,wave
from compile_profile import compile_profile,load
root=pathlib.Path(__file__).resolve().parents[3];here=pathlib.Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument("--out",type=pathlib.Path,default=root/"out"/"polyglot")
out=parser.parse_args().out.resolve();out.mkdir(parents=True,exist_ok=True)
base=load(here/"profiles/base.json");invented=load(here/"profiles/vesper.json")
for name,p in (("base",base),("vesper",invented)):
 (out/(name+".pgp")).write_bytes(compile_profile(p))
subprocess.run([sys.executable,str(here/"compile_profile.py"),str(here/"profiles/base.json"),"--header",str(out/"pg_default.h")],check=True)
for modify in (lambda p:p["phones"].append(p["phones"][0]),lambda p:p["phones"][0].update(ms=9999),lambda p:p["rules"].update(x=["NOPE"])):
 p=copy.deepcopy(base);modify(p)
 try:compile_profile(p)
 except ValueError:pass
 else:raise AssertionError("invalid profile admitted")
subprocess.run([sys.executable,"-B","-m","unittest","-v","test_upload_profile.py"],cwd=here,check=True)
cc=os.environ.get("CC","gcc");flags=shlex.split(os.environ.get("CFLAGS","-O2 -Wall -Wextra -Werror"))
exe=out/("polyglot.exe" if os.name=="nt" else "polyglot")
subprocess.run([cc,"-std=c11","-D_POSIX_C_SOURCE=200809L",*flags,"-ffp-contract=off","-I"+str(root/"support/tts-frontend"),"-I"+str(root/"support/tts-uac-cdc"),str(root/"support/tts-frontend/tts_frontend.c"),str(here/"polyglot.c"),str(here/"native.c"),"-lm","-o",str(exe)],check=True)
subprocess.run([str(exe),"--test",str(out/"base.pgp"),str(out/"vesper.pgp")],check=True)
items=[dict(i,profile="base",mode="shared-"+i["mode"]) for i in json.loads((root/"tools/tts/comparative_corpus.json").read_text())["items"]]
items += [dict(id="same-base",profile="base",mode="phonemes",payload="M AA1 S IY2"),dict(id="same-vesper",profile="vesper",mode="phonemes",payload="M AA1 S IY2"),dict(id="vesper-poem",profile="vesper",mode="text",payload="sala khaz sala mi"),dict(id="vesper-new",profile="vesper",mode="phonemes",payload="KHA LU2 ZE M IY1"),dict(id="base-override",profile="base",mode="text",payload="hello world"),dict(id="base-heldout",profile="base",mode="text",payload="violet machine")]
phrase=subprocess.check_output([sys.executable,str(here/"compile_profile.py"),str(here/"profiles/vesper.json"),"--generate","911"],text=True).strip()
items.append(dict(id="vesper-generated",profile="vesper",mode="phonemes",payload=phrase))
rows=[];start=time.perf_counter()
for item in items:
 wav=out/(item["id"]+".wav");c=item.get("controls",{})
 cmd=[str(exe),str(out/(item["profile"]+".pgp")),item["mode"],item["payload"],str(wav),*[str(c.get(k,v)) for k,v in zip(("rate","pitch","stress","voice"),(100,0,100,1))]]
 subprocess.run(cmd,check=True);original=wav.read_bytes();subprocess.run(cmd,check=True);assert original==wav.read_bytes()
 with wave.open(str(wav),"rb") as w:
  n=w.getnframes();x=struct.unpack("<%dh"%n,w.readframes(n))
 rows.append(dict(item,seconds=n/48000,peak=max(map(abs,x))/32768,rms=math.sqrt(sum(a*a for a in x)/n)/32768,silence_fraction=sum(a==0 for a in x)/n,clipped=sum(abs(a)>=32767 for a in x),sha256=hashlib.sha256(original).hexdigest()))
assert all(r["rms"]>0 for r in rows)
d={r["id"]:r for r in rows};assert d["same-base"]["sha256"]!=d["same-vesper"]["sha256"]
elapsed=time.perf_counter()-start
# Compile and execute the real production adapter, POLYGLOT binding, and engine.
adapter_sources=[str(root/"support/tts-uac-cdc/audio_queue.c"),
                 str(root/"support/tts-uac-cdc/transport_core.c"),
                 str(root/"support/tts-frontend/tts_frontend.c"),
                 str(here/"polyglot.c"),
                 str(here/"firmware/main/engine_binding.c")]
mock=root/"tests/tts/adapter_mocks"
include_args=["-I"+str(mock),"-I"+str(root/"support/tts-uac-cdc"),
              "-I"+str(root/"support/tts-frontend"),"-I"+str(here),"-I"+str(out)]
for test_name,run_args in (("test_control_adapter.c",["phon"]),
                           ("test_control_adapter.c",["text"]),
                           ("test_distinct_profile_adapter.c",[str(out/"vesper.pgp")])):
 tag="distinct" if test_name.startswith("test_distinct") else run_args[0]
 adapter=out/(pathlib.Path(test_name).stem+"-"+tag+(".exe" if os.name=="nt" else ""))
 subprocess.run([cc,"-std=c11","-D_POSIX_C_SOURCE=200809L",*flags,"-DTTS_ENGINE_CONTROL=1",*include_args,*adapter_sources,str(here/test_name),"-lm","-o",str(adapter)],check=True)
 subprocess.run([str(adapter),*run_args],check=True)
(out/"receipt.json").write_text(json.dumps(dict(rows=rows,host_wall_s=elapsed,host_rtf_including_two_renders=elapsed/(2*sum(r["seconds"] for r in rows)),upload_controller_regression_methods=7),indent=2)+"\n")
