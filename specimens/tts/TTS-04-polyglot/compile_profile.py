import argparse,binascii,json,pathlib,re,struct,random
def require(ok,msg):
 if not ok: raise ValueError(msg)
def integer(x,a,b): return type(x) is int and a<=x<=b
def compile_profile(p):
 require(set(p)=={"schema","name","stress","phones","rules","overrides"} and p["schema"]==1,"profile schema")
 require(isinstance(p["name"],str) and 1<=len(p["name"])<=64,"name")
 require(p["stress"] in ("none","first","last"),"stress")
 phones=p["phones"];require(isinstance(phones,list) and 1<=len(phones)<=48,"phones")
 ids={};body=bytearray()
 for i,x in enumerate(phones):
  require(set(x)=={"symbol","class","ms","pitch","open","front","round","voice","amp"},"phone fields")
  s=x["symbol"];require(isinstance(s,str) and re.fullmatch("[A-Z]{1,4}",s) and s not in ids,"symbol")
  require(integer(x["class"],0,2) and ((i==0)==(s=="PAU" and x["class"]==0)) and (i==0 or x["class"]!=0),"pause/class")
  require(integer(x["ms"],12,1000) and integer(x["pitch"],-12,12),"duration/pitch")
  require(all(integer(x[k],0,100) for k in ("open","front","round","voice","amp")),"parameters")
  ids[s]=i;body+=struct.pack("<5sBH6B2x",s.encode(),x["class"],x["ms"],x["pitch"]+12,*[x[k] for k in ("open","front","round","voice","amp")])
 rules=[]
 for whole,table in enumerate((p["rules"],p["overrides"])):
  require(isinstance(table,dict),"rule map")
  for key,seq in sorted(table.items()):
   require(re.fullmatch("[a-z]{1,8}",key) and isinstance(seq,list) and 1<=len(seq)<=4 and all(s in ids and ids[s]!=0 for s in seq),"rule")
   a=[ids[s] for s in seq];rules.append(struct.pack("<9sB4BBx",key.encode(),len(a),*(a+[0]*(4-len(a))),whole))
 require(len(rules)<=64,"rule count")
 body+=b"".join(rules)
 return struct.pack("<4s4BI",b"PGP1",len(phones),len(rules),("none","first","last").index(p["stress"]),0,binascii.crc32(body))+body
def load(path):
 def unique(pairs):
  d={}
  for k,v in pairs:
   require(k not in d,"duplicate JSON key");d[k]=v
  return d
 require(path.stat().st_size<=65536,"profile source size")
 return json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique)
if __name__=="__main__":
 ap=argparse.ArgumentParser();ap.add_argument("profile",type=pathlib.Path);ap.add_argument("--out",type=pathlib.Path);ap.add_argument("--header",type=pathlib.Path);ap.add_argument("--generate",type=int);a=ap.parse_args()
 p=load(a.profile);data=compile_profile(p)
 if a.out:a.out.write_bytes(data)
 if a.header:a.header.write_text("#ifndef PG_DEFAULT_H\n#define PG_DEFAULT_H\nstatic const unsigned char pg_default[]={"+",".join(map(str,data))+"};\n#endif\n",encoding="ascii")
 if a.generate is not None:
  rng=random.Random(a.generate);c=[x["symbol"] for x in p["phones"] if x["class"]==2];v=[x["symbol"] for x in p["phones"] if x["class"]==1];require(c and v,"grammar requires C and V")
  print(" ".join(y for i in range(6) for y in (rng.choice(c),rng.choice(v)+("2" if i==2 else "0"))))
