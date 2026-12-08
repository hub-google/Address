import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import * as X from '../_audit_site/vendor/xlsx.mjs';
import {prepare,matchWithAliases,reviewCoordinate,coordinateKey} from '../_audit_site/engine.mjs';
const root='_audit_site/',file=p=>readFileSync(root+p);
const meta=JSON.parse(file('data/manifest.json'));meta.admin=JSON.parse(file('data/admin.json'));
const flags=JSON.parse(file('data/quality-review.json'));const review=new Set(flags.points.map(([a,b])=>coordinateKey(a,b)));
const load=name=>X.utils.sheet_to_json(X.read(readFileSync(name),{type:'buffer'}).Sheets['地址'],{header:1,defval:''});
const input=load('tests/fixtures/real-address-1000.xlsx').slice(1);const old=load(process.env.BROWSER_OUTPUT||'tests/fixtures/results/real-address-1000-output.xlsx').slice(1);
const cache=new Map(),keys=new Set(meta.buckets);
function rows(k){if(!keys.has(k))return [];if(cache.has(k)){let r=cache.get(k);cache.delete(k);cache.set(k,r);return r}let r=JSON.parse(gunzipSync(file('data/'+meta.revision+'/'+k+'.json.gz')));cache.set(k,r);if(cache.size>48)cache.delete(cache.keys().next().value);return r}
if(input.length!==1000||old.length!==1000)throw Error('incorrect sample size');
const records=input.map(([raw],i)=>{if(old[i][0]!==raw)throw Error('input row mismatch');const p=prepare(raw,meta);const rr=reviewCoordinate(matchWithAliases(p,rows,meta),review);const output=rr.status==='ambiguous'?p.normalized:rr.address;return {id:i+1,raw,output,previous:old[i][1],status:rr.status,candidates:[...new Set((rr.candidates||[]).map(v=>v.address))],matchesBrowser:output===old[i][1]}});
mkdirSync('test-evidence-text',{recursive:true});
writeFileSync('test-evidence-text/rerun.json',JSON.stringify({revision:meta.revision,records},null,2));
console.log('TEXT_RERUN',records.length,records.filter(r=>r.matchesBrowser).length,meta.revision);
