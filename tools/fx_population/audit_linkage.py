#!/usr/bin/env python3
"""Gate actual TinyUSB->public app hook->pinned component calls in linked Xtensa code."""
import argparse
import hashlib
import json
import pathlib
import re


def functions(text):
    starts=list(re.finditer(r"^([0-9a-f]+) <([^>]+)>:\s*$",text,re.M))
    result={}
    for i,m in enumerate(starts):
        result[m[2]]=text[m.start():starts[i+1].start() if i+1<len(starts) else len(text)]
    return result


def audit(text):
    bodies=functions(text)
    caller=bodies.get("audiod_control_xfer_cb","")
    checks={}
    for name in ["tud_audio_set_itf_cb","tud_audio_set_itf_close_ep_cb"]:
        component=name.replace("tud_audio_","fx_component_")
        pattern=lambda symbol:rf"\b(?:call(?:0|4|8|12)?|j)\b[^\n]*<{re.escape(symbol)}>"
        checks["tinyusb_calls_"+name]=bool(re.search(pattern(name),caller))
        checks[name+"_calls_component"]=bool(re.search(pattern(component),bodies.get(name,"")))
        checks["tinyusb_no_direct_"+component]=not bool(re.search(pattern(component),caller))
    return checks


def main():
    p=argparse.ArgumentParser()
    p.add_argument("disassembly",type=pathlib.Path)
    p.add_argument("--out",type=pathlib.Path,required=True)
    args=p.parse_args()
    text=args.disassembly.read_text()
    checks=audit(text)
    report={"schema":"fx-actual-linkage-v1","evidence_class":"BUILD-LINKED-CALL-SITES",
            "disassembly_sha256":hashlib.sha256(args.disassembly.read_bytes()).hexdigest(),
            "checks":checks,"status":"PASS" if all(checks.values()) else "FAIL",
            "physical_usb_execution":"NOT-RUN"}
    args.out.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))
    if not all(checks.values()):
        raise SystemExit("FAIL: compiled USB lifecycle hooks are absent or bypassed")


if __name__=="__main__":
    main()
