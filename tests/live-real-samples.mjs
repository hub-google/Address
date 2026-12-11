// Real published index only. No fixtures, fixed addresses or fixed coordinates.
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { gunzipSync } from "node:zlib";
import { readFileSync, mkdirSync } from "node:fs";
import { prepare,bucket,coordinateKey } from "../web/engine.mjs";
const site=(process.env.SITE_URL||"https://lab-google.github.io/Address/").replace(/\/?$/,"/");
async function json(path){const r=await fetch(new URL(path,site),{cache:"no-store"});assert.ok(r.ok,"HTTP "+r.status+" "+path);return r.json()}
const manifest=await json("data/manifest.json");
const quality=manifest.quality_flags_sha256?await json("data/quality-review.json?v="+manifest.quality_flags_sha256):{points:[]};
if(manifest.quality_flags_sha256)assert.equal(quality.points.length,manifest.coordinate_review_count);
const reviewPoints=new Set(quality.points.map(([lat,lon])=>coordinateKey(lat,lon)));
const isFlagged=row=>reviewPoints.has(coordinateKey(row[3],row[2]));
assert.ok(manifest.total>0);
assert.ok(manifest.cities["臺北市"]>0,"Taipei not yet published");
const cities=Object.entries(manifest.cities).filter(([,n])=>n>0).map(([c])=>c);
const selected=new Map(cities.map(c=>[c,[]]));let inferredSample=null,multipleSample=null,reviewSample=null;
// Reproducible pseudorandom shard ordering, seeded by actual published data revision.
let seed=parseInt(manifest.revision.slice(0,8),16)>>>0;
function rnd(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/2**32}
const keys=manifest.buckets.slice();
for(let i=keys.length-1;i>0;i--){const j=Math.floor(rnd()*(i+1));[keys[i],keys[j]]=[keys[j],keys[i]]}
for(const k of keys.slice(0,Math.min(128,keys.length))){
  const r=await fetch(new URL("data/"+manifest.revision+"/"+k+".json.gz",site));assert.ok(r.ok);
  const data=Buffer.from(await r.arrayBuffer());const rows=JSON.parse(data[0]===31&&data[1]===139?gunzipSync(data).toString("utf8"):data.toString("utf8"));
  const bodies=new Map();
  for(const row of rows){const p=prepare(row[1]);if(!p.city||!p.district||!p.valid||p.body!==row[0])continue;const k=p.city+"|"+row[0];if(!bodies.has(k))bodies.set(k,[]);bodies.get(k).push(row)}
  for(const group of bodies.values()){const distinct=[...new Map(group.map(r=>[JSON.stringify(r.slice(1,4)),r])).values()];if(!inferredSample&&distinct.length===1&&!isFlagged(distinct[0]))inferredSample=distinct[0];if(!multipleSample&&distinct.length>1&&distinct.every(r=>!isFlagged(r)))multipleSample=distinct;}
  const groups=new Map();
  for(const row of rows){
    const a=row[1];if(!groups.has(a))groups.set(a,[]);groups.get(a).push(row);
  }
  const candidates=[...groups.values()].filter(g=>new Set(g.map(r=>JSON.stringify(r.slice(2,4)))).size===1);
  if(!reviewSample&&reviewPoints.size)reviewSample=candidates.map(g=>g[0]).find(row=>isFlagged(row)&&prepare(row[1]).valid&&prepare(row[1]).base===row[1]&&prepare(row[1]).body===row[0])||null;
  const safeCandidates=candidates.filter(g=>!isFlagged(g[0]));
  for(let i=safeCandidates.length-1;i>0;i--){const j=Math.floor(rnd()*(i+1));[safeCandidates[i],safeCandidates[j]]=[safeCandidates[j],safeCandidates[i]]}
  for(const g of safeCandidates){
    const row=g[0],city=cities.find(c=>row[1].startsWith(c)),list=selected.get(city);
    if(!list||list.length>=12||list.some(v=>v[1]===row[1]))continue;
    const parsed=prepare(row[1]);if(!parsed.valid||parsed.base!==row[1]||parsed.body!==row[0]||bucket(parsed.body)!==k)continue;
    assert.ok(Number.isFinite(row[2])&&Number.isFinite(row[3]));
    list.push(row);
  }
  if([...selected.values()].every(v=>v.length>=12))break;
}
for(const city of cities)assert.ok(selected.get(city).length>=Math.min(12,manifest.cities[city]),"Insufficient real samples for "+city);
const actual=[...selected.values()].flat();
const fullwidth=s=>s.replace(/[0-9]/g,n=>String.fromCharCode(n.charCodeAt(0)+0xfee0)).replace(/^臺/,"台");
const browser=await chromium.launch({headless:true});
try{
  const page=await browser.newPage({acceptDownloads:true});
  await page.setViewportSize({width:1440,height:1000});
  mkdirSync("test-screenshots",{recursive:true});
  await page.goto(site);assert.deepEqual(await page.locator("#single-result dt").allTextContents(),["正規化後地址","緯度","經度"]);assert.deepEqual(await page.locator("thead th").allTextContents(),["地址","正規化後地址","緯度","經度"]);
  await page.locator('#coverage[data-ready="true"]').waitFor();assert.equal(await page.locator("#example").count(),0);
  const expected=[];
  for(const [i,row] of actual.entries()){
    const raw=fullwidth(row[1]);
    await page.locator("#address").fill(raw);await page.locator("#lookup").click();
    await page.waitForFunction(()=>!document.getElementById("lookup").disabled);
    assert.equal(await page.locator("#single-status").textContent(),"已確認門牌",raw);
    assert.equal(await page.locator("#normalized").textContent(),row[1]);
    assert.ok(Math.abs(Number(await page.locator("#longitude").textContent())-row[2])<1e-10);
    assert.ok(Math.abs(Number(await page.locator("#latitude").textContent())-row[3])<1e-10);
    expected.push([raw,row[1],row[3],row[2]]);
    assert.ok(await page.locator("#latitude").isVisible());assert.ok(await page.locator("#longitude").isVisible());
    if(i===0)await page.screenshot({path:"test-screenshots/01-single.png",fullPage:true});
  }
  assert.ok(inferredSample);const ip=prepare(inferredSample[1]);await page.locator("#address").fill(ip.city+ip.body+"四F之一");await page.locator("#lookup").click();await page.waitForFunction(()=>!document.getElementById("lookup").disabled);
  assert.equal(await page.locator("#normalized").textContent(),inferredSample[1]+"4樓之1");assert.equal(await page.locator("#single-status").textContent(),"已補全地址");assert.ok(await page.locator("#warning").isVisible());assert.ok(Math.abs(Number(await page.locator("#latitude").textContent())-inferredSample[3])<1e-10);assert.ok(Math.abs(Number(await page.locator("#longitude").textContent())-inferredSample[2])<1e-10);await page.screenshot({path:"test-screenshots/04-inferred.png",fullPage:true});
  if(multipleSample){const p=prepare(multipleSample[0][1]);await page.locator("#address").fill(p.city+p.body);await page.locator("#lookup").click();await page.waitForFunction(()=>!document.getElementById("lookup").disabled);assert.ok(await page.locator("#warning").isVisible());assert.ok(await page.locator("#candidates button").count()>1);await page.locator("#candidates button").last().click();const address=await page.locator("#normalized").textContent(),lat=Number(await page.locator("#latitude").textContent()),lon=Number(await page.locator("#longitude").textContent());assert.ok(multipleSample.some(r=>r[1]===address&&r[2]===lon&&r[3]===lat));await page.screenshot({path:"test-screenshots/05-ambiguous.png",fullPage:true});}
  // Check independent multi-row import paths, row order, column names and real coordinates.
  const csv="\ufeff地址\r\n"+expected.map(r=>'"'+r[0].replaceAll('"','""')+'"').join("\r\n")+"\r\n";
  async function batch(buffer,name){
    await page.locator("#file").setInputFiles({name,mimeType:name.endsWith(".csv")?"text/csv":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buffer});
    await page.locator("#batch").click();await page.waitForFunction(()=>!document.getElementById("batch").disabled);
    assert.ok(await page.locator("#exports").isVisible(),await page.locator("#batch-status").textContent());
    assert.match(await page.locator("#batch-status").textContent(),new RegExp("匹配 "+expected.length.toLocaleString()+" 筆"));
    const dl=page.waitForEvent("download");await page.locator("#excel").click();const path=await (await dl).path();
    const output=await page.evaluate(async bytes=>{const X=await import("./vendor/xlsx.mjs");const w=X.read(new Uint8Array(bytes),{type:"array"});return X.utils.sheet_to_json(w.Sheets[w.SheetNames[0]],{header:1})},Array.from(readFileSync(path)));
    assert.deepEqual(output[0],["地址","正規化後地址","緯度","經度"]);assert.equal(output.length,expected.length+1);
    for(let i=0;i<expected.length;i++){assert.equal(output[i+1][0],expected[i][0]);assert.equal(output[i+1][1],expected[i][1]);assert.ok(Math.abs(output[i+1][2]-expected[i][2])<1e-10);assert.ok(Math.abs(output[i+1][3]-expected[i][3])<1e-10)}
  }
  await batch(Buffer.from(csv),"real-addresses.csv");
  await page.screenshot({path:"test-screenshots/02-csv.png",fullPage:true});
  const workbook=await page.evaluate(async input=>{const X=await import("./vendor/xlsx.mjs");const w=X.utils.book_new();X.utils.book_append_sheet(w,X.utils.aoa_to_sheet([["地址"],...input.map(a=>[a])]),"地址");return Array.from(new Uint8Array(X.write(w,{type:"array",bookType:"xlsx"})))},expected.map(r=>r[0]));
  await batch(Buffer.from(workbook),"real-addresses.xlsx");
  await page.screenshot({path:"test-screenshots/03-excel.png",fullPage:true});
  const sampleByCity=Object.fromEntries([...selected].map(([c,rows])=>[c,{address:rows[0][1],latitude:rows[0][3],longitude:rows[0][2]}]));
  console.log("LIVE_COORDINATE_EXAMPLES "+JSON.stringify(sampleByCity));
  await page.setViewportSize({width:390,height:844});
  await page.locator("#address").fill(expected[0][1]);await page.locator("#lookup").click();await page.waitForFunction(()=>!document.getElementById("lookup").disabled);
  assert.ok(await page.locator("#latitude").isVisible());assert.ok(await page.locator("#longitude").isVisible());
  assert.equal(Number(await page.locator("#latitude").textContent()),expected[0][2]);assert.equal(Number(await page.locator("#longitude").textContent()),expected[0][3]);
  await page.screenshot({path:"test-screenshots/06-mobile-coordinate.png",fullPage:true});
  if(!manifest.cities["宜蘭縣"]){
    await page.locator("#address").fill("宜蘭縣宜蘭市中山路1號");await page.locator("#lookup").click();await page.waitForFunction(()=>!document.getElementById("lookup").disabled);
    assert.equal(await page.locator("#latitude").textContent(),"—");assert.equal(await page.locator("#longitude").textContent(),"—");
    assert.ok(await page.locator("#map-fallback").isVisible());assert.ok(!(await page.locator("#map-panel").isVisible()));
    assert.match(await page.locator("#map-fallback").getAttribute("href"),/^https:\/\/lifemap\.e-land\.gov\.tw\//);
    assert.match(await page.locator("#map-fallback").textContent(),/人工核對/);
    await page.screenshot({path:"test-screenshots/07-unavailable.png",fullPage:true});
  }
  if(reviewPoints.size){
    assert.ok(reviewSample,"No real outside-boundary doorplate found in sample");
    await page.locator("#address").fill(reviewSample[1]);await page.locator("#lookup").click();
    await page.waitForFunction(()=>!document.getElementById("lookup").disabled);
    assert.equal(await page.locator("#single-status").textContent(),"門牌座標待人工複核");
    assert.equal(await page.locator("#latitude").textContent(),"—");
    assert.equal(await page.locator("#longitude").textContent(),"—");
    await page.screenshot({path:"test-screenshots/08-coordinate-review.png",fullPage:true});
    console.log("LIVE_OUTSIDE_BOUNDARY_COORDINATE_WITHHELD "+JSON.stringify({address:reviewSample[1],latitude:reviewSample[3],longitude:reviewSample[2]}));
  }
  console.log("LIVE_REAL_SAMPLE_VERIFIED "+JSON.stringify({revision:manifest.revision,cities:Object.fromEntries([...selected].map(([c,r])=>[c,r.length])),single:expected.length,csv:expected.length,excel:expected.length,syntheticCoordinates:0}));
}finally{await browser.close()}
