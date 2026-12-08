import {readFileSync,writeFileSync} from "node:fs";
import {gunzipSync} from "node:zlib";
import assert from "node:assert/strict";
import * as old from "../web/engine.mjs";
import * as next from "../web/engine.mjs";
const admin=JSON.parse(readFileSync("_site/data/admin.json","utf8"));
const manifest=JSON.parse(readFileSync("_site/data/manifest.json","utf8"));
const original={...manifest,admin:{...admin,postal_road_aliases:undefined}},proposed={...manifest,admin};
const q=JSON.parse(readFileSync("_site/data/quality-review.json","utf8"));
const flags=new Set(q.points.map(([a,b])=>next.coordinateKey(a,b)));
const cache=new Map();
function rows(k){
 if(!manifest.buckets.includes(k))return [];
 if(!cache.has(k))cache.set(k,JSON.parse(gunzipSync(readFileSync("_site/data/"+manifest.revision+"/"+k+".json.gz"))));
 return cache.get(k);
}
function evaluate(engine,meta,input){
 const p=engine.prepare(input,meta);const r=engine.reviewCoordinate(engine.matchWithAliases(p,rows,meta),flags);
 return {address:r.status==="ambiguous"?p.normalized:r.address,latitude:r.latitude,longitude:r.longitude,status:r.status};
}
const cases=JSON.parse(readFileSync("test-evidence/cases.json","utf8"));
const reports=cases.map(c=>({raw:c.raw,expected:c.expected,before:evaluate(old,original,c.raw),after:evaluate(next,proposed,c.raw)}));
const changed=reports.filter(r=>JSON.stringify(r.before)!==JSON.stringify(r.after));
const before=reports.filter(r=>r.before.address===r.expected).length,after=reports.filter(r=>r.after.address===r.expected).length;
assert.ok(!reports.some(r=>r.before.address===r.expected&&r.after.address!==r.expected),"regression on independent 110");
assert.ok(!reports.some(r=>r.before.latitude!==null&&r.after.latitude===null),"existing coordinates lost");
let aliases=0,coords=0;const extra=[];
for(const [alias,mappings] of Object.entries(admin.postal_road_aliases||{})){
 for(const [prefix,target] of Object.entries(mappings)){
  const raw=prefix+alias+"1號";
  const p=next.prepare(raw,proposed),expected=next.prepare(prefix+target+"1號",original).normalized;
  assert.equal(p.normalized,expected,raw);
  aliases++;
  // Find a real stored door by testing actual numeric suffixes; never call synthetic a confirmed door.
  for(let n=1;n<=50;n++){
    const truth=evaluate(old,original,prefix+target+n+"號");
    if(truth.latitude===null||truth.longitude===null)continue;
    const a=evaluate(next,proposed,prefix+alias+n+"號");
    const existing=evaluate(old,original,prefix+alias+n+"號");
    const expectedResult=["matched","inferred","ambiguous"].includes(existing.status)?existing:truth;
    assert.equal(a.address,expectedResult.address);assert.equal(a.latitude,expectedResult.latitude);assert.equal(a.longitude,expectedResult.longitude);
    coords++;if(extra.length<10)extra.push({raw:prefix+alias+n+"號",result:a});break;
  }
 }
}
assert.ok(aliases>0,"postal rules empty");
console.log("POSTAL_TRIAL_RESULT "+JSON.stringify({before,after,cases:reports.length,changed,postalSpellingRules:aliases,realCoordinateCases:coords,examples:extra}));
writeFileSync("test-evidence/postal-trial.json",JSON.stringify({before,after,reports,changed,aliases,coords,extra},null,2));
