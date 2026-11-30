#!/usr/bin/env python3
"""Compile and upload a POLYGLOT PGP1 profile over an already-enumerated CDC port.
Never flashes firmware. Profile replacement is transactional on the device."""
import argparse,binascii,pathlib,re,sys,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from compile_profile import compile_profile,load
try: import serial
except ImportError: raise SystemExit("pyserial required")
ID=re.compile(r"\bid=(\d+)\b")
def issue(s,line,timeout):
 s.write((line+"\n").encode("ascii"));s.flush();deadline=time.monotonic()+timeout;admit=None
 while time.monotonic()<deadline:
  raw=s.readline()
  if not raw: continue
  text=raw.decode("ascii","replace").rstrip();print(text)
  m=ID.search(text);rid=int(m.group(1)) if m else None
  if text.startswith("ACK ") and " ADMITTED" in text: admit=rid;continue
  if text.startswith(("OK ","ERR ")) and ((admit is None) or rid==admit): return text.startswith("OK ")
 raise TimeoutError(line)
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--port",required=True);ap.add_argument("--baud",type=int,default=115200);ap.add_argument("--timeout",type=float,default=2);ap.add_argument("profile",type=pathlib.Path);a=ap.parse_args()
 data=compile_profile(load(a.profile));chunks=[data[i:i+160] for i in range(0,len(data),160)]
 with serial.Serial(a.port,a.baud,timeout=min(a.timeout,.2),write_timeout=a.timeout) as s:
  if not issue(s,"PGSTATUS",a.timeout):return 1
  if not issue(s,f"PGBEGIN {len(data)}",a.timeout):return 1
  try:
   for chunk in chunks:
    if not issue(s,"PGDATA "+binascii.hexlify(chunk).decode("ascii"),a.timeout):return 1
   if not issue(s,"PGCOMMIT",a.timeout):return 1
   if not issue(s,"PGSTATUS",a.timeout):return 1
  except BaseException:
   try: issue(s,"PGABORT",a.timeout)
   except BaseException: pass
   raise
 print(f"PASS profile_bytes={len(data)} chunks={len(chunks)}");return 0
if __name__=="__main__":raise SystemExit(main())
