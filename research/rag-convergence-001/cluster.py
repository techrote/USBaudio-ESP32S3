"""Hypothetical host-channel and aggregate service sensitivity. No physical capacity claims."""
import csv,itertools,sys
def sweep():
    for workers,reserve,control,interrupt,bytes_job,service,remote_us in itertools.product(
        range(1,5),(1,2,3),(0,1),(0,1),(64,512,4096),(100000,300000,800000),(500,3000)):
        # Two simultaneously open bulk pipes; persistent control or interrupt is a scenario,
        # not a claim about any ESP-IDF release's actual lifetime policy.
        channels=reserve+workers*(2+control+interrupt)
        link=service/bytes_job
        compute=workers*.8e6/remote_us
        yield dict(workers=workers,reserved_channels=reserve,control_per_worker=control,
            interrupt_per_worker=interrupt,open_channel_demand=channels,channel_screen=channels<=8,
            request_plus_response_B=bytes_job,assumed_shared_Bps=service,assumed_remote_us=remote_us,
            link_jobs_s=link,worker_jobs_s=compute,conditional_jobs_s=min(link,compute) if channels<=8 else None,
            single_job_serial_plus_compute_us=bytes_job*1e6/service+remote_us,
            physical="NOT-RUN")
if __name__=="__main__":
    rows=list(sweep()); assert len(rows)==864
    assert all((r["conditional_jobs_s"] is None)==(not r["channel_screen"]) for r in rows)
    with open(sys.argv[1],"w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print("864 hypothesis rows; no physical USB rate or admission claim")
