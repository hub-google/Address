import { chromium } from "playwright";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {spawn} from "node:child_process";
import {gunzipSync} from "node:zlib";
import {prepare,bucket} from "../web/engine.mjs";
const url=process.env.SITE_URL?process.env.SITE_URL.replace(/\/$/,"")+"/":"http://127.0.0.1:8765/";
const server=process.env.SITE_URL?null:spawn("python",["-m","http.server","8765","--bind","127.0.0.1","--directory","_site"],{stdio:"ignore"});
let browser;
try{
  let manifest;
  for(let i=0;i<60;i++){try{const res=await fetch(url+"data/manifest.json",{cache:"no-store"});if(res.ok){manifest=await res.json();break}}catch{}await new Promise(r=>setTimeout(r,1000))}
  assert.ok(manifest?.total>0,"actual site must have data");assert.ok(manifest.cities["臺北市"]>0,"Taipei doorplates required");
  // Select an actual unambiguous Taipei doorplate from the built index.
  let sample;
  for(const k of manifest.buckets){
    const res=await fetch(url+"data/"+manifest.revision+"/"+k+".json.gz");assert.ok(res.ok);
    const b=Buffer.from(await res.arrayBuffer());const rows=JSON.parse(b[0]===31&&b[1]===139?gunzipSync(b).toString("utf8"):b.toString("utf8"));
    const groups=new Map();for(const r of rows){if(!groups.has(r[1]))groups.set(r[1],[]);groups.get(r[1]).push(r)}
    sample=[...groups.values()].find(g=>{const r=g[0],p=prepare(r[1]);return r[1].startsWith("臺北市")&&p.district&&rows.filter(x=>x[0]===r[0]&&x[1].startsWith("臺北市")).every(x=>x[1]===r[1]&&x[2]===r[2]&&x[3]===r[3])&&p.valid&&p.base===r[1]&&p.body===r[0]&&bucket(p.body)===k&&new Set(g.map(x=>JSON.stringify(x.slice(2,4)))).size===1})?.[0];
    if(sample)break;
  }
  assert.ok(sample,"no real Taipei sample");
  const sampleAddress=sample[1];
  browser=await chromium.launch({headless:true});const page=await browser.newPage({acceptDownloads:true});
  page.on("pageerror",e=>console.error("PAGE_ERROR",e.message));page.on("console",m=>{if(m.type()==="error")console.error("PAGE_CONSOLE",m.text())});
  async function batchDone(){await page.waitForFunction(()=>!document.getElementById("batch").disabled);const status=await page.locator("#batch-status").textContent();console.log("BATCH_STATUS",status);assert.ok(await page.locator("#exports").isVisible(),status);assert.match(status,/匹配 1 筆/)}
  await page.goto(url);assert.deepEqual(await page.locator("#single-result dt").allTextContents(),["正規化後地址","緯度","經度"]);assert.deepEqual(await page.locator("thead th").allTextContents(),["地址","正規化後地址","緯度","經度"]);await page.locator('#coverage[data-ready="true"]').waitFor();assert.equal(await page.locator("#example").count(),0);assert.equal(await page.getByText("載入真實門牌範例",{exact:true}).count(),0);
  await page.locator("#address").fill(sampleAddress);await page.locator("#lookup").click();await page.waitForFunction(()=>document.getElementById("single-status").textContent==="已確認門牌");
  const address=await page.locator("#normalized").textContent(),lon=Number(await page.locator("#longitude").textContent()),lat=Number(await page.locator("#latitude").textContent());assert.equal(address,sampleAddress);assert.ok(Math.abs(lon-sample[2])<1e-10&&Math.abs(lat-sample[3])<1e-10);
  await page.locator("#file").setInputFiles({name:"actual.csv",mimeType:"text/csv",buffer:Buffer.from("\ufeff地址\r\n"+sampleAddress+"\r\n")});await page.locator("#batch").click();await batchDone();
  const dl=page.waitForEvent("download");await page.locator("#excel").click();const d=await dl;const path=await d.path();assert.ok(path);
  const workbook=await page.evaluate(bytes=>{return import("./vendor/xlsx.mjs").then(XLSX=>{const w=XLSX.read(new Uint8Array(bytes),{type:"array"});return XLSX.utils.sheet_to_json(w.Sheets[w.SheetNames[0]],{header:1})})},Array.from(readFileSync(path)));assert.deepEqual(workbook[0],["地址","正規化後地址","緯度","經度"]);assert.equal(workbook[1][1],address);assert.equal(workbook[1][2],lat);assert.equal(workbook[1][3],lon);
  await page.locator("#file").setInputFiles({name:"four-columns.xlsx",mimeType:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buffer:readFileSync(path)}); // output has four columns; should reject as new one-column input
  await page.locator("#batch").click();await page.waitForFunction(()=>document.getElementById("batch-status").textContent.includes("一欄"));
  const bytes=await page.evaluate(async()=>{const XLSX=await import("./vendor/xlsx.mjs");const w=XLSX.utils.book_new();XLSX.utils.book_append_sheet(w,XLSX.utils.aoa_to_sheet([["地址"],[document.getElementById("normalized").textContent]]),"地址");return Array.from(new Uint8Array(XLSX.write(w,{type:"array",bookType:"xlsx"})))});
  await page.locator("#file").setInputFiles({name:"actual.xlsx",mimeType:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buffer:Buffer.from(bytes)});await page.locator("#batch").click();await batchDone();
  const csv=page.waitForEvent("download");await page.locator("#csv").click();const csvPath=await (await csv).path();const text=readFileSync(csvPath,"utf8");assert.ok(text.includes('"地址","正規化後地址","緯度","經度"'));assert.ok(text.includes(address));assert.ok(text.includes('"'+String(lat)+'","'+String(lon)+'"'));
  await page.locator("#address").fill(sampleAddress.replace(/^臺/,"台").replace(/[0-9]/g,n=>String.fromCharCode(n.charCodeAt(0)+0xfee0))+"四F之一");await page.locator("#lookup").click();await page.waitForFunction(()=>!document.getElementById("lookup").disabled);assert.equal(await page.locator("#normalized").textContent(),sampleAddress+"4樓之1");assert.equal(await page.locator("#single-status").textContent(),"已確認門牌");assert.ok(Math.abs(Number(await page.locator("#longitude").textContent())-sample[2])<1e-10);assert.ok(Math.abs(Number(await page.locator("#latitude").textContent())-sample[3])<1e-10);console.log("TAIPEI_FLOOR_BROWSER_VERIFIED");
  const parsed=prepare(sampleAddress);await page.locator("#address").fill(parsed.city+parsed.body+"四F之一");await page.locator("#lookup").click();await page.waitForFunction(()=>!document.getElementById("lookup").disabled);assert.equal(await page.locator("#normalized").textContent(),sampleAddress+"4樓之1");assert.equal(await page.locator("#single-status").textContent(),"已補全地址");assert.ok(await page.locator("#warning").isVisible());assert.ok(Math.abs(Number(await page.locator("#latitude").textContent())-sample[3])<1e-10);assert.ok(Math.abs(Number(await page.locator("#longitude").textContent())-sample[2])<1e-10);console.log("REAL_INCOMPLETE_ADDRESS_VERIFIED");
  console.log("REAL_BROWSER_VERIFIED "+JSON.stringify({address,longitude:lon,latitude:lat,csv:text,total:manifest.total}));
}finally{await browser?.close();server?.kill()}
