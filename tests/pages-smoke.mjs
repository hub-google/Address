import { chromium } from "playwright";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {spawn} from "node:child_process";
const url=process.env.SITE_URL?process.env.SITE_URL.replace(/\/$/,"")+"/":"http://127.0.0.1:8765/";
const server=process.env.SITE_URL?null:spawn("python",["-m","http.server","8765","--bind","127.0.0.1","--directory","_site"],{stdio:"ignore"});
let browser;
try{
  let manifest;
  for(let i=0;i<60;i++){try{const res=await fetch(url+"data/manifest.json",{cache:"no-store"});if(res.ok){manifest=await res.json();break}}catch{}await new Promise(r=>setTimeout(r,1000))}
  assert.ok(manifest?.total>0,"actual site must have data");assert.ok(manifest.cities["臺北市"]>0,"Taipei doorplates required");
  browser=await chromium.launch({headless:true});const page=await browser.newPage({acceptDownloads:true});
  page.on("pageerror",e=>console.error("PAGE_ERROR",e.message));page.on("console",m=>{if(m.type()==="error")console.error("PAGE_CONSOLE",m.text())});
  async function batchDone(){await page.waitForFunction(()=>!document.getElementById("batch").disabled);const status=await page.locator("#batch-status").textContent();console.log("BATCH_STATUS",status);assert.ok(await page.locator("#exports").isVisible(),status);assert.match(status,/匹配 1 筆/)}
  await page.goto(url);await page.locator("#example").waitFor({state:"visible"});
  await page.locator("#example").click();await page.waitForFunction(()=>document.getElementById("single-status").textContent==="已確認門牌");
  const address=await page.locator("#normalized").textContent(),lon=Number(await page.locator("#longitude").textContent()),lat=Number(await page.locator("#latitude").textContent());assert.equal(address,manifest.example);assert.ok(lon>117&&lon<123&&lat>20&&lat<27);
  await page.locator("#file").setInputFiles({name:"actual.csv",mimeType:"text/csv",buffer:Buffer.from("\ufeff地址\r\n"+manifest.example+"\r\n")});await page.locator("#batch").click();await batchDone();
  const dl=page.waitForEvent("download");await page.locator("#excel").click();const d=await dl;const path=await d.path();assert.ok(path);
  const workbook=await page.evaluate(bytes=>{return import("./vendor/xlsx.mjs").then(XLSX=>{const w=XLSX.read(new Uint8Array(bytes),{type:"array"});return XLSX.utils.sheet_to_json(w.Sheets[w.SheetNames[0]],{header:1})})},Array.from(readFileSync(path)));assert.deepEqual(workbook[0],["地址","正規化後地址","經度","緯度"]);assert.equal(workbook[1][1],address);assert.equal(workbook[1][2],lon);assert.equal(workbook[1][3],lat);
  await page.locator("#file").setInputFiles({name:"four-columns.xlsx",mimeType:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buffer:readFileSync(path)}); // output has four columns; should reject as new one-column input
  await page.locator("#batch").click();await page.waitForFunction(()=>document.getElementById("batch-status").textContent.includes("一欄"));
  const bytes=await page.evaluate(async()=>{const XLSX=await import("./vendor/xlsx.mjs");const w=XLSX.utils.book_new();XLSX.utils.book_append_sheet(w,XLSX.utils.aoa_to_sheet([["地址"],[document.getElementById("normalized").textContent]]),"地址");return Array.from(new Uint8Array(XLSX.write(w,{type:"array",bookType:"xlsx"})))});
  await page.locator("#file").setInputFiles({name:"actual.xlsx",mimeType:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buffer:Buffer.from(bytes)});await page.locator("#batch").click();await batchDone();
  const csv=page.waitForEvent("download");await page.locator("#csv").click();const csvPath=await (await csv).path();const text=readFileSync(csvPath,"utf8");assert.ok(text.includes('"地址","正規化後地址","經度","緯度"'));assert.ok(text.includes(address));assert.ok(text.includes(String(lon)));assert.ok(text.includes(String(lat)));
  await page.locator("#address").fill("台北市信義區市府路一號四F之一");await page.locator("#lookup").click();await page.waitForFunction(()=>!document.getElementById("lookup").disabled);assert.equal(await page.locator("#normalized").textContent(),"臺北市信義區市府路1號4樓之1");assert.equal(await page.locator("#single-status").textContent(),"已確認門牌");console.log("TAIPEI_FLOOR_BROWSER_VERIFIED");
  console.log("REAL_BROWSER_VERIFIED "+JSON.stringify({address,longitude:lon,latitude:lat,csv:text,total:manifest.total}));
}finally{await browser?.close();server?.kill()}
