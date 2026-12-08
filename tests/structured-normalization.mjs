import assert from "node:assert/strict";
import {prepare,match,matchWithAliases,bucket,multiParts} from "../web/engine.mjs";
// Deliberately fictional street names and independent generated numbers.
// No real test-case answer or source fixture participates in runtime code.
const city="臺北市",district="信義區",prefix=city+district,road="測試路";
const meta={total:1,cities:{[city]:1},sources:[],alias_index:true,admin:{districts:{[city]:[district,"大安區"],"新北市":["板橋區"]},roads:{[road]:[prefix],"信義區測試街":[prefix]},villages:{},postal_districts:{"110":[prefix],"106":[city+"大安區"]}}};
for(let n=11;n<=49;n++){
 const canonical=prefix+road+n+"之3號2樓";
 for(const raw of [prefix+prefix+road+n+"-3號(2樓)",prefix+"110"+district+road+n+"之3號（二樓）",prefix+city+road+n+"之3號(2F)",prefix+district+road+n+"之3號2樓"]){
  const p=prepare(raw,meta);assert.equal(p.normalized,canonical,raw);assert.equal(prepare(p.normalized,meta).normalized,p.normalized);assert.ok(p.valid);
 }
 const expected=prefix+road+n+"之3號";
 for(const raw of [prefix+road+n+"號之3",prefix+road+n+"號-3",prefix+road+n+"—3號"]){assert.equal(prepare(raw,meta).normalized,expected,raw)}
}
assert.equal(prepare(prefix+road+"五七之二號",meta).normalized,prefix+road+"57之2號");
assert.equal(prepare(prefix+road+"一○號",meta).normalized,prefix+road+"10號");
assert.equal(prepare(prefix+"信義區測試街1號",meta).normalized,prefix+"信義區測試街1號");
assert.equal(prepare(prefix+"106"+district+road+"1號",meta).normalized,prefix+"106"+district+road+"1號","do not delete inconsistent postal digits");
const conflict=prepare(prefix+"新北市板橋區"+road+"1號",meta);
assert.equal(conflict.valid,false);assert.equal(conflict.adminConflict,true);assert.equal(multiParts(conflict,meta).length,0);assert.match(match(conflict,[],meta).warning,/矛盾/);
const note=prepare(prefix+road+"19號(商場)",meta);
assert.equal(note.normalized,prefix+road+"19號(商場)");assert.equal(note.textStructure.kind,"has_notes");assert.deepEqual(note.textStructure.notes,["商場"]);
assert.equal(prepare(prefix+road+"11、12號",meta).textStructure.kind,"multiple_doors");
assert.equal(prepare(prefix+road+"11號1、2樓",meta).textStructure.kind,"multiple_floors");
assert.equal(prepare(prefix+road,meta).textStructure.kind,"missing_door");
console.log("STRUCTURED_NORMALIZATION_VERIFIED");
