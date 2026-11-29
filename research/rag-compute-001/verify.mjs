import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,existsSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join,dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const here=dirname(fileURLToPath(import.meta.url));
const root=resolve(here,'../..');
const tmp=mkdtempSync(join(tmpdir(),'rag-compute-'));
const parse=p=>JSON.parse(readFileSync(p,'utf8'));
const readLfText=p=>readFileSync(p,'utf8').replace(/\r\n/g,'\n');
const run=(name,...args)=>execFileSync(process.execPath,[join(here,name),...args],{stdio:'inherit'});
// Only libm log10 SNR outputs permit cross-runtime rounding tolerance.
// All structure, counts, identities, other floats and frozen CSVs remain exact.
function empiricalEqual(actual, expected) {
 let tolerated=0;
 function compare(a,b,path) {
   if (typeof a==='number' && typeof b==='number' && path.at(-1)==='snr_db' &&
       Number.isFinite(a) && Number.isFinite(b)) {
     assert(Math.abs(a-b)<=1e-12, 'SNR drift exceeds 1e-12 dB at '+path.join('.'));
     if(a!==b) tolerated++;
     return;
   }
   if(a && b && typeof a==='object' && typeof b==='object') {
     assert.equal(Array.isArray(a),Array.isArray(b));
     assert.deepEqual(Object.keys(a).sort(),Object.keys(b).sort());
     for(const k of Object.keys(b))compare(a[k],b[k],[...path,k]);
   } else assert.deepEqual(a,b,'mismatch at '+path.join('.'));
 }
 compare(actual,expected,[]);
 console.log('Empirical replay PASS; SNR-only rounding differences tolerated: '+tolerated);
}
try {
 run('audit.mjs','--test');
 run('models.mjs','--test');
 run('models.mjs',tmp);
 const expected=parse(join(here,'models.json')), actual=parse(join(tmp,'models.json'));
 assert.deepEqual(actual,expected);
 for(const key of Object.keys(expected).filter(k=>Array.isArray(expected[k])))assert.equal(readLfText(join(tmp,key+'.csv')),readLfText(join(here,key+'.csv')));
 if(process.argv[2]) {
   run('audit.mjs',process.argv[2],join(tmp,'empirical.json'));
   empiricalEqual(parse(join(tmp,'empirical.json')),parse(join(here,'empirical.json')));
 } else console.log('NOT-RUN: empirical archive replay (pass pinned evidence directory)');
 const claims=parse(join(here,'claims.json')).claims, questions=parse(join(here,'retrieval-questions.json')).questions;
 assert.equal(new Set(claims.map(x=>x.id)).size,claims.length);
 for(const c of claims) {
   assert(readFileSync(join(root,c.document),'utf8').includes('## '+c.id+' '),c.id);
   for(const p of c.result)assert(existsSync(join(root,p)),p);
 }
 for(const q of questions)for(const id of q.claims)assert(claims.some(c=>c.id===id),id);
 console.log('Model replay + claim-index coverage PASS; retrieval answers require agent evaluation');
} finally {rmSync(tmp,{recursive:true,force:true})}
