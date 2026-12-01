'use strict';
// Supplemental position-confidence view. Does not replace raw interval coverage.
const KNOWN=new Set(['DATA_DISCONTINUITY','SILENT','TIMESTAMP_ERROR']);
function check(ok,msg){if(!ok)throw Error(msg);}
function add(a,b){const x=a+b;check(Number.isSafeInteger(x),'position aggregate overflow');return x;}
function analyzeTrusted(input,semantic){
  const raw=semantic.analyze(input); // complete existing normalized-input validation
  let active=null, previousSegment=null, delivered=0, excluded=0;
  const runs=[], omitted=[], boundaries=[];
  function finish(){
    if(!active)return;
    const intervals=active.intervals.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
    let end=null,unique=0,gap=0;
    for(const [start,stop] of intervals){
      if(end===null||start>end){
        if(end!==null)gap=add(gap,start-end);
        unique=add(unique,stop-start);
      }else unique=add(unique,Math.max(0,stop-end));
      end=end===null?stop:Math.max(end,stop);
    }
    runs.push({segment:active.segment,first_row:active.first,last_row:active.last,
      delivered_frames:active.delivered,within_run_unique_positions:unique,
      within_run_repeated_positions:active.delivered-unique,within_run_internal_gap_frames:gap});
    active=null;
  }
  for(const [row,p] of input.packets.entries()){
    delivered=add(delivered,p.frames);
    if(previousSegment!==null&&p.segment!==previousSegment){
      finish();boundaries.push({row,reason:'declared-segment-change'});
    }
    previousSegment=p.segment;
    const unknown=p.flags.filter(f=>!KNOWN.has(f));
    if(p.flags.includes('TIMESTAMP_ERROR')||unknown.length){
      finish();excluded=add(excluded,p.frames);
      omitted.push({row,segment:p.segment,reported_position:p.position,frames:p.frames,
        flags:p.flags.slice(),reason:p.flags.includes('TIMESTAMP_ERROR')?'timestamp-error':'unclassified-flags'});
      boundaries.push({row,reason:'position-untrusted'});
      continue;
    }
    if(!active)active={segment:p.segment,first:row,last:row,delivered:0,intervals:[]};
    active.last=row;active.delivered=add(active.delivered,p.frames);
    active.intervals.push([p.position,p.position+p.frames]);
  }
  finish();
  return {result:'POSITION-CONFIDENCE-REVIEW-ONLY',physical:'HOLD',
    specimen:raw.specimen,source_hashes:raw.source_hashes,
    delivered_frames:delivered,excluded_position_frames:excluded,
    included_position_frames:delivered-excluded,omitted_rows:omitted,
    boundaries,runs,raw_arrival_positions:raw.host_positions,
    limitations:'Submitted observations only. Runs are not joined across invalid flags or declared segments; do not sum run unions as global unique positions or infer missing frames across boundaries. DATA_DISCONTINUITY remains adverse evidence. No provenance, capture completeness, clock or physical continuity claim.'};
}
module.exports={analyzeTrusted};
if(require.main===module){
  try{
    const fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path');
    const pin='4ccfd427cb895c15389fce5ceed55d803fc52d3e';
    const file=path.join(__dirname,'semantics.cjs'),bytes=fs.readFileSync(file);
    check(crypto.createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex')===pin,
      'semantic implementation pin');
    check(process.argv.length===3,'usage: node position-trust.cjs normalized.json');
    const arg=process.argv[2];check(fs.statSync(arg).size<=32*1024*1024,'input exceeds 32 MiB');
    const input=JSON.parse(fs.readFileSync(arg,'utf8'));
    console.log(JSON.stringify(analyzeTrusted(input,require(file)),null,2));
  }catch(e){console.error('REJECTED: '+e.message);process.exitCode=2;}
}
