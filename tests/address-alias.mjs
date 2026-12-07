import assert from "node:assert/strict";
import {prepare,bucket,matchWithAliases,queryBuckets} from "../web/engine.mjs";
const meta={alias_index:true,total:2,cities:{"臺東縣":2},sources:[{name:"test"}],admin:{districts:{"臺東縣":["測試鄉"]},villages:{"甲村":["臺東縣測試鄉"],"乙村":["臺東縣測試鄉"]},roads:{},road_spellings:{}}};
const rows=[["測試路1號","臺東縣測試鄉測試路1號",121,22,0],["測試路2號","臺東縣測試鄉測試路2號",121.00001,22,0]];
const get=k=>rows.filter(r=>bucket(r[0])===k);
let p=prepare("臺東縣測試鄉甲村3鄰測試路1號",meta),r=matchWithAliases(p,get,meta);
assert.equal(r.latitude,22);assert.equal(r.address,p.normalized);
p=prepare("臺東縣測試鄉測試路1、2號",meta);r=matchWithAliases(p,get,meta);
assert.equal(r.latitude,22);assert.equal(r.address,p.normalized);assert.match(r.warning,/第一個門牌/);assert.ok(queryBuckets(p,meta).includes(bucket("測試路2號")));
p=prepare("臺東縣測試鄉測試路1、3號",meta);assert.equal(matchWithAliases(p,get,meta).latitude,null);
const conflict=[["測試路1號","臺東縣測試鄉乙村測試路1號",121,22,0,"乙村測試路1號"]];
p=prepare("臺東縣測試鄉甲村測試路1號",meta);assert.equal(matchWithAliases(p,k=>conflict.filter(r=>bucket(r[0])===k),meta).latitude,null);
console.log("ALIAS_RULES_VERIFIED");

const mixedMeta={alias_index:true,total:4,cities:{"臺中市":4},sources:[{name:"test"}],admin:{districts:{"臺中市":["甲區","乙區"]},villages:{"甲里":["臺中市甲區"],"乙里":["臺中市乙區"]},roads:{"中正路":["臺中市甲區","臺中市乙區"]},road_spellings:{}}};
const mixedRows=[
 ["中正路1號","臺中市甲區中正路1號",120.5,24.1,0],
 ["中正路1號","臺中市乙區乙里中正路1號",120.5,24.1,0,"乙里中正路1號"],
 ["中正路2號","臺中市乙區乙里中正路2號",120.6,24.2,0,"乙里中正路2號"],
 ["中正路3號","臺中市甲區中正路3號",120.7,24.3,0]
];
const mg=k=>mixedRows.filter(r=>bucket(r[0])===k);
p=prepare("臺中市中正路1號",mixedMeta);r=matchWithAliases(p,mg,mixedMeta);
assert.equal(r.status,"ambiguous");assert.equal(r.latitude,null);assert.equal(r.candidates.length,2);
p=prepare("臺中市中正路2號",mixedMeta);r=matchWithAliases(p,mg,mixedMeta);
assert.equal(r.status,"inferred");assert.equal(r.address,"臺中市乙區乙里中正路2號");
p=prepare("臺中市甲區中正路1號",mixedMeta);r=matchWithAliases(p,mg,mixedMeta);
assert.equal(r.status,"matched");assert.equal(r.latitude,24.1);
console.log("INCOMPLETE_ALIAS_CONFLICT_RULES_VERIFIED");

import {match} from "../web/engine.mjs";
const samePointDifferentAddresses=[
 ["和平路1號","臺北市大安區和平路1號",121.5,25.1,0],
 ["和平路1號","臺北市中正區和平路1號",121.5,25.1,0]
];
const ambiguousMeta={total:2,cities:{"臺北市":2},sources:[{name:"test"}]};
let raw=prepare("臺北市和平路1號"),candidate=match(raw,samePointDifferentAddresses,ambiguousMeta);
assert.equal(candidate.status,"ambiguous");
assert.equal(candidate.latitude,null);
assert.equal(candidate.longitude,null);
assert.equal(candidate.candidates.length,2,"same coordinates never prove same address");
const conflictingSources=[
 ["和平路1號","臺北市大安區和平路1號",121.5,25.1,0],
 ["和平路1號","臺北市大安區和平路1號",121.52,25.11,0]
];
raw=prepare("臺北市大安區和平路1號");
candidate=match(raw,conflictingSources,ambiguousMeta);
assert.equal(candidate.status,"ambiguous");
assert.equal(candidate.latitude,null);
assert.equal(candidate.longitude,null);
assert.equal(candidate.candidates.length,2,"conflicting official points need review");
console.log("AMBIGUOUS_COORDINATES_WITHHELD_VERIFIED");

import {reviewCoordinate,coordinateKey} from "../web/engine.mjs";
const flagged=new Set([coordinateKey(24.99999991,121.12345678)]);
const location={address:"測試門牌",latitude:24.99999991,longitude:121.12345678,status:"matched"};
const unsafe=reviewCoordinate(location,flagged);
assert.equal(unsafe.status,"coordinate_review");
assert.equal(unsafe.latitude,null);
assert.equal(unsafe.longitude,null);
assert.match(unsafe.warning,/250公尺/);
assert.equal(reviewCoordinate({...location,latitude:25.12345678},flagged).status,"matched");
console.log("OUTSIDE_BOUNDARY_COORDINATE_SAFETY_VERIFIED");
