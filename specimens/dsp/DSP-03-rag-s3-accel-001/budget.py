#!/usr/bin/env python3
"""Derived single-core block budget. No fabricated timings; reject host data."""
import argparse
import csv
import json
import math
from pathlib import Path

def load(path):
    rows=list(csv.reader(Path(path).read_text(encoding="utf-8").splitlines()))
    meta=[r for r in rows if r and r[0]=="META"]
    summary=[r for r in rows if r and r[0]=="SUMMARY"]
    if len(meta)!=1 or meta[0][1:3]!=["physical-target","esp32s3"]:
        raise ValueError("Require exactly one S3 firmware capture; host not accepted")
    if len(summary)!=1 or int(summary[0][2])!=0 or sum(r==["END"] for r in rows)!=1:
        raise ValueError("Incomplete or failed run")
    results={}
    for r in rows:
        if not r or r[0]!="BENCH": continue
        if len(r)!=9: raise ValueError("Malformed BENCH")
        key=(r[1],int(r[2]))
        reps=int(r[4]); times=list(map(int,r[5:]))
        if key in results or reps!=101 or times!=sorted(times) or times[0]<0:
            raise ValueError("Duplicate or invalid benchmark row")
        results[key]=times
    return results

def model(fs,block,clock,reserve,items,values):
    if fs<=0 or block<=0 or clock<=0 or not 0<=reserve<1: raise ValueError("Invalid parameters")
    period=1e9*block/fs
    costs=[]
    for name,count in items:
        if count<1: raise ValueError("Invalid multiplicity")
        p=values[(name,block)]
        costs.append({"kernel":name,"count":count,"observed_max_ns":p[-1],"sum_max_ns":count*p[-1]})
    total=sum(c["sum_max_ns"] for c in costs)
    return {"class":"DERIVED", "period_ns":period, "nominal_cycles_per_core":clock*1e6*period/1e9,
            "reserve_fraction":reserve,"budget_ns":period*(1-reserve),"sum_isolated_max_ns":total,
            "remaining_ns":period*(1-reserve)-total,"fits_model":total<=period*(1-reserve),
            "items":costs,"limitations":"Sum of isolated observed maxima, not a bound or a measured combined workload. No USB/ISR/RTOS/clock or cache contention guarantee."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--capture",type=Path)
    p.add_argument("--sample-rate",type=int,default=48000)
    p.add_argument("--block",type=int,default=64)
    p.add_argument("--clock-mhz",type=int,default=240)
    p.add_argument("--reserve",type=float,default=0.5)
    p.add_argument("--kernel",action="append",default=[],help="benchmark_id:count")
    a=p.parse_args()
    try:
        items=[(x.rsplit(":",1)[0],int(x.rsplit(":",1)[1])) for x in a.kernel]
        if items and not a.capture: raise ValueError("Measured costs require capture")
        print(json.dumps(model(a.sample_rate,a.block,a.clock_mhz,a.reserve,items,load(a.capture) if a.capture else {}),indent=2))
    except (KeyError,ValueError,IndexError) as e:p.error(str(e))
if __name__=="__main__":main()
