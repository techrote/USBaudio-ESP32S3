"""Independent baseline scene/SPI/counter arithmetic from archived target records.
Group identity follows the documented upstream settings-scope hash; no upstream analyser imported.
"""
import csv,hashlib,json,math,sys,zipfile
from collections import Counter,defaultdict
from pathlib import Path
E=Path(sys.argv[1]); O=Path(sys.argv[2]); O.mkdir(parents=True,exist_ok=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def rank(v,p):return sorted(v)[(len(v)*p+99)//100-1]
def minimum(rs,f):
    v=[r[f] for r in rs if isinstance(r.get(f),(int,float))]
    return min(v) if v else None
def maximum(rs,f):
    v=[r[f] for r in rs if isinstance(r.get(f),(int,float))]
    return max(v) if v else None
def scope(run):
    # Baseline captures predate the packed colour scope extension.
    assert not any(r.get("type")=="color_run" for r in run.get("target",[]))
    ends=[r for r in run.get("target",[]) if r.get("type")=="end"]
    end=ends[0] if ends else {}
    obj=dict(settings=run.get("settings",{}),duration_ms=run.get("duration_ms_requested"),warmup_ms=run.get("warmup_ms_requested"),
        actual_settings=[{k:v for k,v in r.items() if k not in ("host_received_elapsed_s","run_id")} for r in run.get("setup_target",[]) if r.get("type")=="scene_settings"],
        histograms_enabled=end.get("histograms_enabled",end.get("instrumentation")))
    return sha(json.dumps(obj,sort_keys=True,separators=(",",":")).encode())[:12]
def eq(x,y,ctx):
    if y in ("",None):assert x is None,(ctx,x,y)
    else:assert x is not None and math.isclose(x,float(y),rel_tol=1e-12,abs_tol=1e-10),(ctx,x,y)
def histbound(b,p):
    n=sum(b)
    if not n or (p==99 and n<100):return None
    need=(n*p+99)//100
    for i,v in enumerate(b):
        need-=v
        if need<=0:return (1<<i) if i<31 else 0xffffffff
    raise AssertionError("histogram")
def compare(published,actual,keys,fields):
    observed=set()
    for p in published:
        k=tuple(p[f] for f in keys);assert k not in observed and k in actual,k;observed.add(k)
        for f in fields:eq(actual[k][f],p[f],(k,f))
    assert observed==set(actual),(observed^set(actual))
    return len(observed)
def table(path):
    with path.open(newline="",encoding="utf-8") as f:return list(csv.DictReader(f))
reports=[]; stress=[]; spi_first=[]
with zipfile.ZipFile(E/"PHYSICAL-CAPTURES-BASELINE.zip") as z:
    for capture,campaign in (("full-01","campaign-full"),("continuation-01","campaign-continuation")):
        b=z.read("physical/"+capture+"/results.json"); j=json.loads(b)
        assert j["schema"]=="cyd-perf-capture/1" and j["evidence_class"]=="physical_measured"
        groups=defaultdict(list); attempted=Counter(r["status"] for r in j["runs"])
        for r in j["runs"]:
            if r["status"]=="MEASURED":groups[(r["workload"],scope(r))].append(r)
        scenes={}; metrics={}; spi={}; run_receipts=[]
        for k,runs in groups.items():
            records=[x for r in runs for x in r.get("target",[])]
            ends=[x for x in records if x.get("type")=="end"]
            samples=[x for x in records if x.get("type")=="sample"]
            if ends:
                assert all(x["complete"] and x["elapsed_us"]>0 for x in ends)
                elapsed=sum(x["elapsed_us"] for x in ends); frames=sum(x["frames"] for x in ends)
                row=dict(repetitions=len(ends),frames=frames,elapsed_s=elapsed/1e6,completed_frames_per_s=frames*1e6/elapsed,
                    temperature_raw_min=minimum(samples,"temperature_raw"),temperature_raw_max=maximum(samples,"temperature_raw"))
                for field,name in (("heap_free_bytes","heap_free_min_bytes"),("heap_largest_bytes","heap_largest_min_bytes"),("heap_min_bytes","heap_boot_low_water_bytes"),("audio_stack_min_bytes","audio_stack_low_water_bytes"),("loop_stack_min_bytes","loop_stack_low_water_bytes")):
                    row[name]=minimum(samples,field)
                for c in (0,1):
                    s=[r for r in samples if r.get(f"core{c}_busy_pct") is not None]
                    t=sum(x[f"cpu{c}_total_ticks"] for x in s); busy=sum(x[f"cpu{c}_busy_ticks"] for x in s)
                    row[f"core{c}_weighted_busy_pct"]=100*busy/t if t else None
                scenes[k]=row
                if k[0]=="sustained/cpu-both-cores":stress.append(dict(capture=capture,raw_samples=len(samples),**row))
            by_metric=defaultdict(list)
            for x in records:
                if x.get("type")=="metric":
                    assert len(x["histogram"])==32 and sum(x["histogram"])==x["count"]
                    by_metric[x["name"]].append(x)
            for name,g in by_metric.items():
                bins=[sum(x["histogram"][i] for x in g) for i in range(32)]
                n=sum(bins); total=sum(x["sum"] for x in g); live=[x for x in g if x["count"]]
                metrics[k+(name,)]=dict(repetitions=len(g),count=n,sum=total,mean=total/n if n else None,
                    min=minimum(live,"min"),max=maximum(live,"max"),p50_upper=histbound(bins,50),p95_upper=histbound(bins,95),p99_upper=histbound(bins,99))
            g=[x for x in records if x.get("type")=="spi"]
            if g:
                v=[t for x in g for t in x["samples_us"]]
                med=rank(v,50); assert len({x["bytes_per_sample"] for x in g})==1
                size=g[0]["bytes_per_sample"]
                spi[k]=dict(repetitions=len(g),samples=len(v),bytes_per_sample=size,median_us=med,p95_us=rank(v,95),p99_us=rank(v,99),max_us=max(v),median_goodput_bytes_per_s=size*1e6/med if med else None)
                first=g[0]["samples_us"]; spi_first.append(dict(workload=k[0],bytes_per_transfer=size,n=len(first),median_us=rank(first,50),p99_us=rank(first,99),max_us=max(first)))
            for r in runs:
                end=next((x for x in r["target"] if x.get("type")=="end"),None)
                s=[x for x in r["target"] if x.get("type")=="sample"]
                run_receipts.append(dict(workload=k[0],scope=k[1],run_id=r.get("run_id"),elapsed_us=end["elapsed_us"] if end else None,frames=end["frames"] if end else None,
                    sample_records=len(s),heap_free_min=minimum(s,"heap_free_bytes"),heap_largest_min=minimum(s,"heap_largest_bytes"),
                    temperature_raw_min=minimum(s,"temperature_raw"),temperature_raw_max=maximum(s,"temperature_raw")))
        scene_fields=("repetitions","frames","elapsed_s","completed_frames_per_s","temperature_raw_min","temperature_raw_max","heap_free_min_bytes","heap_largest_min_bytes","heap_boot_low_water_bytes","audio_stack_low_water_bytes","loop_stack_low_water_bytes","core0_weighted_busy_pct","core1_weighted_busy_pct")
        metric_fields=("repetitions","count","sum","mean","min","max","p50_upper","p95_upper","p99_upper")
        spi_fields=("repetitions","samples","bytes_per_sample","median_us","p95_us","p99_us","max_us","median_goodput_bytes_per_s")
        counts=dict(scenes=compare(table(E/campaign/"summary-scenes.csv"),scenes,("workload","scope"),scene_fields),metrics=compare(table(E/campaign/"summary-metrics.csv"),metrics,("workload","scope","name"),metric_fields),
                    spi=compare(table(E/campaign/"summary-spi.csv"),spi,("workload","scope"),spi_fields))
        reports.append(dict(capture=capture,raw_sha256=sha(b),terminal_status=j["status"],attempted_statuses=dict(attempted),matched=counts,per_run=run_receipts))
assert sum(r["attempted_statuses"]["MEASURED"] for r in reports)==214
summary=dict(evidence_class="HOST-REPRODUCED",scope="baseline primary+continuation target records, exact counters and histogram bounds; no analog continuity, new hardware, calibrated temperatures or cycle-exact utilization",reports=reports,stress=stress,first_spi_repetitions=spi_first)
(O/"baseline-raw-replay.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps({**summary,"reports":[{k:v for k,v in r.items() if k!="per_run"} for r in reports]},indent=2))
