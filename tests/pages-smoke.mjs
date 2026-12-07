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
  assert.ok(manifest?.total>0,"actual site must have data");
  browser=await chromium.launch({headless:true});const page=await browser.newPage({acceptDownloads:true});
  await page.goto(url);await page.locator("#example").waitFor({state:"visible"});
  await page.locator("#example").click();await page.waitForFunction(()=>document.getElementById("single-status").textContent==="已確認門牌");
  const address=await page.locator("#normalized").textContent(),lon=Number(await page.locator("#longitude").textContent()),lat=Number(await page.locator("#latitude").textContent());assert.equal(address,manifest.example);assert.ok(lon>117&&lon<123&&lat>20&&lat<27);
  await page.locator("#file").setInputFiles({name:"actual.csv",mimeType:"text/csv",buffer:Buffer.from("\ufeff地址\r\n"+manifest.example+"\r\n")});await page.locator("#batch").click();await page.locator("#exports").waitFor({state:"visible"});assert.match(await page.locator("#batch-status").textContent(),/匹配 1 筆/);
  const dl=page.waitForEvent("download");await page.locator("#excel").click();const d=await dl;const path=await d.path();assert.ok(path);
  await page.locator("#file").setInputFiles({name:"four-columns.xlsx",mimeType:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buffer:readFileSync(path)}); // output has four columns; should reject as new one-column input
  await page.locator("#batch").click();await page.waitForFunction(()=>document.getElementById("batch-status").textContent.includes("一欄"));
  const bytes=await page.evaluate(()=>{const w=XLSX.utils.book_new();XLSX.utils.book_append_sheet(w,XLSX.utils.aoa_to_sheet([["地址"],[document.getElementById("normalized").textContent]]),"地址");return Array.from(new Uint8Array(XLSX.write(w,{type:"array",bookType:"xlsx"})))});
  await page.locator("#file").setInputFiles({name:"actual.xlsx",mimeType:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buffer:Buffer.from(bytes)});await page.locator("#batch").click();await page.locator("#exports").waitFor({state:"visible"});assert.match(await page.locator("#batch-status").textContent(),/匹配 1 筆/);
  const csv=page.waitForEvent("download");await page.locator("#csv").click();const csvPath=await (await csv).path();const text=readFileSync(csvPath,"utf8");assert.ok(text.includes('"地址","正規化後地址","經度","緯度"'));assert.ok(text.includes(address));assert.ok(text.includes(String(lon)));assert.ok(text.includes(String(lat)));
  console.log("REAL_BROWSER_VERIFIED "+JSON.stringify({address,longitude:lon,latitude:lat,csv:text,total:manifest.total}));
}finally{await browser?.close();server?.kill()}
