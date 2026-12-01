'use strict';
// Synthetic paired CLI regression; never opens a device or recorder.
const profiles={
  'TTS-01-microvox':'MICROVOX','TTS-02-lpc-speak':'LPC-SPEAK',
  'TTS-03-neurovox':'NEUROVOX','TTS-04-polyglot':'POLYGLOT'
};
const fields=('packets underflows stale_audio busy line_long stale_cmd stale_resp stale_tx tx_partial tx_block parse_err completion_fail audio_push_fail render_calls render_total_us render_over_1ms r100 r250 r500 r750 r1000 clips fifo_short cancel render_max_us cancel_app_max_packets id session generation active rate pitch stress voice heap_free heap_largest stack_synth stack_usb state_bytes').split(' ');
function check(ok,msg){if(!ok)throw Error(msg);}
function fixture(specimen,identity,sha,variant='baseline'){
  check(Object.hasOwn(profiles,specimen),'unknown specimen');
  check(['baseline','invalid-status','wav-mismatch'].includes(variant),'unknown fixture');
  function line(patch){
    const d=Object.assign(Object.fromEntries(fields.map(k=>[k,0])),{
      id:1,session:1,generation:1,rate:100,pitch:-1200,stress:100,voice:1,
      heap_free:500,heap_largest:300,stack_synth:300,stack_usb:200,state_bytes:100,
      engine:profiles[specimen]},patch);
    return 'OK id='+d.id+' STATUS '+Object.entries(d).filter(([k])=>k!=='id').map(([k,v])=>k+'='+v).join(' ');
  }
  const status=[
    {t_us:1,line:line({})},
    {t_us:3,line:line({id:2,packets:6,render_calls:2,r250:1,underflows:2,heap_largest:600,generation:2})},
    {t_us:4,line:line({id:3,session:2})}
  ];
  if(variant==='invalid-status')status[1].line+=' packets=6';
  const packets=[[0,0,10],[0,20,10],[0,10,10],[0,25,10],[1,100,4],[1,108,4]].map(([segment,position,frames],i)=>({
    t_us:10+Math.floor(i/2),segment,position,frames,
    flags:i===1?['DATA_DISCONTINUITY']:i===4?['TIMESTAMP_ERROR']:[]
  }));
  const jsonl=rows=>rows.map(x=>JSON.stringify(x)+'\n').join('');
  const cdc=jsonl([status[0],{t_us:2,line:'SYNTHETIC NON-STATUS'},...status.slice(1)]);
  const capture=jsonl(packets);
  return {cdc,capture,wavFrames:variant==='wav-mismatch'?47:48,
    normalized:{schema:1,specimen,candidate:identity.candidate,vid:identity.vid,pid:identity.pid,
      artifact:identity.artifact,transcript_sha256:sha(cdc),capture_log_sha256:sha(capture),status,packets}};
}
function checkSemantic(o){
  check(o.result==='SEMANTIC-REVIEW-ONLY'&&o.physical==='HOLD','semantic boundary');
  check(o.status_samples===3&&o.intervals.length===2&&o.intervals[0].generation_changed&&
    o.intervals[1].kind==='unjoined'&&o.intervals[1].session_changed,'session/generation transitions');
  check(o.initial.pitch===-1200,'signed pitch');
  check(o.findings.some(f=>f.counter==='underflows'&&f.delta===2)&&
    o.findings.some(f=>f.kind==='histogram_snapshot_mismatch')&&
    o.findings.some(f=>f.kind==='heap_snapshot_inconsistent'),'adverse STATUS evidence');
  const h=o.host_positions;
  check(h.frames===48&&h.rows===6&&h.segments===2&&h.gap_frames===14&&h.overlap_frames===15&&
    h.flags.length===2&&h.flags[0].row===1&&h.flags[0].flag==='DATA_DISCONTINUITY'&&
    h.flags[1].row===4&&h.flags[1].flag==='TIMESTAMP_ERROR','arrival-order and flags');
}
function checkBinding(o,n){
  check(o.result==='TRACE-BINDING-ONLY'&&o.physical==='HOLD','binding boundary');
  check(o.status_rows===3&&o.packet_rows===6&&o.wav_frames===n&&
    o.packet_sum_minus_wav_frames===48-n,'capture frame discrepancy');
  const c=o.coverage;
  check(c.segments===2&&c.delivered_frame_sum===48&&c.unique_position_frames===43&&
    c.repeated_position_frames===5&&c.final_internal_gap_frames===4&&c.arrival_forward_gap_events===2&&
    c.arrival_forward_gap_frames===14&&c.arrival_below_high_water_rows===2,'interval union');
}
function run(){
  const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
  const crypto=require('node:crypto'),cp=require('node:child_process');
  const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
  const python=process.env.PYTHON||(process.platform==='win32'?'python':'python3');
  const intake=path.join(__dirname,'..','TTS-CAPTURE-RECEIPT-001','validate.py');
  const binder=path.join(__dirname,'bind_receipt.py'),semantic=path.join(__dirname,'semantics.cjs');
  for(const [file,pin] of [[intake,'504aec4ce95e0042c8ac395eb108415a75f984c9'],
    [binder,'7630c0e4f74843d56e32638cb7a7caa8d730b770'],
    [semantic,'4ccfd427cb895c15389fce5ceed55d803fc52d3e']]){
    const bytes=fs.readFileSync(file);
    check(crypto.createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex')===pin,
      'dependency blob pin: '+path.basename(file));
  }
  function exec(exe,args,expected=0){
    const p=cp.spawnSync(exe,args,{encoding:'utf8',timeout:30000,maxBuffer:4*1024*1024,windowsHide:true});
    if(p.error)throw p.error;
    check(p.status===expected,'unexpected exit '+p.status+': '+p.stderr);
    if(expected){check(p.stderr.includes('REJECTED:'),'missing refusal diagnostic');return p.stderr;}
    return JSON.parse(p.stdout);
  }
  function wav(n){
    const b=Buffer.alloc(44+n*4);
    b.write('RIFF',0);b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);
    b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(2,22);
    b.writeUInt32LE(48000,24);b.writeUInt32LE(192000,28);
    b.writeUInt16LE(4,32);b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(n*4,40);
    return b;
  }
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'tts-synthetic-paired-')),results=[];
  try{
    for(const specimen of Object.keys(profiles)){
      const dir=path.join(root,specimen);fs.mkdirSync(dir);
      const rp=path.join(dir,'receipt.json'),np=path.join(dir,'normalized.json');
      function materialize(variant){
        const r=exec(python,[intake,'template',specimen]);
        Object.assign(r,{board_alias:'SYNTHETIC-NOT-HARDWARE',host_os:'SYNTHETIC',
          capture_api:'SYNTHETIC',endpoint_alias:'SYNTHETIC',observation:'OWNER-REPORTED-INCONCLUSIVE'});
        const f=fixture(specimen,r.identity,sha,variant);
        const files={'enumeration':'SYNTHETIC NO DEVICE\n','firmware-custody':'SYNTHETIC NO FIRMWARE\n',
          'cdc-transcript':f.cdc,'host-capture-log':f.capture,'capture-wav':wav(f.wavFrames)};
        for(const [role,bytes] of Object.entries(files)){
          const name=role+(role==='capture-wav'?'.wav':'.txt');
          fs.writeFileSync(path.join(dir,name),bytes);
          r.evidence[role]={file:name,sha256:sha(bytes)};
        }
        fs.writeFileSync(rp,JSON.stringify(r)+'\n');fs.writeFileSync(np,JSON.stringify(f.normalized)+'\n');
        return f;
      }
      const bind=(e=0)=>exec(python,[binder,rp,np],e),sem=(e=0)=>exec(process.execPath,[semantic,np],e);
      const f=materialize('baseline'),b=bind(),s=sem();
      checkBinding(b,48);checkSemantic(s);
      check(b.normalized_sha256===sha(fs.readFileSync(np))&&
        b.evidence_sha256['cdc-transcript']===s.source_hashes.transcript&&
        b.evidence_sha256['host-capture-log']===s.source_hashes.capture_log,'paired byte binding');
      results.push({specimen,case:'baseline',result:'PASS',normalized_sha256:b.normalized_sha256});
      f.normalized.packets.splice(2,1);fs.writeFileSync(np,JSON.stringify(f.normalized)+'\n');
      check(bind(2).includes('normalized packet rows differ'),'omitted packet refusal');
      results.push({specimen,case:'missing-normalized-packet',result:'REJECTED-AS-EXPECTED'});
      materialize('invalid-status');checkBinding(bind(),48);
      check(sem(2).includes('duplicate field'),'semantic refusal');
      results.push({specimen,case:'bound-but-invalid-status',result:'REJECTED-AS-EXPECTED'});
      materialize('wav-mismatch');checkBinding(bind(),47);checkSemantic(sem());
      results.push({specimen,case:'packet-wav-disagreement-retained',result:'PASS'});
    }
    return {result:'PASS',scope:'synthetic CLI regression only; no device or owner observation',
      node:process.version,controls:results.length,physical:'HOLD',results};
  }finally{fs.rmSync(root,{recursive:true,force:true});}
}
module.exports={fixture,checkSemantic,checkBinding,profiles};
if(require.main===module){
  try{console.log(JSON.stringify(run(),null,2));}
  catch(e){console.error('FIXTURE FAILED: '+e.message);process.exitCode=1;}
}
