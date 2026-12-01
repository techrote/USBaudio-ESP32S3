#!/usr/bin/env node
'use strict';
// Offline witness only; no USB or device access.
const CANDIDATE="749df2948312c275be0d911df18d62a3a3a61b3e";
const ENGINES={"TTS-01-microvox":["MICROVOX","80C1",15375585996],"TTS-02-lpc-speak":["LPC-SPEAK","80C2",15374352385],"TTS-03-neurovox":["NEUROVOX","80C3",15374292590],"TTS-04-polyglot":["POLYGLOT","80C4",15375211324]};
const COUNTERS=["packets","underflows","stale_audio","busy","line_long","stale_cmd","stale_resp","stale_tx","tx_partial","tx_block","parse_err","completion_fail","audio_push_fail","render_calls","render_total_us","render_over_1ms","r100","r250","r500","r750","r1000","clips","fifo_short","cancel"];
const MAXIMA=["render_max_us","cancel_app_max_packets"];
const OTHER=["id","session","generation","active","rate","pitch","stress","voice","heap_free","heap_largest","stack_synth","stack_usb","state_bytes"];
const ADVERSE=["underflows","stale_audio","busy","line_long","stale_cmd","stale_resp","stale_tx","tx_partial","tx_block","parse_err","completion_fail","audio_push_fail","render_over_1ms","clips","fifo_short","cancel"];
function ensure(ok,msg){if(!ok)throw new Error(msg);}

function uint(s){ensure(/^(0|[1-9][0-9]{0,9})$/.test(s)&&Number(s)<=4294967295,"invalid uint32 "+s);return Number(s);}

function parseStatus(line,engine){
 ensure(typeof line==="string"&&line.length<=4096,"status line bound");
 const tokens=line.trim().split(/\s+/);
 ensure(tokens[0]==="OK"&&tokens[2]==="STATUS","not a complete STATUS response");
 const vals=Object.create(null);
 for(const t of [tokens[1],...tokens.slice(3)]){
   const m=/^([a-z][a-z0-9_]*)=([^\s=]+)$/.exec(t);
   ensure(m&&!Object.hasOwn(vals,m[1]),"invalid or duplicate field");
   vals[m[1]]=m[2];
 }
 const keys=[...COUNTERS,...MAXIMA,...OTHER,"engine"];
 ensure(Object.keys(vals).length===keys.length&&keys.every(k=>Object.hasOwn(vals,k)),"missing or unknown STATUS field");
 ensure(vals.engine===engine,"engine mismatch");
 for(const k of keys.filter(k=>k!=="engine"&&k!=="pitch"))vals[k]=uint(vals[k]);
 ensure(/^-?(0|[1-9][0-9]{0,3})$/.test(vals.pitch),"invalid pitch");
 vals.pitch=Number(vals.pitch);
 ensure(vals.active<=1&&vals.rate>=50&&vals.rate<=200&&vals.pitch>=-1200&&vals.pitch<=1200&&vals.stress>=50&&vals.stress<=200&&vals.voice<=3&&vals.state_bytes>0,"control/state out of range");
 return vals;
}

function analyze(input){
 ensure(input&&input.schema===1&&input.candidate===CANDIDATE,"wrong schema/candidate");
 const row=ENGINES[input.specimen];
 ensure(Object.hasOwn(ENGINES,input.specimen)&&input.vid==="303A"&&input.pid===row[1]&&input.artifact===row[2],"wrong specimen identity");
 ensure(typeof input.transcript_sha256==="string"&&/^[a-f0-9]{64}$/.test(input.transcript_sha256)&&typeof input.capture_log_sha256==="string"&&/^[a-f0-9]{64}$/.test(input.capture_log_sha256),"missing source hash");
 ensure(Array.isArray(input.status)&&input.status.length>=2&&input.status.length<=100000,"STATUS sample count");
 let prev=null, time=-1, intervals=[], findings=[], resource={heap_free:null,heap_largest:null,stack_synth:null,stack_usb:null};
 for(let i=0;i<input.status.length;i++){
   const entry=input.status[i];
   ensure(Number.isSafeInteger(entry.t_us)&&entry.t_us>=0&&entry.t_us>time,"nonmonotonic STATUS time");
   time=entry.t_us;
   const s=parseStatus(entry.line,row[0]);
   for(const k of Object.keys(resource))resource[k]=resource[k]===null?s[k]:Math.min(resource[k],s[k]);
   if(s.heap_largest>s.heap_free)findings.push({sample:i,kind:"heap_snapshot_inconsistent"});
   const bin=["r100","r250","r500","r750","r1000","render_over_1ms"].reduce((n,k)=>n+s[k],0);
   if(bin!==s.render_calls)findings.push({sample:i,kind:"histogram_snapshot_mismatch",calls:s.render_calls,bins:bin});
   if(prev){
     const decreased=[...COUNTERS,...MAXIMA].filter(k=>s[k]<prev[k]);
     if(s.session!==prev.session||decreased.length){
       intervals.push({to:i,kind:"unjoined",session_changed:s.session!==prev.session,decreased});
     }else{
       const delta=Object.fromEntries(COUNTERS.map(k=>[k,s[k]-prev[k]]));
       intervals.push({to:i,kind:"same_session_delta",generation_changed:s.generation!==prev.generation,delta});
       for(const k of ADVERSE)if(delta[k])findings.push({sample:i,kind:"counter_increase",counter:k,delta:delta[k]});
     }
   }
   prev=s;
 }
 ensure(Array.isArray(input.packets)&&input.packets.length>0&&input.packets.length<=1000000,"packet row count");
 let end=null, pt=-1, frames=0, gaps=0, overlaps=0, flags=[], segments=0, oldSegment=null;
 for(let i=0;i<input.packets.length;i++){
   const p=input.packets[i];
   ensure(Number.isSafeInteger(p.t_us)&&p.t_us>=0&&p.t_us>=pt,"packet time regression");
   ensure(Number.isSafeInteger(p.segment)&&p.segment>=0&&(oldSegment===null||p.segment>=oldSegment),"packet segment regression");
   ensure(Number.isSafeInteger(p.position)&&p.position>=0&&Number.isSafeInteger(p.frames)&&p.frames>0&&p.frames<=480000&&Number.isSafeInteger(p.position+p.frames),"packet position/length");
   ensure(Array.isArray(p.flags)&&p.flags.length<=16&&p.flags.every(f=>typeof f==="string"&&/^[A-Z][A-Z0-9_]{0,39}$/.test(f))&&new Set(p.flags).size===p.flags.length,"invalid packet flags");
   if(p.segment!==oldSegment){segments++;end=null;}
   if(end!==null&&p.position>end)gaps+=p.position-end;
   if(end!==null&&p.position<end)overlaps+=Math.min(end-p.position,p.frames);
   end=end===null?p.position+p.frames:Math.max(end,p.position+p.frames);
   for(const flag of p.flags)flags.push({row:i,flag});
   frames+=p.frames;ensure(Number.isSafeInteger(frames)&&Number.isSafeInteger(gaps)&&Number.isSafeInteger(overlaps),"packet aggregate overflow");
   pt=p.t_us;oldSegment=p.segment;
 }
 return {result:"SEMANTIC-REVIEW-ONLY",candidate:CANDIDATE,specimen:input.specimen,artifact:input.artifact,source_hashes:{transcript:input.transcript_sha256,capture_log:input.capture_log_sha256},status_samples:input.status.length,initial:parseStatus(input.status[0].line,row[0]),intervals,resource_minima:resource,findings,host_positions:{rows:input.packets.length,segments,frames,gap_frames:gaps,overlap_frames:overlaps,flags},physical:"HOLD",limitations:"Normalized submitted observations; hashes are references, not verified custody. STATUS fields are non-atomic snapshots; decreases may be wrap/reset. Position gaps/flags are host-reported, not USB-wire proof. No latency, timing, intelligibility, continuity or physical acceptance asserted."};
}

function selftest(){
 let count=0;
 function check(ok,msg){ensure(ok,msg);count++;}
 function rejects(f){try{f();}catch(e){count++;return;}throw new Error("negative fixture admitted");}
 function fixture(specimen="TTS-01-microvox"){
   const row=ENGINES[specimen];
   function line(patch={}){
     const d={...Object.fromEntries([...COUNTERS,...MAXIMA,...OTHER].map(k=>[k,0])),id:1,session:1,generation:1,rate:100,stress:100,voice:1,state_bytes:100,heap_free:500,heap_largest:300,stack_synth:300,stack_usb:200,engine:row[0],...patch};
     return "OK id="+d.id+" STATUS "+Object.entries(d).filter(([k])=>k!=="id").map(([k,v])=>k+"="+v).join(" ");
   }
   return {schema:1,candidate:CANDIDATE,specimen,vid:"303A",pid:row[1],artifact:row[2],transcript_sha256:"a".repeat(64),capture_log_sha256:"b".repeat(64),status:[{t_us:1,line:line()},{t_us:2,line:line({id:2,packets:2,render_calls:2,r250:2})}],packets:[{t_us:1,segment:0,position:0,frames:48,flags:[]},{t_us:2,segment:0,position:48,frames:48,flags:[]}]};
 }
 for(const s of Object.keys(ENGINES)){const a=analyze(fixture(s));check(a.host_positions.gap_frames===0&&a.intervals[0].delta.packets===2&&a.physical==="HOLD","valid profile");}
 let x=fixture();x.status[1].line=x.status[1].line.replace("underflows=0","underflows=2").replace("r250=2","r250=1").replace("heap_largest=300","heap_largest=600");x.packets[1].position=50;x.packets[1].flags=["DATA_DISCONTINUITY"];let a=analyze(x);check(a.findings.some(f=>f.counter==="underflows"&&f.delta===2)&&a.findings.some(f=>f.kind==="histogram_snapshot_mismatch")&&a.findings.some(f=>f.kind==="heap_snapshot_inconsistent")&&a.host_positions.gap_frames===2&&a.host_positions.flags.length===1,"adverse retained");
 x=fixture();x.status[1].line=x.status[1].line.replace("session=1","session=2");x.packets[1].segment=1;x.packets[1].position=0;a=analyze(x);check(a.intervals[0].kind==="unjoined"&&a.host_positions.segments===2&&a.host_positions.overlap_frames===0,"unjoined session");
 x=fixture();x.status[0].line=x.status[0].line.replace("packets=0","packets=4294967295");x.packets[1].position=46;a=analyze(x);check(a.intervals[0].decreased.includes("packets")&&a.host_positions.overlap_frames===2,"counter wrap/overlap");
 x=fixture();x.status[1].line=x.status[1].line.replace("generation=1","generation=2").replace("pitch=0","pitch=-1200");check(analyze(x).intervals[0].generation_changed,"generation and signed pitch");
 for(const mutate of [
 z=>z.candidate="bad",z=>z.pid="80B1",z=>z.artifact=1,z=>z.specimen="toString",z=>z.transcript_sha256="bad",z=>z.status.pop(),z=>z.status[1].t_us=1,z=>z.status[1].line+=" packets=0",z=>z.status[1].line=z.status[1].line.replace("engine=MICROVOX","engine=POLYGLOT"),z=>z.status[1].line=z.status[1].line.replace(" packets=2",""),z=>z.status[1].line=z.status[1].line.replace("packets=2","packets=4294967296"),z=>z.status[1].line=z.status[1].line.replace("pitch=0","pitch=-1201"),z=>z.status[1].line=z.status[1].line.replace("active=0","active=2"),z=>z.status[1].line=z.status[1].line.replace("OK","ERR"),z=>z.status[1].line+=" unknown=1",z=>z.packets[1].t_us=0,z=>z.packets[1].frames=0,z=>z.packets[1].position=-1,z=>z.packets[1].flags=["X","X"],z=>z.packets[1].flags=["bad flag"],z=>{z.packets[0].segment=1;z.packets[1].segment=0;},z=>z.packets[1].position=Number.MAX_SAFE_INTEGER,z=>z.packets=[]
 ]){x=fixture();mutate(x);rejects(()=>analyze(x));}
 return {controls:count,result:"PASS",scope:"synthetic normalized inputs; executed JavaScript core, no physical USB"};
}

if (typeof module !== 'undefined') module.exports={parseStatus,analyze,selftest};
if (typeof module !== 'undefined' && module===require.main) {
  try {
    const args=process.argv.slice(2);
    let output;
    if(args.length===1&&args[0]==='selftest') output=selftest();
    else {
      if(args.length!==1) throw new Error('usage: node semantics.cjs selftest | normalized.json');
      const fs=require('node:fs');
      if(fs.statSync(args[0]).size>128*1024*1024) throw new Error('normalized input exceeds 128 MiB');
      output=analyze(JSON.parse(fs.readFileSync(args[0],'utf8')));
    }
    console.log(JSON.stringify(output,null,2));
  }catch(e){console.error('REJECTED: '+e.message);process.exitCode=2;}
}
