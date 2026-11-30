import hashlib,json,math,os,pathlib,shlex,struct,subprocess,time,wave
root=pathlib.Path(__file__).resolve().parents[3]; here=pathlib.Path(__file__).resolve().parent
out=root/"out"/"neurovox";out.mkdir(parents=True,exist_ok=True)
cc=os.environ.get("CC","gcc");flags=shlex.split(os.environ.get("CFLAGS","-O2 -Wall -Wextra -Werror"))
exe=out/("neurovox.exe" if os.name=="nt" else "neurovox")
subprocess.run([cc,"-std=c11","-D_POSIX_C_SOURCE=200809L",*flags,"-ffp-contract=off","-I"+str(root/"support/tts-frontend"),"-I"+str(root/"support/tts-uac-cdc"),str(root/"support/tts-frontend/tts_frontend.c"),str(here/"neurovox.c"),str(here/"native.c"),"-lm","-o",str(exe)],check=True)
subprocess.run([str(exe),"--test"],check=True)
items=json.loads((root/"tools/tts/comparative_corpus.json").read_text())["items"]
items+= [{"id":"heldout-1","mode":"phonemes","payload":"M AE2 Z UW1 SH EH1"},{"id":"heldout-2","mode":"text","payload":"A violet engine sings at dawn."}]
receipt={}
for mode in range(4):
 rows=[]; start=time.perf_counter()
 for item in items:
  wav=out/f"{mode}-{item['id']}.wav";c=item.get("controls",{})
  subprocess.run([str(exe),str(mode),item["mode"],item["payload"],str(wav),*[str(c.get(k,v)) for k,v in zip(("rate","pitch","stress","voice"),(100,0,100,1))]],check=True)
  with wave.open(str(wav),"rb") as w:
   n=w.getnframes();x=struct.unpack("<%dh"%n,w.readframes(n))
  mean=sum(x)/n/32768
  rows.append(dict(id=item["id"],seconds=n/48000,peak=max(map(abs,x))/32768,rms=math.sqrt(sum(a*a for a in x)/n)/32768,dc=mean,silence_fraction=sum(a==0 for a in x)/n,clipped=sum(abs(a)>=32767 for a in x),sha256=hashlib.sha256(wav.read_bytes()).hexdigest()))
 elapsed=time.perf_counter()-start
 receipt[str(mode)]=dict(rows=rows,host_wall_s=elapsed,host_rtf=elapsed/sum(r["seconds"] for r in rows))
assert any(a["sha256"]!=b["sha256"] for a,b in zip(receipt["0"]["rows"],receipt["2"]["rows"]))
assert any(a["sha256"]!=b["sha256"] for a,b in zip(receipt["0"]["rows"],receipt["3"]["rows"]))
assert max(r["peak"] for r in receipt["0"]["rows"]) < .90
assert all(r["clipped"] == 0 for r in receipt["0"]["rows"])
assert max(abs(r["dc"]) for r in receipt["0"]["rows"]) < .01
(out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
