import {chromium} from "playwright";
import {readFileSync,writeFileSync,mkdirSync,existsSync} from "node:fs";
import {gunzipSync} from "node:zlib";
import {spawn} from "node:child_process";
import assert from "node:assert/strict";
import * as old from "./dirty-baseline-engine.mjs";
import * as current from "../web/engine.mjs";
import * as X from "../_site/vendor/xlsx.mjs";
const root="test-evidence";mkdirSync(root,{recursive:true});
const cases=JSON.parse(readFileSync(root+"/cases.json","utf8"));
const manifest=JSON.parse(readFileSync("_site/data/manifest.json","utf8"));
const flagsPath="_site/data/quality-review.json";
const flaggedPoints=existsSync(flagsPath)?new Set(JSON.parse(readFileSync(flagsPath,"utf8")).points.map(([lat,lon])=>current.coordinateKey(lat,lon))):null;manifest.admin=JSON.parse(readFileSync("_site/data/admin.json","utf8"));
const shards=new Map();
function rows(key){if(!manifest.buckets.includes(key))return [];if(!shards.has(key))shards.set(key,JSON.parse(gunzipSync(readFileSync("_site/data/"+manifest.revision+"/"+key+".json.gz")).toString("utf8")));return shards.get(key)}
function km(lat,lon,x,y){const r=Math.PI/180,a=Math.sin((x-lat)*r/2)**2+Math.cos(lat*r)*Math.cos(x*r)*Math.sin((y-lon)*r/2)**2;return 6371000*2*Math.asin(Math.min(1,Math.sqrt(a)))}
function classifyTextMatch(result,expected,exportAddress){
 const ambiguous=result.status==="ambiguous";
 const candidates=(result.candidates||[]).filter(c=>typeof c.address==="string"&&c.address.length>0);
 const expectedAmongCandidates=candidates.some(c=>c.address===expected);
 const distinct=new Set(candidates.map(c=>JSON.stringify([c.address,c.latitude??null,c.longitude??null]))).size;
 const reasonableAmbiguity=ambiguous&&distinct>1&&result.latitude==null&&result.longitude==null&&expectedAmongCandidates;
 return {correct:!ambiguous&&exportAddress===expected,reasonableAmbiguity,expectedAmongCandidates,invalidAmbiguity:ambiguous&&!reasonableAmbiguity};
}
function evaluate(engine,c){
 const p=engine.prepare(c.raw,manifest);let r=engine.matchWithAliases?engine.matchWithAliases(p,rows,manifest):engine.match(p,rows(engine.bucket(p.body)).filter(r=>r.length===5),manifest);
 if(engine===current)r=current.reviewCoordinate(r,flaggedPoints);
 const dist=Number.isFinite(r.latitude)&&Number.isFinite(r.longitude)?km(c.reference_lat,c.reference_lon,r.latitude,r.longitude):null;
 const actualAddress=r.status==="ambiguous"?p.normalized:r.address;
 const {correct,reasonableAmbiguity,expectedAmongCandidates,invalidAmbiguity}=classifyTextMatch(r,c.expected,actualAddress);
 const candidates=(r.candidates||[]).map(v=>v.address);
 if(engine===current&&r.status==="not_found"){
   const keys=current.queryBuckets(p,manifest);
   const bodyRows=keys.flatMap(k=>rows(k)).filter(v=>v[1]?.startsWith(c.city)&&v[0]===p.body);
   console.log("MISSING_DOOR_DIAGNOSTIC "+JSON.stringify({raw:c.raw,prepared:p,officialRoads:manifest.admin.roads,bodyRows:bodyRows.map(v=>v.slice(0,2))},(k,v)=>k==="officialRoads"?Object.fromEntries(Object.entries(v).filter(([name])=>p.body.startsWith(name))):v));
 }
 const normalization=reasonableAmbiguity?"合理多候選":correct?"正確":"失敗";
 return {status:r.status,address:r.address,exportAddress:actualAddress,lat:r.latitude,lon:r.longitude,correct,normalization,candidates,expectedAmongCandidates,meters:dist,reason:reasonableAmbiguity?"合理多候選":invalidAmbiguity?"多候選未通過獨立門牌核對":!manifest.cities[c.city]?"縣市尚無門牌資料":!correct?"正規化／匹配不符":dist===null?"未取得座標":dist>50?"與郵局參考點相差超過50公尺":"通過"};
}
const records=cases.map(c=>({...c,before:evaluate(old,c),after:evaluate(current,c)}));
const headers=["ID","縣市","據點","測試類型","原始地址","預期地址","參考緯度","參考經度","初測狀態","初測地址","初測緯度","初測經度","初測差距(m)","初測判定","修正後狀態","修正後地址","修正後緯度","修正後經度","修正後差距(m)","修正後判定","來源"];
const table=[headers,...records.map(r=>[r.id,r.city,r.facility,r.kind,r.raw,r.expected,r.reference_lat,r.reference_lon,r.before.status,r.before.address,r.before.lat,r.before.lon,r.before.meters,r.before.reason,r.after.status,r.after.address,r.after.lat,r.after.lon,r.after.meters,r.after.reason,r.source])];
const book=X.utils.book_new();X.utils.book_append_sheet(book,X.utils.aoa_to_sheet(table),"110筆測試結果");X.utils.book_append_sheet(book,X.utils.aoa_to_sheet([["地址"],...cases.map(c=>[c.raw])]),"測試輸入");writeFileSync(root+"/110-cases-results.xlsx",Buffer.from(X.write(book,{type:"array",bookType:"xlsx"})));
const input=[["地址"],...cases.map(c=>[c.raw])];writeFileSync(root+"/110-input.csv",current.csvText(input));
const inputBook=X.utils.book_new();X.utils.book_append_sheet(inputBook,X.utils.aoa_to_sheet(input),"地址");writeFileSync(root+"/110-input.xlsx",Buffer.from(X.write(inputBook,{type:"array",bookType:"xlsx"})));
const server=process.env.SITE_URL?null:spawn("python",["-m","http.server","8766","--bind","127.0.0.1","--directory","_site"],{stdio:"ignore"});let browser;const site=process.env.SITE_URL||"http://127.0.0.1:8766/";
const summary={site,total:cases.length,cities:22,before:{},after:{},normalization:{before:records.filter(r=>r.before.correct).length,after:records.filter(r=>r.after.correct).length,byCity:Object.fromEntries([...new Set(cases.map(c=>c.city))].map(c=>[c,records.filter(r=>r.city===c&&r.after.correct).length]))}};
for(const key of ["before","after"]){
 for(const row of records)summary[key][row[key].reason]=(summary[key][row[key].reason]||0)+1;
 summary.normalization[key+"Breakdown"]={correct:records.filter(r=>r[key].normalization==="正確").length,ambiguous:records.filter(r=>r[key].normalization==="合理多候選").length,failed:records.filter(r=>r[key].normalization==="失敗").length};
}
console.log("NORMALIZATION_UNRESOLVED "+JSON.stringify(records.filter(r=>r.after.normalization!=="正確").map(r=>({raw:r.raw,expected:r.expected,status:r.after.status,classification:r.after.normalization,candidates:r.after.candidates,expectedAmongCandidates:r.after.expectedAmongCandidates}))));
writeFileSync(root+"/summary.json",JSON.stringify(summary,null,2));writeFileSync(root+"/results.json",JSON.stringify(records,null,2));
try{
 for(let i=0;i<60;i++){try{if((await fetch(site)).ok)break}catch{}await new Promise(r=>setTimeout(r,250))}
 browser=await chromium.launch({headless:true});const page=await browser.newPage({acceptDownloads:true,viewport:{width:1440,height:1000}});
 page.on("pageerror",e=>console.error("AUDIT_PAGE_ERROR",e.message));page.on("console",m=>{if(m.type()==="error")console.error("AUDIT_PAGE_CONSOLE",m.text())});
 await page.goto(site);await page.locator('#coverage[data-ready="true"]').waitFor();
 // Inspect real browser results for every row, not just direct engine calls.
 for(const ext of ["csv","xlsx"]){
  await page.locator("#file").setInputFiles(root+"/110-input."+ext);await page.locator("#batch").click();await page.waitForFunction(()=>!document.getElementById("batch").disabled,null,{timeout:120000});
  assert.ok(await page.locator("#exports").isVisible(),await page.locator("#batch-status").textContent());
  await page.screenshot({path:root+"/batch-"+ext+"-before-download.png",fullPage:true});
  console.log("BATCH_110_READY",ext,await page.locator("#batch-status").textContent());
  const [d]=await Promise.all([page.waitForEvent("download",{timeout:120000}),page.locator(ext==="csv"?"#csv":"#excel").click()]);await d.saveAs(root+"/browser-output."+ext);
  const actual=ext==="csv"?current.parseCSV(readFileSync(root+"/browser-output.csv","utf8")):X.utils.sheet_to_json(X.read(readFileSync(root+"/browser-output.xlsx"),{type:"buffer"}).Sheets["地址"],{header:1,defval:""});
  assert.deepEqual(actual[0],["地址","正規化後地址","緯度","經度"]);assert.equal(actual.length,111);assert.ok(actual.every(row=>row.length===4),"Every output row must have exactly four columns");if(ext==="xlsx"){const wb=X.read(readFileSync(root+"/browser-output.xlsx"),{type:"buffer"});assert.deepEqual(wb.SheetNames,["地址"]);assert.equal(X.utils.decode_range(wb.Sheets["地址"]["!ref"]).e.c,3);}
  let differences=0;
  for(let i=0;i<records.length;i++){const a=actual[i+1],r=records[i].after;const ambiguous=r.status==="ambiguous";const normalized=ambiguous?current.prepare(records[i].raw,manifest).normalized:r.address;const lat=ambiguous?null:r.lat,lon=ambiguous?null:r.lon;if(a[0]!==records[i].raw||a[1]!==normalized||!(lat==null?a[2]===""||a[2]==null:Math.abs(Number(a[2])-lat)<1e-9)||!(lon==null?a[3]===""||a[3]==null:Math.abs(Number(a[3])-lon)<1e-9))differences++}
  summary[ext]={headers:actual[0],columns:4,rows:actual.length-1,engineOutputDifferences:differences,status:await page.locator("#batch-status").textContent()};
  await page.screenshot({path:root+"/batch-"+ext+".png",fullPage:true});assert.equal(differences,0);
 }
 const sample=records.find(r=>r.after.lat!=null&&r.after.lon!=null&&r.after.status!=="ambiguous");
 assert.ok(sample,"no actual matched address for map test");
 await page.locator("#address").fill(sample.raw);await page.locator("#lookup").click();await page.waitForFunction(()=>!document.getElementById("lookup").disabled);
 assert.ok(await page.locator("#map-panel").isVisible());
 const coords=sample.after.lat+","+sample.after.lon;
 const frame=await page.locator("#mini-map").getAttribute("src"),href=await page.locator("#map").getAttribute("href");
 assert.equal(new URL(frame).searchParams.get("q"),coords);assert.equal(new URL(href).searchParams.get("query"),coords);
 summary.map={iframeUrl:frame,externalLink:href,actualCoordinatesVerified:true};
 // External Google rendering is a separate check; do not confuse an iframe URL with rendered imagery.
 await page.waitForTimeout(4000);const mapFrame=page.frames().find(f=>f.url().includes("maps.google."));
 summary.map.frameUrl=mapFrame?.url()||null;
 await page.screenshot({path:root+"/single-map.png",fullPage:true});
}finally{
 await browser?.close();server?.kill();writeFileSync(root+"/summary.json",JSON.stringify(summary,null,2));writeFileSync(root+"/results.json",JSON.stringify(records,null,2));console.log("DIRTY_ADDRESS_AUDIT "+JSON.stringify(summary));
}
