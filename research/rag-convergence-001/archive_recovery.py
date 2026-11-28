"""Read-only pinned archive identity and CRC verification; no new physical observations."""
import hashlib,json,sys,zipfile
from collections import Counter
from pathlib import Path
E=Path(sys.argv[1])
names=["baseline","supplement","metal-fan","sdr","metal-fast"]
report=[]
for name in names:
    receipt=json.loads((E/(name+"-archive-receipt.json")).read_text(encoding="utf-8"))
    f=E/(receipt.get("archive") or receipt["file"])
    data=f.read_bytes()
    assert len(data)==receipt["bytes"] and hashlib.sha256(data).hexdigest()==receipt["sha256"],f.name
    with zipfile.ZipFile(f) as z:
        infos=z.infolist()
        assert len({i.filename for i in infos})==len(infos)
        assert z.testzip() is None
        statuses=Counter(); schemas=Counter(); counts=Counter(); invalid=0
        for i in infos:
            if i.filename.endswith("/results.json"):
                try: j=json.loads(z.read(i))
                except (UnicodeError,json.JSONDecodeError): invalid+=1; continue
                statuses[str(j.get("status","MISSING"))]+=1
                schemas[str(j.get("schema","MISSING"))]+=1
                for run in j.get("runs",[]) if isinstance(j.get("runs"),list) else []:
                    if isinstance(run,dict): counts[str(run.get("status","MISSING"))]+=1
        report.append(dict(archive=f.name,bytes=len(data),sha256=receipt["sha256"],members=len(infos),
                           file_members=sum(not i.is_dir() for i in infos),uncompressed_bytes=sum(i.file_size for i in infos),
                           zip_crc="PASS",result_statuses=dict(statuses),result_schemas=dict(schemas),run_statuses=dict(counts),
                           invalid_json=invalid,member_types=dict(Counter(Path(i.filename).suffix.lower() or "<none>" for i in infos if not i.is_dir()))))
print(json.dumps(dict(source_revision="771064d419c4391f8252a31107606f4a801e8186",
    evidence_class="HOST-REPRODUCED",scope="Archive receipt/CRC and terminal-status inventory only. No kernel sample replay, RTT reconstruction, SDR demodulation or physical reproduction claimed.",archives=report),indent=2))
