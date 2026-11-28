"""Independent reconstruction from archived target-exported records.
No upstream analysis module, hardware execution, inferred individual RTTs or RF demodulation.
"""
import csv, hashlib, json, math, statistics, sys, zipfile
from collections import Counter, defaultdict
from pathlib import Path
E=Path(sys.argv[1])
out=Path(sys.argv[2]); out.mkdir(parents=True,exist_ok=True)
def sha(b): return hashlib.sha256(b).hexdigest()
def rows(path): return list(csv.DictReader(path.open(newline="",encoding="utf-8")))
def read_member(archive, suffix):
    with zipfile.ZipFile(E/archive) as z:
        names=[n for n in z.namelist() if n.endswith(suffix)]
        assert len(names)==1,(archive,suffix,names)
        b=z.read(names[0])
    return json.loads(b),sha(b)
def rank(v,p):
    assert v
    return sorted(v)[(len(v)*p+99)//100-1]
def stat(v):
    return dict(n=len(v),median_us=rank(v,50),p95_us=rank(v,95),p99_us=rank(v,99),max_us=max(v))
def kernel(archive, capture, expected):
    j,digest=read_member(archive,capture+"/results.json")
    assert digest==expected,(capture,digest)
    groups=defaultdict(list)
    fields=("algorithm","precision","work_unit","seed","large","warmup","samples","working_bytes","output_bytes","work_units_per_step")
    for run in j["runs"]:
        if run["status"]!="MEASURED":continue
        for item in run["target"]:
            if item.get("type")!="kernel":continue
            v=item["samples_us"]
            assert len(v)==256==item["samples"] and all(isinstance(x,(int,float)) and math.isfinite(x) and x>=0 for x in v)
            region=item.get("memory_region",run.get("settings",{}).get("memory_region","internal"))
            key=(item["kernel"],int(item["large"]),region)
            groups[key].append((v,tuple(item.get(f) for f in fields),item["checksum_fnv1a"],run.get("run_id"),item.get("finite")))
    result={}
    for key,g in groups.items():
        assert len({x[1] for x in g})==1
        assert all(x[4] for x in g)
        result[key]=dict(**stat([v for x in g for v in x[0]]),repetitions=len(g),workload=g[0][1],
            fingerprints=[x[2] for x in g],per_run=[dict(run_id=x[3],**stat(x[0])) for x in g])
    return result,dict(capture=capture,sha256=digest,terminal_status=j.get("status"),attempt_status=dict(Counter(x["status"] for x in j["runs"])))
c,cr=kernel("PHYSICAL-CAPTURES-BASELINE.zip","cyd-kernels-fresh-01","cb4d53d91c8d625acab8faed07bbf91aa58a726ccc7e65d6a0510b09ed0dc41d")
s,sr=kernel("PHYSICAL-CAPTURES-SUPPLEMENT.zip","s3-kernels-link-03","d89c28832226ddbe53db4efa2a1faa6876d1eb531ef3fb7d1f5c7017405a312d")
comparison=[]
for row in rows(E/"S3-COMPARISON.csv"):
    k=(row["kernel"],int(row["large"]))
    left,right=c[k+("internal",)],s[k+(row["s3_memory_region"],)]
    assert left["workload"]==right["workload"],k
    for label,got in (("cyd",left),("s3",right)):
        for f in ("n","repetitions","median_us","p95_us","p99_us","max_us"):
            assert float(row[label+"_"+f])==got[f],(k,label,f,row[label+"_"+f],got[f])
    assert set(left["fingerprints"])==set(right["fingerprints"])
    assert math.isclose(left["median_us"]/right["median_us"],float(row["median_ratio_cyd_div_s3"]),rel_tol=1e-12)
    comparison.append(dict(kernel=k[0],large=k[1],region=row["s3_memory_region"],cyd=left,s3=right,
        saving_us=left["median_us"]-right["median_us"],ratio=left["median_us"]/right["median_us"]))
internal=[r for r in comparison if r["region"]=="internal"]
ks=dict(evidence_class="HOST-REPRODUCED",method="nearest rank on target-exported samples_us, 256 samples per repetition; no new physical observations",
    captures=[cr,sr],comparison_rows=len(comparison),cyd_unique_n=sum(r["cyd"]["n"] for r in internal),s3_n=sum(r["s3"]["n"] for r in comparison),
    internal_saving_us=[min(r["saving_us"] for r in internal),max(r["saving_us"] for r in internal)],
    internal_median_ratio=[min(r["ratio"] for r in internal),max(r["ratio"] for r in internal)],comparisons=comparison)
(out/"kernel-raw-replay.json").write_text(json.dumps(ks,indent=2)+"\n")
print(json.dumps({k:v for k,v in ks.items() if k!="comparisons"},indent=2))
# Wireless records expose binned RTT statistics, not individual RTT samples.
# Published cohort membership chooses which attempts were reported; arithmetic is independent.
cohorts={"campaign-link-wifi-02":"link-wifi-02","campaign-link-wifi-retry":"link-wifi-retry-01","campaign-link-fresh-ap":"link-fresh-ap-01"}
records={}; receipt=[]
for cohort,capture in cohorts.items():
    j,digest=read_member("PHYSICAL-CAPTURES-SUPPLEMENT.zip",capture+"/results.json")
    groups=defaultdict(list)
    for run in j["runs"]:
        settings=run.get("settings",{})
        key=tuple(settings.get(k) for k in ("topology","local_workload","mode"))
        groups[key].append(run)
    records[cohort]=(j,groups)
    receipt.append(dict(cohort=cohort,raw_sha256=digest,status=j.get("status"),attempts=len(j["runs"])))
def hist_bound(bins,n,p,maximum):
    if not n or (p==99 and n<100):return None
    target=(n*p+99)//100
    c=0
    for i,v in enumerate(bins):
        c+=v
        if c>=target:return min(maximum,(1<<i) if i<31 else 0xffffffff)
    raise AssertionError("hist count")
def eq_optional(v,s,ctx):
    if s in ("","None",None):
        assert v is None, (ctx,v,s)
    else:
        assert v is not None and math.isclose(v,float(s),rel_tol=1e-10,abs_tol=1e-9),(ctx,v,s)
wr=[]
for row in rows(E/"WIRELESS-OVERVIEW.csv"):
    j,groups=records[row["cohort"]]
    key=tuple(row[k] for k in ("topology","local_workload","mode"))
    attempts=groups[key]
    measured=[r for r in attempts if r["status"]=="MEASURED"]
    assert len(attempts)==int(row["attempted_runs"]) and len(measured)==int(row["measured_runs"]),(key,len(attempts),len(measured),row["attempted_runs"],row["measured_runs"])
    bins=[0]*32; n=0; total=0; minima=[]; maxima=[]; good=[]
    for run in measured:
        def summary(which):
            a=[x for x in run.get(which,[]) if x.get("type")=="link_summary"]
            assert len(a)<=1,(key,which,len(a))
            return a[0] if a else None
        tx,rx=summary("cyd_link"),summary("peer_link")
        if tx is None or rx is None: continue
        count=tx.get("rtt_count",0)
        b=tx.get("rtt_histogram_counts",[])
        if count:
            assert len(b)==32 and sum(b)==count
            bins=[x+y for x,y in zip(bins,b)];n+=count;total+=tx["rtt_sum_us"]
            minima.append(tx["rtt_min_us"]);maxima.append(tx["rtt_max_us"])
        duration=tx.get("duration_us",0)
        if duration and "rx_payload_bytes" in rx:good.append(rx["rx_payload_bytes"]*1e6/duration)
    maximum=max(maxima) if maxima else None
    values=dict(goodput_median_Bps=statistics.median(good) if good else None,goodput_min_Bps=min(good) if good else None,
      goodput_max_Bps=max(good) if good else None,rtt_n=n if n else None,rtt_mean_us=total/n if n else None,
      rtt_min_us=min(minima) if minima else None,rtt_max_us=maximum,rtt_p95_upper_us=hist_bound(bins,n,95,maximum),
      rtt_p99_upper_us=hist_bound(bins,n,99,maximum))
    for k,v in values.items():
        # Upstream uses zero or blank when there are no RTTs; both denote no observations.
        if k=="rtt_n" and n==0 and row[k] in ("","0"):continue
        eq_optional(v,row[k],(key,k))
    wr.append(dict(cohort=row["cohort"],key=key,attempts=len(attempts),measured=len(measured),rtt_bins=bins,**values))
result=dict(evidence_class="HOST-REPRODUCED",method="raw target counters and pooled histogram upper bounds; not individual RTT distribution or one-way delay",
    cohorts=receipt,selected_cells=len(wr),selected_attempts=sum(x["attempts"] for x in wr),selected_measured=sum(x["measured"] for x in wr),cells=wr)
(out/"wireless-raw-replay.json").write_text(json.dumps(result,indent=2)+"\n")
print(json.dumps({k:v for k,v in result.items() if k!="cells"},indent=2))
