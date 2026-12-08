import assert from "node:assert/strict";
import {readFileSync,writeFileSync} from "node:fs";
import {gunzipSync} from "node:zlib";
import * as E from "../web/engine.mjs";
const admin=JSON.parse(readFileSync("_site/data/admin.json","utf8"));
const m=JSON.parse(readFileSync("_site/data/manifest.json","utf8"));m.admin=admin;
const original={...m,admin:{...admin,postal_road_aliases:undefined}};
const index=new Map();
for(const [alias,dict] of Object.entries(admin.postal_road_aliases||{}))
 for(const prefix of Object.keys(dict)){
   if(!index.has(prefix))index.set(prefix,[]);
   index.get(prefix).push(alias);
 }
const prefixes=[...index.keys()].sort((a,b)=>b.length-a.length);
const cache=new Map();
function rows(k){if(!m.buckets.includes(k))return [];if(!cache.has(k)){cache.set(k,JSON.parse(gunzipSync(readFileSync("_site/data/"+m.revision+"/"+k+".json.gz"))));if(cache.size>40)cache.delete(cache.keys().next().value)}return cache.get(k)}
const outcome=(raw,meta)=>E.matchWithAliases(E.prepare(raw,meta),rows,meta);
let examined=0,preserved=0,missing=0;const examples=[];
for(const k of m.buckets){
 for(const row of rows(k)){
  if(row.length!==5)continue;
  const prefix=prefixes.find(p=>row[1].startsWith(p));
  if(!prefix)continue;
  const body=row[1].slice(prefix.length).replaceAll("台","臺");
  if(!index.get(prefix).some(a=>body.startsWith(a)))continue;
  const p=E.prepare(row[1],m);
  if(!p.postalOriginal)continue;
  examined++;
  const before=outcome(row[1],original);
  if(!["matched","inferred","ambiguous"].includes(before.status)){missing++;continue}
  const after=outcome(row[1],m);
  for(const key of ["status","address","latitude","longitude"])assert.equal(after[key],before[key],row[1]+" "+key);
  if(before.status==="ambiguous")assert.deepEqual(after.candidates,before.candidates,row[1]);
  const wanted=E.queryBuckets(p,m);
  assert.ok(wanted.includes(E.bucket(p.postalOriginal.body)),row[1]+" original shard not loaded");
  preserved++;
  if(examples.length<5)examples.push({address:row[1],status:after.status});
 }
}
assert.ok(preserved>0,"No real affected source doors checked");
// Previously failed production sample is required, not omitted from the sample.
const address="澎湖縣湖西鄉紅羅罩55號",before=outcome(address,original),after=outcome(address,m);
assert.equal(before.status,"matched");assert.equal(after.status,"matched");
assert.equal(after.address,before.address);assert.equal(after.latitude,before.latitude);assert.equal(after.longitude,before.longitude);
const summary={examined,preserved,originallyUnmatched:missing,knownRegression:{address,latitude:after.latitude,longitude:after.longitude},examples};
console.log("POSTAL_EXISTING_DOORS_VERIFIED "+JSON.stringify(summary));
writeFileSync("test-evidence/postal-existing-doors.json",JSON.stringify(summary,null,2));
