"""Independent Python/Decimal arithmetic against frozen CSVs, not target measurements."""
import csv,json,math
from pathlib import Path
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
root=Path(__file__).resolve().parents[1]/"rag-compute-001"
def rows(name):
    with (root/(name+".csv")).open() as f: return list(csv.DictReader(f))
def eq(x,y): assert math.isclose(float(x),float(y),rel_tol=1e-10,abs_tol=1e-8),(x,y)
def floor(v): return int(v.to_integral_value(rounding=ROUND_FLOOR))
def ceil(v): return int(v.to_integral_value(rounding=ROUND_CEILING))
def flag(x,b): assert (x=="true")==b,(x,b)
counts={}
for name in ("usb","voices","clocks","offload","nodes","radio","wires"):
    rs=rows(name); counts[name]=len(rs)
    for r in rs:
        v=lambda k:D(r[k])
        if name=="usb":
            frames=ceil(v("rate")*(1+v("ppm")/1000000)/1000)
            out=frames*v("outCh")*v("slot"); inn=frames*v("inCh")*v("slot")
            eq(v("packet_sample_frames"),frames);eq(v("out_packet_B"),out);eq(v("in_packet_B"),inn)
            nominal=v("rate")*(v("outCh")+v("inCh"))*v("slot")*8/1000000
            eq(v("nominal_pcm_Mbit_s"),nominal);flag(r["raw_bus"],nominal<=12)
            eq(v("fifo_words"),v("rx_words")+v("tx_words")+v("reserved_words"))
            flag(r["tinyusb018_fifo"],v("fifo_words")<=256)
            flag(r["screen_pass"],all(r[x]=="true" for x in ("endpoint_mps","endpoint_count","raw_bus","bus_time_screen","tinyusb018_fifo")))
        elif name=="voices":
            period=v("block")*1000000/v("rate");eq(v("deadlineUs"),period)
            cyc=max(D(0),(period*v("utilization")-v("fixedUs"))*240);eq(v("cycles"),cyc)
            eq(v("compute_voices"),floor(cyc/(v("block")*v("cyclesPerVoiceFrame")*v("cycleMultiplier"))))
            eq(v("delayBytes"),ceil(v("rate")*v("delayMs")/1000)*8)
            eq(v("blockBuffers"),v("block")*32)
            mem=max(0,floor((v("availableB")-v("delayBytes")-v("blockBuffers"))/v("voiceStateB")))
            eq(v("memory_voices"),mem);eq(v("capacity"),min(mem,v("compute_voices")))
        elif name=="clocks":
            if v("relativePpm")!=0: eq(v("analytic_open_loop_boundary_s"),v("depthFrames")/2/(abs(v("relativePpm"))*v("rate")/1000000))
            assert 0<=v("min_frames")<=v("max_frames")<=v("depthFrames")
        elif name=="offload":
            overhead=v("baseOverheadUs")+v("packUs")+(v("extraBytes")*1000000/v("serviceBps") if v("extraBytes") else 0)
            saving=v("localUs")-v("remoteUs");eq(v("totalOverheadUs"),overhead);eq(v("savingsPerJobUs"),saving)
            eq(v("single_remote_total_us"),overhead+v("remoteUs"))
            if saving>0: eq(v("minSequentialBatch"),floor(overhead/saving)+1)
            else: assert r["minSequentialBatch"]==""
        elif name=="nodes":
            eq(v("network_capacity_jobs_s"),v("serviceBps")/v("bytesPerJob"))
            eq(v("capacity_jobs_s"),min(v("network_capacity_jobs_s"),v("remote_capacity_jobs_s"),v("local_dispatch_capacity_jobs_s")))
            flag(r["admissible"],v("jobRate")<v("capacity_jobs_s"))
            eq(v("local_fraction_freed"),(v("localUs")-v("dispatchUs"))*v("jobRate")/1000000)
        elif name=="radio":
            eq(v("blocks"),sum(v(k) for k in ("delivered","capacityDrops","lostBlocks","lateBlocks")))
            eq(v("plc_fraction"),1-v("delivered")/v("blocks"))
            eq(v("pcm_Bps"),v("rate")*v("channels")*v("slot"))
        elif name=="wires":
            payload=v("block")*v("channels")*v("slot"); wire=payload+v("headerB")
            period=v("block")*1000000/v("rate")
            serial=(wire*10*1000000/v("clock") if r["transport"]=="UART8N1" else
                    v("setupUs")+wire*8*1000000/v("clock") if r["transport"]=="SPI" else payload*8*1000000/v("clock"))
            eq(v("periodUs"),period);eq(v("transferUs"),serial);eq(v("utilization"),serial/period)
            flag(r["serialization_fits"],serial<=period)
print(json.dumps(dict(status="PASS",evidence_class="HOST-REPRODUCED",rows=counts,total=sum(counts.values()),scope="Independent representative equations and conservation gates for every row; not independent stochastic replay or target timings."),indent=2))
