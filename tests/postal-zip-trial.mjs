import assert from "node:assert/strict";
import {readFileSync,writeFileSync} from "node:fs";
import {gunzipSync} from "node:zlib";
import * as E from "../web/engine.mjs";
const admin=JSON.parse(readFileSync("_site/data/admin.json","utf8"));
const meta=JSON.parse(readFileSync("_site/data/manifest.json","utf8"));
const old={...meta,admin:{...admin,postal_districts:undefined}},next={...meta,admin};
const quality=JSON.parse(readFileSync("_site/data/quality-review.json","utf8")),flags=new Set(quality.points.map(([a,b])=>E.coordinateKey(a,b)));
const cache=new Map();const rows=k=>{if(!meta.buckets.includes(k))return [];if(!cache.has(k))cache.set(k,JSON.parse(gunzipSync(readFileSync("_site/data/"+meta.revision+"/"+k+".json.gz"))));return cache.get(k)};
function evaluate(raw,m){const p=E.prepare(raw,m);const r=E.reviewCoordinate(E.matchWithAliases(p,rows,m),flags);return {address:r.status==="ambiguous"?p.normalized:r.address,lat:r.latitude,lon:r.longitude,status:r.status}}
const cases=JSON.parse(readFileSync("test-evidence/cases.json","utf8"));
const original=cases.map(c=>({raw:c.raw,expected:c.expected,before:evaluate(c.raw,old),after:evaluate(c.raw,next)}));
assert.ok(!original.some(r=>r.before.address===r.expected&&r.after.address!==r.expected),"regressed original independent cases");
const reports=[];for(const c of cases){
 if(!/^\d{3}(?:\d{2,3})?$/.test(c.postal_code))continue;
 const prefix=c.city+c.district;
 if(!c.expected.startsWith(prefix))continue;
 const raw=c.postal_code+c.expected.slice(prefix.length);
 const a=evaluate(raw,old),b=evaluate(raw,next);
 reports.push({raw,expected:c.expected,before:a,after:b});
}
assert.ok(reports.length>=90,"insufficient independent postal-coded cases");
const summary={originalBefore:original.filter(r=>r.before.address===r.expected).length,originalAfter:original.filter(r=>r.after.address===r.expected).length,postalCases:reports.length,before:reports.filter(r=>r.before.address===r.expected).length,after:reports.filter(r=>r.after.address===r.expected).length,regressions:reports.filter(r=>r.before.address===r.expected&&r.after.address!==r.expected),improvements:reports.filter(r=>r.before.address!==r.expected&&r.after.address===r.expected)};
console.log("POSTAL_ZIP_TRIAL "+JSON.stringify(summary));writeFileSync("test-evidence/postal-zip-trial.json",JSON.stringify({summary,reports,original},null,2));
assert.equal(summary.regressions.length,0,"postal code introduced incorrect normalization");
