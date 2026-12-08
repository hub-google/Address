import assert from "node:assert/strict";
import {prepare,matchWithAliases} from "../web/engine.mjs";
const admin={districts:{"新竹縣":["竹東鎮","新豐鄉"],"臺中市":["東勢區","西區"]},villages:{},roads:{"中興路三段":["新竹縣竹東鎮"],"中興路":["新竹縣新豐鄉"],"中山路":["臺中市東勢區","臺中市西區"]}};
const meta={admin,total:1,cities:{"新竹縣":1,"臺中市":1},sources:[],alias_index:true};
for(const raw of ["新竹縣中興路三段97號","新竹縣中興路３段97號"]){
 const r=matchWithAliases(prepare(raw,meta),()=>[],meta);
 assert.equal(r.address,"新竹縣竹東鎮中興路三段97號");
 assert.equal(r.status,"normalized_only");
 assert.equal(r.latitude,null);
 assert.equal(r.longitude,null);
}
const missing=prepare("新竹縣中興路四段97號",meta);
assert.equal(missing.completed,false,"must not match a shorter road and invent a district");
const multi=prepare("臺中市中山路43號",meta);
assert.equal(multi.completed,false,"must not select one of multiple districts");
const supplemental={...meta,admin:{...admin,roads:{"中興路":["新竹縣新豐鄉"]},doorplate_roads:{"中興路三段":["新竹縣竹東鎮"]}}};
const recovered=matchWithAliases(prepare("新竹縣中興路三段97號",supplemental),()=>[],supplemental);
assert.equal(recovered.address,"新竹縣竹東鎮中興路三段97號");
assert.equal(recovered.latitude,null);
assert.equal(recovered.status,"normalized_only");
const conflicting={...supplemental,admin:{...supplemental.admin,doorplate_roads:{"中興路三段":["新竹縣竹東鎮","新竹縣新豐鄉"]}}};
assert.equal(prepare("新竹縣中興路三段97號",conflicting).completed,false);
const priority={...meta,admin:{districts:{"雲林縣":["四湖鄉"],"臺中市":["西屯區","西區"]},villages:{},roads:{"砂崙脚路":["雲林縣四湖鄉"],"臺灣大道":["臺中市西屯區","臺中市西區"]},road_spellings:{"臺灣大道":{"臺中市西屯區":"臺灣大道"}},postal_road_aliases:{"砂崙腳路":{"雲林縣四湖鄉":"砂崙脚路"}},doorplate_roads:{"砂崙腳路":["雲林縣四湖鄉"],"臺灣大道四段":["臺中市西屯區"]}}};
assert.equal(prepare("雲林縣四湖鄉砂崙腳路1號",priority).normalized,"雲林縣四湖鄉砂崙脚路1號");
assert.equal(prepare("臺中市西屯區台灣大道四段2147號",priority).normalized,"臺中市西屯區臺灣大道四段2147號");
console.log("ROAD_COMPLETION_TESTS_PASSED");
