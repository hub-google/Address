import assert from "node:assert/strict";
import {prepare} from "../web/engine.mjs";
for(const raw of ["北市信義區市府路一號四F之一","台北市信義區市府路1號4F-1","臺北市信義區市府路1號四樓之一"]){
 const p=prepare(raw);assert.equal(p.valid,true);assert.equal(p.base,"臺北市信義區市府路1號");assert.equal(p.normalized,"臺北市信義區市府路1號4樓之1");
}
for(const raw of ["臺北市信義區市府路1號地下室壹層之１","臺北市信義區市府路1號地下一層之一"]){const p=prepare(raw);assert.ok(p.valid);assert.equal(p.normalized,"臺北市信義區市府路1號地下1樓之1")}
assert.equal(prepare("臺北市信義區市府路1號之2").base,"臺北市信義區市府路1之2號");
console.log("FLOOR_PARSER_VERIFIED");
const fictional="臺北市大安區測試路12號";
for (const raw of ["B2F-3","（Ｂ二樓之三）","地下2樓之3"]){
 const p=prepare(fictional+raw);
 assert.equal(p.base,fictional);
 assert.equal(p.normalized,fictional+"地下2樓之3");
 assert.equal(prepare(p.normalized).normalized,p.normalized);
}
const list=prepare(fictional+"三、五、七樓");
assert.equal(list.base,fictional);
assert.equal(list.normalized,fictional+"3樓、5樓、7樓");
assert.equal(prepare(list.normalized).normalized,list.normalized);
for (const raw of ["B2-3","B0F-2","3樓之2、5樓","3樓、地下1樓"]){
 const p=prepare(fictional+raw);
 assert.notEqual(p.base,fictional);
 assert.equal(p.normalized,fictional+raw);
}

// Synthetic, previously unseen complex text; lookup fields remain untouched.
for (const [raw,want] of [["12號3F(備註)","12號3樓(備註)"],["12號B2樓(商場)","12號地下2樓(商場)"],["12號(1樓、2樓)","12號1樓、2樓"],["12號1~3樓(備註)","12號1樓至3樓(備註)"],["12號1樓及2樓(備註)","12號1樓、2樓(備註)"],["12號二、四、六樓(備註)","12號2樓、4樓、6樓(備註)"],["12,14號","12、14號"],["12-1、12-2號","12之1、12之2號"],["12號14號","12號、14號"],["12號(3號店鋪)","12號(3號店鋪)"],["12號3樓之2、5樓","12號3樓之2、5樓"],["12號B2-3","12號B2-3"],["12號B0F-2","12號B0F-2"],["12號3樓、地下1樓","12號3樓、地下1樓"],["12之1、2、3號","12之1、2、3號"],["12號(未完備註","12號(未完備註"],["12號1樓(備註3F)","12號1樓(備註3F)"]]){
 const p=prepare("臺北市大安區測試路"+raw);
 assert.equal(p.normalized,"臺北市大安區測試路"+want);
 assert.equal(prepare(p.normalized).normalized,p.normalized);
}
console.log("COMPLEX_TEXT_FORMAT_VERIFIED");

for (const [raw,want] of [["52,52-2號1~3樓","52、52之2號1樓至3樓"],["52號.53號.54號","52號、53號、54號"],["52之1、2、3號","52之1、2、3號"],["52號(3樓)","52號3樓"],["52號1F(測試商場)","52號1樓(測試商場)"],["52號2至4樓","52號2樓至4樓"],["52號1、3、5樓(測試商場)","52號1樓、3樓、5樓(測試商場)"],["52號(備註)","52號(備註)"]]){
 const p=prepare("臺北市大安區測試路"+raw);
 assert.equal(p.normalized,"臺北市大安區測試路"+want);
 assert.equal(prepare(p.normalized).normalized,p.normalized);
}
console.log("COMPLEX_TEXT_ROUND2_VERIFIED");

for (const [raw,want] of [["21號及23號1樓","21號、23號1樓"],["31號2至4樓、33號5樓","31號2樓至4樓、33號5樓"],["37號2樓3樓","37號2樓、3樓"],["41號3樓之2、之4","41號3樓之2、3樓之4"],["43號B2F-櫃位","43號地下2樓-櫃位"],["47號B2樓(店鋪)","47號地下2樓(店鋪)"],["49號(一樓展區)","49號(一樓展區)"],["51號、2樓、3樓","51號2樓、3樓"]]){
 const p=prepare("臺北市大安區測試路"+raw);
 assert.equal(p.normalized,"臺北市大安區測試路"+want);
 assert.equal(prepare(p.normalized).normalized,p.normalized);
}
console.log("COMPLEX_TEXT_ROUND3_VERIFIED");
