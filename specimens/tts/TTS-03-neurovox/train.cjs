// Original synthetic teacher, no third-party recordings or weights.
const fs=require("node:fs"),path=require("node:path");
function train(){
 const names="PAU AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH".split(" ");
 const vowels={AA:[720,1180,2540],AE:[680,1850,2650],AH:[560,1400,2490],AO:[520,920,2450],AW:[640,1250,2560],AY:[600,1750,2700],EH:[510,1900,2580],ER:[460,1460,1900],EY:[410,2100,2800],IH:[360,1950,2600],IY:[290,2320,3100],OW:[480,1050,2420],OY:[470,1520,2650],UH:[420,1150,2290],UW:[310,820,2250]};
 const base=names.map(n=>vowels[n]?[...vowels[n],930]:n==="PAU"?[500,1500,2500,0]:"M N NG".split(" ").includes(n)?[280,1250,2150,850]:"L R W Y".split(" ").includes(n)?[440,1600,2500,850]:"B D G DH JH V Z ZH".split(" ").includes(n)?[520,1800,2850,470]:"P T K CH".split(" ").includes(n)?[620,2200,3350,90]:[800,2800,3950,50]);
 const l=[6,3,0,0,0],rr=[0,0,0,3,6],em=[12,24,0,0];
 function target(p,a,b,q,s){return base[p].map((v,k)=>Math.trunc((v*(16-l[q]-rr[q])+base[a][k]*l[q]+base[b][k]*rr[q])/16)+s*em[k]);}
 function feats(p,a,b,q,s,wide){return wide?[[p,16-l[q]-rr[q]],[40+a,l[q]],[80+b,rr[q]],[120,s*8]]:[[p,16],[40,s*8]];}
 function pred(w,f){return [0,1,2,3].map(k=>Math.trunc(f.reduce((z,[i,x])=>z+w[i][k]*x,0)/16));}
 const groups=[[],[]];for(let p=0;p<40;p++)for(let a=0;a<40;a++)for(let b=0;b<40;b++){
 let h=(Math.imul(p+1,73856093)^Math.imul(a+1,19349663)^Math.imul(b+1,83492791))>>>0;h=(h^(h>>>16))>>>0;
 if(h%13===0)groups[Math.floor(h/13)%5===0?1:0].push([p,a,b]);}
 for(let k=0;k<3;k++)for(const g of groups)if(new Set(g.map(x=>x[k])).size!==40)throw Error("missing phone coverage");
 function fit(wide){let w=Array.from({length:wide?121:41},()=>[0,0,0,0]);
 for(let ep=0;ep<28;ep++)for(let t=0;t<groups[0].length;t++){const [p,a,b]=groups[0][(t+ep*113)%groups[0].length];
 for(let q=0;q<5;q++){let s=(ep+t+q)%3,f=feats(p,a,b,q,s,wide),y=target(p,a,b,q,s),z=pred(w,f);
 for(const [i,x] of f)for(let k=0;k<4;k++)w[i][k]+=Math.trunc((y[k]-z[k])*x/(ep<18?96:192));}}
 if(w.some(row=>row.some(x=>x< -32768||x>32767)))throw Error("weight range");return w;}
 let small=fit(false),large=fit(true),perm=Array.from({length:40},(_,i)=>i),seed=19471;
 for(let i=39;i>0;i--){seed=(Math.imul(seed,1664525)+1013904223)>>>0;let j=seed%(i+1);[perm[i],perm[j]]=[perm[j],perm[i]];}
 function evaluate(mode){let sums=[0,0,0,0],n=0;for(const [p,a,b] of groups[1])for(let q=0;q<5;q++)for(let s=0;s<3;s++){
 let y=target(p,a,b,q,s),z=mode==="baseline"?base[p].map((v,k)=>v+s*em[k]):mode==="randomized"?pred(large,feats(perm[p],perm[a],perm[b],q,s,true)):pred(mode==="small"?small:large,feats(p,a,b,q,s,mode==="large"));
 for(let k=0;k<4;k++)sums[k]+=Math.abs(y[k]-z[k]);n++;}return {examples:n,mae:sums.map(v=>Number((v/n).toFixed(3)))};}
 return {small,large,base,perm,receipt:{schema:1,training:"original synthetic acoustic-parameter teacher; no recordings",seed:19471,epochs:28,train_groups:groups[0].length,test_groups:groups[1].length,phone_coverage_each_slot:40,parameter_units:["F1_Hz","F2_Hz","F3_Hz","voiced_per_mille"],models:{small:{features:41,weight_bytes:328,heldout:evaluate("small")},large:{features:121,weight_bytes:968,heldout:evaluate("large")},baseline:evaluate("baseline"),randomized:evaluate("randomized")}}};
}
function header(d){return "#ifndef NV_WEIGHTS_H\n#define NV_WEIGHTS_H\n#include <stdint.h>\n"+[["nv_small",d.small],["nv_large",d.large],["nv_teacher",d.base]].map(([n,v])=>`static const int16_t ${n}[${v.length}][4] = {\n${v.map(x=>"    {"+x.join(",")+"}").join(",\n")}\n};\n`).join("")+`static const uint8_t nv_permutation[40]={${d.perm.join(",")}};\n#endif\n`;}
const d=train();
for(const [name,content] of [["nv_weights.h",header(d)],["training-receipt.json",JSON.stringify(d.receipt,null,2)+"\n"]]){const p=path.join(__dirname,name);if(process.argv.includes("--check")){if(fs.readFileSync(p,"utf8")!==content)throw Error("nonreproducible "+name);}else fs.writeFileSync(p,content);}
