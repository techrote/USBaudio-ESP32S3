'use strict';
// Independent bounded frame-set oracle; synthetic only, no device access.
const PINS={'semantics.cjs':'4ccfd427cb895c15389fce5ceed55d803fc52d3e',
 'paired-fixture.cjs':'73739d51ca5ca696a4e57ac3ea5d90a533446fff',
 'position-trust.cjs':'c33127fd8293a8fa99bdc33657ecccb0b88111ac'};
function need(ok,label){if(!ok)throw Error(label);}
function equal(a,b,label){need(JSON.stringify(a)===JSON.stringify(b),label);}
function selftest(semantic,fixture,trust){
 let state=0x20261201;
 function rand(n){state^=state<<13;state^=state>>>17;state^=state<<5;return (state>>>0)%n;}
 const ids=[['TTS-01-microvox','80C1',15375585996],['TTS-02-lpc-speak','80C2',15374352385],
 ['TTS-03-neurovox','80C3',15374292590],['TTS-04-polyglot','80C4',15375211324]];
 function input(i){const [specimen,pid,artifact]=ids[i%4];return fixture.fixture(specimen,
  {candidate:'749df2948312c275be0d911df18d62a3a3a61b3e',vid:'303A',pid,artifact},
  ()=>'a'.repeat(64)).normalized;}
 const masks=[[],['SILENT'],['DATA_DISCONTINUITY'],['TIMESTAMP_ERROR'],
  ['UNKNOWN_FUTURE_FLAG'],['SILENT','TIMESTAMP_ERROR'],['DATA_DISCONTINUITY','SILENT'],
  ['TIMESTAMP_ERROR','UNKNOWN_FUTURE_FLAG']];
 function oracle(rows){
  const runs=[],omitted=[],boundaries=[];let included=0,excluded=0,block=[],previousSegment=null;
  function flush(){
   if(!block.length)return;
   const set=new Set();let delivered=0,min=Infinity,max=-Infinity;
   for(const [,p] of block){delivered+=p.frames;
    for(let offset=0;offset<p.frames;offset++){const at=p.position+offset;
     set.add(at);min=Math.min(min,at);max=Math.max(max,at);}
   }
   runs.push({segment:block[0][1].segment,first_row:block[0][0],last_row:block.at(-1)[0],
    delivered_frames:delivered,within_run_unique_positions:set.size,
    within_run_repeated_positions:delivered-set.size,within_run_internal_gap_frames:max-min+1-set.size});
   block=[];
  }
  for(let i=0;i<rows.length;i++){const p=rows[i];
   if(previousSegment!==null&&p.segment!==previousSegment){flush();boundaries.push({row:i,reason:'declared-segment-change'});}
   previousSegment=p.segment;
   const timestamp=p.flags.includes('TIMESTAMP_ERROR');
   const unknown=p.flags.some(f=>f!=='SILENT'&&f!=='DATA_DISCONTINUITY'&&f!=='TIMESTAMP_ERROR');
   if(timestamp||unknown){flush();excluded+=p.frames;
    omitted.push({row:i,segment:p.segment,reported_position:p.position,frames:p.frames,flags:p.flags.slice(),
     reason:timestamp?'timestamp-error':'unclassified-flags'});
    boundaries.push({row:i,reason:'position-untrusted'});
   }else{included+=p.frames;block.push([i,p]);}
  }
  flush();return {runs,omitted,boundaries,included,excluded};
 }
 function verify(x,label){
  const before=JSON.stringify(x),o=oracle(x.packets),v=trust.analyzeTrusted(x,semantic);
  equal(v.runs,o.runs,label+' runs');equal(v.omitted_rows,o.omitted,label+' omitted');
  equal(v.boundaries,o.boundaries,label+' boundaries');equal(v.raw_arrival_positions,semantic.analyze(x).host_positions,label+' raw');
  need(v.included_position_frames===o.included&&v.excluded_position_frames===o.excluded&&
   v.delivered_frames===o.included+o.excluded&&v.physical==='HOLD',label+' counts/boundary');
  need(JSON.stringify(x)===before,label+' mutated input');return o;
 }
 let packets=0,runs=0,excluded=0;
 for(let i=0;i<512;i++){
  const x=input(i);let seg=0,t=0;
  const origin=i%2?Number.MAX_SAFE_INTEGER-128:0;
  const count=1+rand(64);x.packets=[];
  for(let j=0;j<count;j++){
   if(j&&rand(7)===0)seg+=1+rand(3);
   t+=rand(3);
   x.packets.push({t_us:t,segment:seg,position:origin+rand(64),frames:1+rand(12),flags:masks[rand(masks.length)].slice()});
  }
  const o=verify(x,'seed case '+i);packets+=count;runs+=o.runs.length;excluded+=o.omitted.length;
 }
 const cases=[
  ['no bridge over untrusted position',[[0,10,3,[]],[0,13,2,['TIMESTAMP_ERROR']],[0,15,4,[]]]],
  ['same coordinates in different segments',[[0,8,4,[]],[2,8,4,[]]]],
  ['untrusted at segment boundary',[[0,2,3,[]],[1,3,2,['UNKNOWN_FUTURE_FLAG']],[1,5,2,[]]]],
  ['late fill and nested interval',[[0,5,2,[]],[0,15,2,[]],[0,7,8,[]],[0,8,1,[]]]],
  ['maximum safe end',[[0,Number.MAX_SAFE_INTEGER-4,4,[]]]],
  ['silence plus discontinuity',[[0,0,3,['SILENT','DATA_DISCONTINUITY']],[0,8,2,[]]]]
 ];
 for(const [label,rows] of cases){const x=input(0);x.packets=rows.map(([segment,position,frames,flags],t_us)=>({segment,position,frames,flags,t_us}));verify(x,label);}
 const bad=[
  ['negative raw position',x=>x.packets[0].position=-1],
  ['unsafe raw position',x=>x.packets[0].position=Number.MAX_SAFE_INTEGER+1],
  ['unsafe end',x=>{x.packets[0].position=Number.MAX_SAFE_INTEGER;x.packets[0].frames=1;}],
  ['negative timestamp',x=>x.packets[0].t_us=-1],
  ['reversed segment',x=>{x.packets[0].segment=2;x.packets[1].segment=1;}],
  ['duplicate flags',x=>x.packets[0].flags=['SILENT','SILENT']],
  ['aggregate gap overflow',x=>{x.packets=[0,1].flatMap(segment=>[
    {t_us:segment*2,segment,position:0,frames:1,flags:[]},
    {t_us:segment*2+1,segment,position:Number.MAX_SAFE_INTEGER-1,frames:1,flags:[]}]);}]
 ];
 for(const [label,mutate] of bad){const x=input(0);mutate(x);let rejected=false;
  try{trust.analyzeTrusted(x,semantic);}catch(e){rejected=true;}need(rejected,label+' admitted');}
 return {result:'PASS',scope:'synthetic JavaScript core independent frame-set oracle; no native CLI, binding or physical claim',
  seed:'0x20261201',random_cases:512,explicit_cases:cases.length,negative_cases:bad.length,
  controls:512+cases.length+bad.length,random_packets:packets,random_trusted_runs:runs,random_untrusted_rows:excluded,
  dependencies:PINS,physical:'HOLD'};
}
module.exports={selftest,PINS};
if(require.main===module){
 try{const fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path');
  const mods=Object.keys(PINS).map(name=>{const file=path.join(__dirname,name),bytes=fs.readFileSync(file);
   need(crypto.createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex')===PINS[name],'dependency blob '+name);
   return require(file);});
  console.log(JSON.stringify(selftest(...mods),null,2));
 }catch(e){console.error('TEST FAILED: '+e.message);process.exitCode=1;}
}
