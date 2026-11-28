"""Independently recompute nearest-rank summaries from paired raw readings.
No target timings are inferred from host rows; future serial captures are unverified."""
import csv, json, math, sys
from collections import defaultdict
from pathlib import Path

def verify(path):
    rows=list(csv.reader(Path(path).read_text(encoding="utf-8").splitlines()))
    meta=[r for r in rows if r and r[0]=="META"]
    assert len(meta)==1 and meta[0][1] in ("physical-target","host-native")
    target=meta[0][1]=="physical-target"
    raw=defaultdict(dict); bench={}; cycles={}
    for r in rows:
        if not r: continue
        if r[0]=="RAW":
            assert len(r)==7
            key=(r[1],int(r[2]),int(r[3])); i=int(r[4]); ns=int(r[5])
            c=int(r[6]) if target else None
            assert ns>=0 and (target or r[6]=="NA") and (c is None or c>=0)
            assert i not in raw[key]; raw[key][i]=(ns,c)
        elif r[0] in ("BENCH","CYCLES"):
            assert len(r)==9
            key=(r[1],int(r[2]),int(r[3])); d=bench if r[0]=="BENCH" else cycles
            assert key not in d
            d[key]=(int(r[4]),[int(x) for x in r[5:]])
    assert raw and raw.keys()==bench.keys()
    assert cycles.keys()==bench.keys() if target else not cycles
    def stats(v):
        s=sorted(v)
        return [s[math.ceil(p*len(s))-1] for p in (.5,.95,.99,1)]
    for key, readings in raw.items():
        n, expected=bench[key]
        assert n==101 and set(readings)==set(range(n))
        assert stats([v[0] for v in readings.values()])==expected, key
        if target:
            assert cycles[key]==(n,stats([v[1] for v in readings.values()])),key
    summaries=[r for r in rows if r and r[0]=="SUMMARY"]
    assert len(summaries)==1 and summaries[0][2]=="0" and rows.count(["END"])==1
    return dict(evidence_class="PHYSICAL-UNVERIFIED-CAPTURE" if target else "HOST-REPRODUCED",
                workloads=len(raw),raw_rows=sum(map(len,raw.values())),percentile_replay="PASS",
                skipped=sum(r[0]=="SKIP" for r in rows if r),observer_empty=next((v[1] for k,v in bench.items() if k[0]=="observer_empty"),None))
if __name__=="__main__": print(json.dumps(verify(sys.argv[1]),indent=2))
