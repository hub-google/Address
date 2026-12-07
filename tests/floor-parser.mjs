import assert from "node:assert/strict";
import {prepare} from "../web/engine.mjs";
for(const raw of ["北市信義區市府路一號四F之一","台北市信義區市府路1號4F-1","臺北市信義區市府路1號四樓之一"]){
 const p=prepare(raw);assert.equal(p.valid,true);assert.equal(p.base,"臺北市信義區市府路1號");assert.equal(p.normalized,"臺北市信義區市府路1號4樓之1");
}
for(const raw of ["臺北市信義區市府路1號地下室壹層之１","臺北市信義區市府路1號地下一層之一"]){const p=prepare(raw);assert.ok(p.valid);assert.equal(p.normalized,"臺北市信義區市府路1號地下1樓之1")}
assert.equal(prepare("臺北市信義區市府路1號之2").base,"臺北市信義區市府路1號之2");
console.log("FLOOR_PARSER_VERIFIED");
