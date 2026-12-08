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
