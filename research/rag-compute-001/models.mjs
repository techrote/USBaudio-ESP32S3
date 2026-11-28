function assert(c,m){if(!c)throw Error(m)}

function packetFrames(rate,ms=1,ppm=100){return Math.ceil(rate*ms/1000*(1+ppm/1e6))}

function cadence(rate,n){return Array.from({length:n},(_,i)=>Math.floor((i+1)*rate/1000)-Math.floor(i*rate/1000))}

function isoUs(bytes,input){if(!bytes)return 0;return ((input?7268:6265)+1000+Math.floor(8354*(31+10*Math.floor(7*8*bytes/6))/1000))/1000}

function usb({rate,outCh,inCh,slot,ppm=100,feedback=true,feedbackBytes=4,dma=false,extraIn=[],extraOut=[],extraPeriodicUs=0}){
 const n=packetFrames(rate,1,ppm),out=n*outCh*slot,inn=n*inCh*slot,fb=outCh&&feedback?feedbackBytes:0;
 const epIn=[64,...(inn?[inn]:[]),...(fb?[fb]:[]),...extraIn],epOut=[64,...(out?[out]:[]),...extraOut],nIn=epIn.length,nOut=epOut.length;
 const rxWords=14+2*(Math.ceil(Math.max(...epOut)/4)+1)+14,txWords=epIn.reduce((a,x)=>a+Math.ceil(x/4),0),reservedWords=dma?14:0,words=rxWords+txWords+reservedWords;
 const bus=isoUs(out,false)+isoUs(inn,true)+isoUs(fb,true)+extraPeriodicUs;
 const nominalMbit=rate*(outCh+inCh)*slot*8/1e6;
 const gates={endpoint_mps:Math.max(out,inn)<=1023,endpoint_count:nIn<=5&&nOut<=6,raw_bus:nominalMbit<=12,bus_time_screen:bus<=900,tinyusb018_fifo:words<=256};
 return {rate,outCh,inCh,slot,ppm,feedback:!!fb,dma,extraIn:extraIn.length,extraOut:extraOut.length,packet_sample_frames:n,out_packet_B:out,in_packet_B:inn,nominal_pcm_Mbit_s:nominalMbit,periodic_bus_us:bus,rx_words:rxWords,tx_words:txWords,reserved_words:reservedWords,fifo_words:words,in_endpoints_including_ep0:nIn,out_endpoints_including_ep0:nOut,...gates,screen_pass:Object.values(gates).every(Boolean)};
}

function voiceBudget({rate,block,cyclesPerVoiceFrame,cycleMultiplier,fixedUs,utilization,voiceStateB,availableB,delayMs,channels=2,cpuMHz=240}){
 let deadlineUs=block*1e6/rate,cycles=Math.max(0,(deadlineUs*utilization-fixedUs)*cpuMHz),compute=Math.floor(cycles/(block*cyclesPerVoiceFrame*cycleMultiplier)),delayBytes=Math.ceil(rate*delayMs/1000)*channels*4,blockBuffers=block*channels*4*4,mem=Math.max(0,Math.floor((availableB-delayBytes-blockBuffers)/voiceStateB));return {rate,block,cyclesPerVoiceFrame,cycleMultiplier,fixedUs,utilization,voiceStateB,availableB,delayMs,deadlineUs,cycles,compute_voices:compute,delayBytes,blockBuffers,memory_voices:mem,capacity:Math.min(compute,mem)}}

function drift({rate,relativePpm,depthFrames,seconds,mode,quantum=1/16384,dtMs=1}){
 let target=depthFrames/2,occupancy=target,min=target,max=target,overflow=0,underflow=0,firstFault=null,integral=0,correction=0,base=rate*dtMs/1000,mismatch=base*relativePpm/1e6;
 for(let i=0;i<seconds*1000/dtMs;i++){
   let err=occupancy-target; if(mode==="occupancy-feedback"){integral=Math.max(-.02,Math.min(.02,integral+err*0.00000015));correction=Math.max(-.05,Math.min(.05,err*.0008+integral));correction=Math.round(correction/quantum)*quantum}
   else if(mode==="ideal-resample")correction=mismatch;else correction=0;
   occupancy+=mismatch-correction;if(occupancy<0){underflow-=occupancy;occupancy=0;firstFault??=(i+1)*dtMs/1000}if(occupancy>depthFrames){overflow+=occupancy-depthFrames;occupancy=depthFrames;firstFault??=(i+1)*dtMs/1000}min=Math.min(min,occupancy);max=Math.max(max,occupancy);
 }
 return {rate,relativePpm,depthFrames,seconds,mode,firstFault_s:firstFault,underflow_frames:underflow,overflow_frames:overflow,min_frames:min,max_frames:max,end_frames:occupancy,correction_frames_per_ms:correction,analytic_open_loop_boundary_s:relativePpm?target/(Math.abs(relativePpm)*rate/1e6):null};
}

function breakEven({localUs,remoteUs,baseOverheadUs,extraBytes=0,serviceBps=null,packUs=0}){
 const overhead=baseOverheadUs+packUs+(extraBytes?extraBytes*1e6/serviceBps:0),saving=localUs-remoteUs;return {localUs,remoteUs,baseOverheadUs,extraBytes,serviceBps,packUs,totalOverheadUs:overhead,savingsPerJobUs:saving,minSequentialBatch:saving>0?Math.floor(overhead/saving)+1:null,single_remote_total_us:overhead+remoteUs};
}

function expansion({nodes,localUs,remoteUs,bytesPerJob,serviceBps,dispatchUs,localBudget=.5,remoteBudget=.8,jobRate}){
 let netRate=serviceBps/bytesPerJob,remoteRate=nodes*remoteBudget*1e6/remoteUs,localRate=localBudget*1e6/dispatchUs,capacity=Math.min(netRate,remoteRate,localRate),rho=jobRate/netRate,queueMeanUs=rho<1?rho*(bytesPerJob*1e6/serviceBps)/(2*(1-rho)):null;return {nodes,localUs,remoteUs,bytesPerJob,serviceBps,dispatchUs,jobRate,network_capacity_jobs_s:netRate,remote_capacity_jobs_s:remoteRate,local_dispatch_capacity_jobs_s:localRate,capacity_jobs_s:capacity,admissible:jobRate<capacity,local_fraction_freed:(localUs-dispatchUs)*jobRate/1e6,network_rho:rho,md1_network_mean_queue_us:queueMeanUs};
}

function random(seed){let x=seed>>>0;return ()=>{x=(Math.imul(1664525,x)+1013904223)>>>0;return x/4294967296}}

function wireless({rate,channels,slot,block,maxPacketB,headerB,serviceBps,delayMs,jitterMs,tailProb,tailMs,lossGood,lossBad,burstEnter,burstExit,bufferBlocks,blocks=15000,seed=23063}){
 const rng=random(seed),period=block*1000/rate,payload=block*channels*slot,fragment=Math.ceil(payload/(maxPacketB-headerB)),wire=payload+headerB*fragment;
 let serverFree=0,bad=false,delivered=0,lostBlocks=0,lateBlocks=0,capacityDrops=0,totalPackets=0,lossPackets=0,peakWait=0,run=0,maxConsecutivePLC=0;
 const deadline=period*bufferBlocks;
 for(let i=0;i<blocks;i++){
  let generated=i*period,finish=generated,lost=false;
  // Bounded sender queue by age; drop entire block rather than grow indefinitely.
  if(serverFree-generated>deadline){capacityDrops++;run++;maxConsecutivePLC=Math.max(maxConsecutivePLC,run);continue}
  peakWait=Math.max(peakWait,Math.max(0,serverFree-generated));
  for(let j=0;j<fragment;j++){
    let data=Math.min(maxPacketB-headerB,payload-j*(maxPacketB-headerB));serverFree=Math.max(serverFree,generated)+(data+headerB)*1000/serviceBps;
    bad=bad?rng()>=burstExit:rng()<burstEnter;
    let drop=rng()<(bad?lossBad:lossGood),lag=delayMs+rng()*jitterMs+(rng()<tailProb?tailMs:0);
    totalPackets++;if(drop){lossPackets++;lost=true}finish=Math.max(finish,serverFree+lag);
  }
  if(lost){lostBlocks++;run++}else if(finish>generated+deadline){lateBlocks++;run++}else{delivered++;run=0}
  maxConsecutivePLC=Math.max(maxConsecutivePLC,run);
 }
 return {rate,channels,slot,block,maxPacketB,headerB,serviceBps,delayMs,jitterMs,tailProb,tailMs,lossGood,lossBad,burstEnter,burstExit,bufferBlocks,blocks,seed,fragments:fragment,application_offered_Bps:wire*1000/period,pcm_Bps:payload*1000/period,buffer_ms:deadline,pcm_buffer_bytes:bufferBlocks*payload,delivered,capacityDrops,lostBlocks,lateBlocks,plc_fraction:1-delivered/blocks,packet_loss_fraction:totalPackets?lossPackets/totalPackets:null,peak_sender_wait_ms:peakWait,maxConsecutivePLC};
}

function wired({rate,channels,slot,block,headerB,transport,clock,setupUs=0}){let payload=block*channels*slot,wire=payload+headerB,periodUs=block*1e6/rate;let transferUs=transport==="UART8N1"?wire*10*1e6/clock:transport==="SPI"?setupUs+wire*8*1e6/clock:transport==="I2S"?block*channels*slot*8*1e6/clock:null;return {rate,channels,slot,block,headerB,transport,clock,setupUs,periodUs,transferUs,utilization:transferUs/periodUs,serialization_fits:transferUs<=periodUs}}

function tests(){let n=0;function ck(x,m){assert(x,m);n++}
 ck(cadence(44100,10).join()==="44,44,44,44,44,44,44,44,44,45","44.1 cadence");
 ck(cadence(44100,1000).reduce((a,b)=>a+b,0)===44100,"cadence total");
 ck(packetFrames(48000)===49,"clock margin");
 const p=(slot,rate=48000,outCh=2,inCh=2,dma=false)=>usb({rate,outCh,inCh,slot,dma});
 ck(p(2).fifo_words===194&&p(2).screen_pass,"PCM16 stereo");
 ck(p(3).fifo_words===269&&!p(3).tinyusb018_fifo&&p(3).bus_time_screen,"packed24 FIFO fail");
 ck(p(3,44100).fifo_words===251&&p(3,44100).screen_pass,"44.1 packed24 narrow pass");
 ck(!p(3,44100,2,2,true).tinyusb018_fifo,"DMA reserve");
 ck(!p(4,48000,4,4).raw_bus,"impossible PCM payload");
 ck(!p(3,48000,8,0).endpoint_mps,"MPS");
 ck(!usb({rate:48000,outCh:2,inCh:2,slot:2,extraIn:[8,8,8]}).endpoint_count,"IN count");
 ck(!usb({rate:48000,outCh:2,inCh:2,slot:2,extraOut:[64,64,64,64,64]}).endpoint_count,"OUT count");
 ck(breakEven({localUs:1916,remoteUs:1741,baseOverheadUs:4980}).minSequentialBatch===29,"strict batch");
 ck(breakEven({localUs:1,remoteUs:2,baseOverheadUs:0}).minSequentialBatch===null,"no speedup");
 ck(breakEven({localUs:2,remoteUs:1,baseOverheadUs:2}).minSequentialBatch===3,"strict equality");
 let d=drift({rate:48000,relativePpm:100,depthFrames:128,seconds:20,mode:"open-loop"});ck(Math.abs(d.firstFault_s-13.334)<.002,"clock overflow");
 ck(drift({rate:48000,relativePpm:-100,depthFrames:128,seconds:20,mode:"ideal-resample"}).underflow_frames===0,"ideal resample");
 let w={rate:24000,channels:2,slot:2,block:32,maxPacketB:250,headerB:20,serviceBps:1e6,delayMs:0,jitterMs:0,tailProb:0,tailMs:0,lossGood:0,lossBad:0,burstEnter:0,burstExit:1,bufferBlocks:2,blocks:100,seed:1};ck(wireless(w).delivered===100,"no loss");
 ck(wireless({...w,lossGood:1}).lostBlocks===100,"all loss");
 ck(wireless({...w,serviceBps:1}).capacityDrops>0,"bounded queue");
 let a=wireless({...w,lossGood:.1});ck(a.delivered+a.capacityDrops+a.lostBlocks+a.lateBlocks===a.blocks,"conservation");
 ck(JSON.stringify(a)===JSON.stringify(wireless({...w,lossGood:.1})),"deterministic seed");
 ck(wired({rate:48000,channels:2,slot:2,block:64,headerB:0,transport:"UART8N1",clock:1e6}).serialization_fits===false,"UART limit");
 ck(expansion({nodes:2,localUs:1000,remoteUs:800,bytesPerJob:100,serviceBps:10000,dispatchUs:50,jobRate:101}).md1_network_mean_queue_us===null,"unstable queue");
 ck(voiceBudget({rate:48000,block:64,cyclesPerVoiceFrame:25,cycleMultiplier:1,fixedUs:1000,utilization:.5,voiceStateB:32,availableB:10000,delayMs:0}).capacity===0,"budget negative");
 return n;
}

function sweep(){
 let usbRows=[],voices=[],clocks=[],offload=[],nodes=[],radio=[],wires=[];
 for(let rate of [24000,44100,48000,96000])for(let slot of [2,3,4])for(let [outCh,inCh] of [[0,1],[1,0],[1,1],[2,2],[4,2],[4,4],[8,4],[0,4],[4,0]])for(let dma of [false,true])usbRows.push(usb({rate,outCh,inCh,slot,dma}));
 for(let [scenario,cycleMultiplier,fixedUs,utilization,availableB] of [["optimistic",1,30,.9,192*1024],["empirically-anchored-assumptions",1,100,.65,128*1024],["conservative",2,180,.5,64*1024]])for(let rate of [24000,48000,96000])for(let block of [32,64,128,256,512])for(let delayMs of [0,100,1000])voices.push({scenario,...voiceBudget({rate,block,cyclesPerVoiceFrame:1741*240/(32*512),cycleMultiplier,fixedUs,utilization,voiceStateB:32,availableB,delayMs})});
 for(let rate of [44100,48000])for(let relativePpm of [-200,-100,100,200])for(let depthFrames of [64,128,256])for(let mode of ["open-loop","occupancy-feedback","ideal-resample"])clocks.push(drift({rate,relativePpm,depthFrames,seconds:30,mode}));
 for(let [kernel,localUs,remoteUs] of [["osc-f32",318,265],["modal-f32",1916,1741],["modal-q15",3713,3346],["cellular",4977,4065],["indexed-feedback",4489,3974]])for(let [scenario,baseOverheadUs] of [["optimistic-wired-hypothesis",100],["observed-min-echo-screen",4980],["espnow-fullscreen-p99-upper-screen",65536]])offload.push({kernel,scenario,...breakEven({localUs,remoteUs,baseOverheadUs})});
 for(let n of [1,2,4,8])for(let b of [64,256,1024])for(let rate of [10,50,100,250])for(let [scenario,serviceBps] of [["observed-espnow-menu",15660],["observed-softap-fullscreen",138240],["optimistic-wired-hypothesis",1e6]])nodes.push({scenario,...expansion({nodes:n,localUs:4977,remoteUs:4065,bytesPerJob:b,serviceBps,dispatchUs:100,jobRate:rate})});
 const scen=[["optimistic",1e6,.15,.25,.001,5,.001,.03,.001,.2],["empirically-constrained-service-sensitivity",138240,1,3,.03,15,.02,.35,.01,.2],["conservative",25860,2,5,.08,30,.05,.6,.025,.15]];
 for(let [scenario,serviceBps,delayMs,jitterMs,tailProb,tailMs,lossGood,lossBad,burstEnter,burstExit] of scen)for(let rate of [24000,48000])for(let block of [8,32,64,128])for(let bufferBlocks of [2,8,32])for(let seed of [23063,23064,23065])radio.push({scenario,...wireless({rate,channels:2,slot:2,block,maxPacketB:250,headerB:20,serviceBps,delayMs,jitterMs,tailProb,tailMs,lossGood,lossBad,burstEnter,burstExit,bufferBlocks,blocks:3000,seed})});
 for(let rate of [24000,48000,96000])for(let block of [32,64,128])for(let [transport,clock,setupUs,headerB,slot] of [["UART8N1",1e6,0,20,2],["UART8N1",3e6,0,20,2],["SPI",8e6,20,20,2],["SPI",20e6,20,20,2],["I2S",rate*2*32,0,0,4]])wires.push(wired({rate,channels:2,slot,block,headerB,transport,clock,setupUs}));
 return {schema:"rag-compute/model-v1",status:"HOST-REPRODUCED models; no target measurements",usb:usbRows,voices,clocks,offload,nodes,radio,wires};
}

function csvOut(rows){let keys=Object.keys(rows[0]);let quote=x=>x===null?"":String(x).match(/[,"\n\r]/)?'"'+String(x).replaceAll('"','""')+'"':String(x);return keys.join(",")+"\n"+rows.map(r=>keys.map(k=>quote(r[k])).join(",")).join("\n")+"\n"}
import {mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
const count=tests();
if(process.argv[2]==='--test'){console.log(count+' model invariants PASS');}
else{
 const dir=process.argv[2]||'model-output';mkdirSync(dir,{recursive:true});const data=sweep();
 for(const [key,value] of Object.entries(data)){if(Array.isArray(value))writeFileSync(join(dir,key+'.csv'),csvOut(value));}
 writeFileSync(join(dir,'models.json'),JSON.stringify(data,null,2)+'\n');console.log(count+' model invariants PASS');
}
