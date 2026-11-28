#!/usr/bin/env python3
"""Extract one complete serial benchmark from a saved UTF-8 terminal log."""
import argparse
import csv
import json
from pathlib import Path
from budget import load
p=argparse.ArgumentParser()
p.add_argument("log",type=Path)
p.add_argument("output",type=Path)
a=p.parse_args()
lines=a.log.read_text(encoding="utf-8",errors="replace").splitlines()
start=[i for i,x in enumerate(lines) if x.startswith("META,")]
if len(start)!=1: p.error("Require exactly one META line (capture one fresh boot)")
end=[i for i in range(start[0],len(lines)) if lines[i]=="END"]
if len(end)!=1: p.error("Require exactly one END line")
prefixes=("META,","SCHEMA,","CHECK,","QUALITY,","BENCH,","RAW,","CYCLES,","CORE,","HEAP,","SKIP,","MEMORY_FAIL,","SUMMARY,","END")
rows=[x for x in lines[start[0]:end[0]+1] if x.startswith(prefixes)]
a.output.write_text("\n".join(rows)+"\n",encoding="utf-8")
try:
    records=load(a.output)
except ValueError as e:
    p.error(str(e))
print(json.dumps({"class":"PHYSICAL-UNVERIFIED-CAPTURE","benchmark_rows":len(records),"file":str(a.output),"note":"Capture labels alone are not provenance; supply board, binary and run receipt."},indent=2))
