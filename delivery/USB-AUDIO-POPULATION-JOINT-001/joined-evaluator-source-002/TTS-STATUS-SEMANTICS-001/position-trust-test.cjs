'use strict';
// Portable synthetic core regression; no USB, files, or owner observations.
const semantic=require('./semantics.cjs');
const fixture=require('./paired-fixture.cjs');
const trust=require('./position-trust.cjs');
function check(ok,msg){if(!ok)throw Error(msg);}
const ids=[
 ['TTS-01-microvox','80C1',15375585996],['TTS-02-lpc-speak','80C2',15374352385],
 ['TTS-03-neurovox','80C3',15374292590],['TTS-04-polyglot','80C4',15375211324]
];
function selftest(){
 const results=[];
 for(const [specimen,pid,artifact] of ids){
  const id={candidate:'749df2948312c275be0d911df18d62a3a3a61b3e',vid:'303A',pid,artifact};
  // Deliberate hash placeholders: this is not byte-binding qualification.
  const mk=variant=>fixture.fixture(specimen,id,()=>'a'.repeat(64),variant).normalized;
  const pass=caseName=>results.push({specimen,case:caseName,result:'PASS'});
  for(const variant of ['baseline','wav-mismatch']){
    fixture.checkSemantic(semantic.analyze(mk(variant)));pass('semantic-'+variant);
  }
  let rejected=false;
  try{semantic.analyze(mk('invalid-status'));}catch(e){rejected=String(e).includes('duplicate field');}
  check(rejected,'duplicate STATUS field admitted');pass('semantic-invalid-status');
  let x=mk(),o=trust.analyzeTrusted(x,semantic);
  check(o.excluded_position_frames===4&&o.included_position_frames===44&&o.runs.length===2&&
    o.runs[0].within_run_unique_positions===35&&o.runs[0].within_run_repeated_positions===5&&
    o.runs[0].within_run_internal_gap_frames===0&&o.runs[1].within_run_unique_positions===4&&
    o.raw_arrival_positions.gap_frames===14&&o.physical==='HOLD','baseline trust view');
  pass('timestamp-error-excluded');
  x=mk();x.packets[1].flags=['UNKNOWN_FUTURE_FLAG'];o=trust.analyzeTrusted(x,semantic);
  check(o.excluded_position_frames===14&&o.runs.length===3&&o.omitted_rows[0].reason==='unclassified-flags','unknown flag');
  pass('unknown-flag-splits-run');
  x=mk();x.packets=x.packets.map(p=>({...p,flags:['TIMESTAMP_ERROR']}));o=trust.analyzeTrusted(x,semantic);
  check(o.excluded_position_frames===48&&o.runs.length===0&&o.omitted_rows.length===6,'all invalid');
  pass('all-invalid-no-trusted-runs');
  x=mk();x.packets[4].flags=['SILENT'];o=trust.analyzeTrusted(x,semantic);
  check(o.excluded_position_frames===0&&o.runs.length===2&&o.runs[1].within_run_internal_gap_frames===4&&
    o.runs[1].within_run_unique_positions===8,'valid gap');
  pass('silent-position-retained');
  x=mk();x.packets[0].position=-1;rejected=false;
  try{trust.analyzeTrusted(x,semantic);}catch(e){rejected=String(e).includes('packet position/length');}
  check(rejected,'malformed position admitted');pass('malformed-position-refused');
 }
 return {result:'PASS',scope:'synthetic JavaScript core with placeholder hashes; no CLI binding or physical USB',
   controls:results.length,physical:'HOLD',results};
}
module.exports={selftest};
if(require.main===module){try{console.log(JSON.stringify(selftest(),null,2));}
catch(e){console.error('TEST FAILED: '+e.message);process.exitCode=1;}}
