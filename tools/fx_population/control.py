#!/usr/bin/env python3
"""Optional preset/bypass/reset controller. Ordinary UAC audio needs no utility.

Requires hidapi==0.14.0.post4 only for actual device access. --self-test never
loads hidapi, enumerates devices, opens a device, or accesses physical hardware.
"""
import argparse
import json
import pathlib
import re
import struct

INDEX=json.loads(pathlib.Path(__file__).with_name("specimens.json").read_text())


def report(command,value):
    if command not in (1,2,3):
        raise ValueError("Unknown command")
    if command==1 and not 0<=value<3:
        raise ValueError("Preset must be 0, 1 or 2")
    if command==2 and value not in (0,1):
        raise ValueError("Bypass must be zero or one")
    return bytes([1,command,value,0,0,0,0,0,0])


def status(data):
    data=bytes(data)
    if len(data)!=41 or data[0]!=2 or data[1]!=1 or not 5<=data[2]<=10:
        raise ValueError("Unexpected FX status report")
    p=data[1:]
    names=["playback_frames","capture_frames","underflow_frames","dropped_frames",
           "invalid_bytes","resets","max_capture_callback_us","callback_deadline_misses"]
    result=dict(zip(names,struct.unpack_from("<8I",p,4)))
    result.update(specimen=f"FX-{p[1]:02}",preset=p[2],duplex_ready=bool(p[3]&1),
                  bypass=bool(p[3]&2),muted=bool(p[3]&4),primed=bool(p[3]&8),
                  queued_frames=int.from_bytes(p[36:38],"little"),
                  queue_high_water=int.from_bytes(p[38:40],"little"))
    return result


def self_test():
    assert report(1,2)==bytes([1,1,2,0,0,0,0,0,0])
    assert report(2,1)==bytes([1,2,1,0,0,0,0,0,0])
    for command,value in [(1,3),(2,2),(0,0)]:
        try:report(command,value)
        except ValueError:pass
        else:raise AssertionError("Invalid command accepted")
    fixture=bytearray(41);fixture[:5]=bytes([2,1,5,2,11])
    struct.pack_into("<8I",fixture,5,100,200,3,4,0,6,70,8)
    result=status(fixture)
    assert result["preset"]==2 and result["bypass"] and result["primed"]
    assert result["max_capture_callback_us"]==70 and result["callback_deadline_misses"]==8
    print(json.dumps({"status":"PASS","scope":"protocol-only; no device access","checks":7}))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--list",action="store_true",help="Read-only enumeration when owner chooses to access hardware")
    p.add_argument("--specimen",choices=[s["id"] for s in INDEX["specimens"]])
    p.add_argument("--serial",help="Exact FXnn- followed by 12 hexadecimal MAC-derived characters")
    g=p.add_mutually_exclusive_group()
    g.add_argument("--preset",type=int,choices=range(3))
    g.add_argument("--bypass",choices=["on","off"])
    g.add_argument("--reset",action="store_true")
    args=p.parse_args()
    if args.self_test:
        self_test();return
    if not args.list and (not args.specimen or not args.serial):
        p.error("--specimen and --serial are required for any open/control/status operation")
    import hid
    products={s["pid"]:s for s in INDEX["specimens"]}
    devices=[]
    for d in hid.enumerate(0x303A,0):
        spec=products.get(d["product_id"])
        if spec is None or d.get("usage_page")!=0xff00:
            continue
        if d.get("product_string") != f"{spec['id']} {spec['title']}":
            continue
        serial=d.get("serial_number") or ""
        if not re.fullmatch(spec["id"].replace("-","")+r"-[0-9A-F]{12}",serial):
            continue
        devices.append((spec,d))
    if args.list:
        print(json.dumps([{"specimen":s["id"],"product":d["product_string"],"serial":d["serial_number"]}
                          for s,d in devices],indent=2));return
    selected=[d for s,d in devices if s["id"]==args.specimen and d["serial_number"]==args.serial]
    if len(selected)!=1:
        raise SystemExit(f"Expected exactly one matching FX device; found {len(selected)}")
    device=hid.device()
    try:
        device.open_path(selected[0]["path"])
        command=None
        if args.preset is not None:command=report(1,args.preset)
        elif args.bypass is not None:command=report(2,int(args.bypass=="on"))
        elif args.reset:command=report(3,0)
        if command is not None:
            written=device.send_feature_report(command)
            if written!=len(command):raise RuntimeError(f"Incomplete HID feature report: {written}")
        if hasattr(device,"get_input_report"):
            data=device.get_input_report(2,41)
        else:
            data=device.read(41,2000)
        print(json.dumps(status(data),indent=2))
    finally:
        device.close()


if __name__=="__main__":
    main()
