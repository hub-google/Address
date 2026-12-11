import {chromium} from "playwright";
import {readFileSync,writeFileSync,mkdirSync} from "node:fs";
import assert from "node:assert/strict";
import * as X from "../_site/vendor/xlsx.mjs";
const root="tests/fixtures", out="test-evidence-real";mkdirSync(out,{recursive:true});
const book=X.read(readFileSync(root+"/real-address-1000.xlsx"),{type:"buffer"});
const input=X.utils.sheet_to_json(book.Sheets["地址"],{header:1,defval:""});
assert.equal(input.length,1001);assert.deepEqual(input[0],["地址"]);
const browser=await chromium.launch({headless:true});
try{
 const page=await browser.newPage({acceptDownloads:true});
 const url=process.env.SITE_URL||"https://lab-google.github.io/Address/";
 await page.goto(url);await page.locator('#coverage[data-ready="true"]').waitFor({timeout:90000});
 await page.locator("#file").setInputFiles(root+"/real-address-1000.xlsx");await page.locator("#batch").click();
 await page.waitForFunction(()=>!document.getElementById("batch").disabled,null,{timeout:900000});
 assert.ok(await page.locator("#exports").isVisible(),await page.locator("#batch-status").textContent());
 const [download]=await Promise.all([page.waitForEvent("download",{timeout:120000}),page.locator("#excel").click()]);
 const output=out+"/real-address-1000-output.xlsx";await download.saveAs(output);
 const w=X.read(readFileSync(output),{type:"buffer"}),rows=X.utils.sheet_to_json(w.Sheets["地址"],{header:1,defval:""});
 assert.equal(rows.length,1001);assert.deepEqual(rows[0],["地址","正規化後地址","緯度","經度"]);
 assert.ok(rows.every((r,i)=>r.length===4&&r[0]===input[i][0]),"original input altered or row order changed");
 const records=rows.slice(1);const withCoords=records.filter(r=>r[2]!==""&&r[3]!==""&&Number.isFinite(Number(r[2]))&&Number.isFinite(Number(r[3]))).length;
 const summary={site:url,total:1000,withCoordinates:withCoords,withoutCoordinates:1000-withCoords,changedText:records.filter(r=>r[0]!==r[1]).length,uiStatus:await page.locator("#batch-status").textContent(),accuracy:"未獨立核對；座標有值不代表正確"};
 await page.screenshot({path:out+"/batch-1000.png",fullPage:true});writeFileSync(out+"/summary.json",JSON.stringify(summary,null,2));console.log("REAL_1000_BROWSER "+JSON.stringify(summary));
}finally{await browser.close()}
