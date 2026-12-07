import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {prepare,match} from "../web/engine.mjs";
const admin=JSON.parse(readFileSync("_site/data/admin.json","utf8"));
const meta={admin,total:0,cities:{},sources:[]};
assert.equal(Object.keys(admin.districts).length,22);
assert.ok(Object.keys(admin.villages).length>4000);
const cases=[
 ["南區台中路100號","臺中市南區台中路100號"],
 ["臺南市文成路765號","臺南市北區文成路765號"],
 ["將軍區西甲里西華1之1號","臺南市將軍區西甲里西華1之1號"],
 ["南區中山路100號",null],
 ["臺南市北區文成路765號","臺南市北區文成路765號"],
 ["將軍區西甲里西華1之1號四F之一","臺南市將軍區西甲里西華1之1號4樓之1"]
];
for(const [raw,expected] of cases){
 const p=prepare(raw,meta),r=match(p,[],meta);
 if(expected!==null)assert.equal(r.address,expected,raw);
 else assert.ok(!p.completed,"ambiguous road must not be arbitrarily assigned");
 assert.equal(r.latitude,null);assert.equal(r.longitude,null);
 console.log("ADMIN_TEXT_CASE",JSON.stringify({raw,address:r.address,status:r.status,warning:r.warning}));
}
