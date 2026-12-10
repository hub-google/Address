export const CITIES="臺北市 新北市 桃園市 臺中市 臺南市 高雄市 基隆市 新竹市 嘉義市 新竹縣 苗栗縣 彰化縣 南投縣 雲林縣 嘉義縣 屏東縣 宜蘭縣 花蓮縣 臺東縣 澎湖縣 金門縣 連江縣".split(" ");
const aliases=Object.fromEntries(CITIES.flatMap(c=>[[c,c],[c.replace("臺","台"),c]]));
Object.assign(aliases,{"北市":"臺北市","新北":"新北市","中市":"臺中市","南市":"臺南市","高市":"高雄市","桃市":"桃園市","台北":"臺北市","臺北":"臺北市"});
const CN="零一二三四五六七八九";
const old=Object.entries({"台北縣":"新北市","臺北縣":"新北市","桃園縣":"桃園市","台中縣":"臺中市","臺中縣":"臺中市","台南縣":"臺南市","臺南縣":"臺南市","高雄縣":"高雄市"});
const formerDistricts={"新北市":"板橋市 三重市 中和市 永和市 新莊市 新店市 土城市 蘆洲市 汐止市 樹林市 三峽鎮 淡水鎮 瑞芳鎮 鶯歌鎮 五股鄉 泰山鄉 林口鄉 深坑鄉 石碇鄉 坪林鄉 三芝鄉 石門鄉 八里鄉 平溪鄉 雙溪鄉 貢寮鄉 金山鄉 萬里鄉 烏來鄉","桃園市":"桃園市 中壢市 平鎮市 八德市 楊梅市 蘆竹市 大溪鎮 龜山鄉 大園鄉 觀音鄉 新屋鄉 龍潭鄉 復興鄉"};
function number(s){s=s.replaceAll("○","零").replaceAll("〇","零").replaceAll("兩","二").replace(/[壹貳參肆伍陸柒捌玖拾佰仟]/g,c=>"一二三四五六七八九十百千"["壹貳參肆伍陸柒捌玖拾佰仟".indexOf(c)]);if(!/[十百千]/.test(s))return String(Number([...s].map(x=>CN.includes(x)?CN.indexOf(x):x).join("")));if(/\d/.test(s))return null;let total=0,d=0;for(const c of s){if(CN.includes(c))d=CN.indexOf(c);else{total+=(d||1)*({"十":10,"百":100,"千":1000}[c]);d=0}}return String(total+d)}
// Normalize only explicit structural tokens; do not discard notes or guess missing units.
const ADDRESS_NUMBER="[零〇○一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+";
function addressNumber(v){const n=number(v.replaceAll("○","零"));return n!==null&&/^\d+$/.test(n)&&Number.isSafeInteger(Number(n))?n:null}
const BASEMENT_SHORT="[bB]("+ADDRESS_NUMBER+")";
const BASEMENT_MARKED=BASEMENT_SHORT+"(?:[fF樓])(?:[之\\-]("+ADDRESS_NUMBER+"))?";
const BASEMENT_SHORT_SUFFIX=new RegExp("(號(?:之\\d+)?)(?:"+BASEMENT_MARKED+"|"+BASEMENT_SHORT+")$","u");
function normalizeBasementAbbreviation(s){return s.replace(BASEMENT_SHORT_SUFFIX,(match,door,markedFloor,unit,bareFloor)=>{
 const floor=addressNumber(markedFloor??bareFloor),part=unit?addressNumber(unit):null;
 return floor===null||Number(floor)<1||(unit&&(part===null||Number(part)<1))?match:door+"地下"+floor+"樓"+(part?"之"+part:"");
});}
function normalizeDoorSyntax(s){
  // Parentheses are removed only if their entire contents are an explicit floor token.
  const floor=new RegExp("號(?:之[0-9]+)?\\((?:"+ADDRESS_NUMBER+"(?:樓|[fF])(?:[之-]"+ADDRESS_NUMBER+")?|地下"+ADDRESS_NUMBER+"(?:樓|層)|"+BASEMENT_MARKED+"|"+BASEMENT_SHORT+")\\)$","u");
  s=s.replace(floor,m=>m.replace(/[()]/g,""));
  const affix=(m,a,b)=>{const x=addressNumber(a),y=addressNumber(b);return x===null||y===null?m:x+"之"+y+"號"};
  s=s.replace(new RegExp("("+ADDRESS_NUMBER+")[之\\-–—]("+ADDRESS_NUMBER+")號","gu"),affix);
  s=s.replace(new RegExp("("+ADDRESS_NUMBER+")號[之\\-–—]("+ADDRESS_NUMBER+")$","u"),affix);
  return s;
}
export function clean(input){let s=String(input??"").normalize("NFKC").replace(/\s+/gu,"").replace(/^[,，:：;；]+|[.。．,，;；]+$/gu,"").replace(/^(?:地址|住址|通訊地址)[:：]/u,"").replace(/[（(](?:郵遞區號)?\d{3,6}[）)](?=[\u3400-\u9fff])/u,"");s=s.replace(/^\d{3}(?:\d{2,3})?(?=[\u3400-\u9fff])/u,"");for(const [a,b] of old){if(s.startsWith(a)){let tail=s.slice(a.length);for(const d of (formerDistricts[b]||"").split(" ").filter(Boolean)){if(tail.startsWith(d)){tail=d.slice(0,-1)+"區"+tail.slice(d.length);break}}s=b+tail;break}}for(const [a,b] of Object.entries(aliases).sort((a,b)=>b[0].length-a[0].length)){if(s.startsWith(a)){if(["新北","台北","臺北"].includes(a)&&!/^[\u4e00-\u9fff]{1,5}區/.test(s.slice(a.length)))continue;s=b+s.slice(a.length);break}}return normalizeBasementAbbreviation(normalizeDoorSyntax(s).replace(/([零〇○一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+)(段|巷|弄|衖|號|樓|鄰)/g,(m,n,u)=>{const x=number(n);if(x===null||!Number.isFinite(Number(x)))return m;return (u==="段"&&Number(x)>0&&Number(x)<10?CN[Number(x)]:x)+u}).replace(/(號(?:之\d+)?)([零〇一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+)[fF樓](?:[-之]([零〇一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+))?$/g,(m,h,n,sub)=>{const a=number(n),b=sub?number(sub):null;return a===null||(sub&&b===null)?m:h+a+"樓"+(sub?"之"+b:"")}).replace(/(號(?:之\d+)?)地下(?:室)?(?:([零〇一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+)[層樓])?(?:之([零〇一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+))?$/g,(m,h,n,sub)=>{const a=n?number(n):null,b=sub?number(sub):null;return (n&&a===null)||(sub&&b===null)?m:h+"地下"+(n?a+"樓":"室")+(sub?"之"+b:"")}).replace(/(\d+)[-之](\d+)號/g,"$1之$2號").replace(/(號(?:之\d+)?)(\d+)樓[-－](\d+)$/,"$1$2樓之$3"))}
export function parts(s){const city=CITIES.find(c=>s.startsWith(c))||"";const rest=s.slice(city.length);const m=city?new RegExp("^([\\u4e00-\\u9fff]{1,6}?"+(city.endsWith("市")?"區":"[鎮鄉市]")+")(.+)$","u").exec(rest):null;return {city,district:m?m[1]:"",body:m?m[2]:rest}}
// Keep text completion independent of coordinate availability.
function adminKey(s){return s.replaceAll("台","臺")}
// A road prefix must be followed by an actual door/lane token, not another section.
function doorTail(s){return /^(?:臨|附)?\d+(?:之\d+)?(?:[、,，]\d+(?:之\d+)?)*(?:巷|弄|衖|號)/u.test(s)}
// Administrative hierarchy is removed only when the repeated prefix agrees with
// the explicit city/district and, for embedded postal codes, the postal index.
function trimRepeatedAdmin(body,city,district,admin){
  if(!city||!district)return {body,conflict:false};
  const prefix=city+district;
  for(let i=0;i<8;i++){
    const k=adminKey(body);
    const z=/^(\d{3}(?:\d{2,3})?)(?=[\u3400-\u9fff])/u.exec(k);
    if(z&&(admin.postal_districts?.[z[1].slice(0,3)]||[]).includes(prefix)){
      const tail=k.slice(z[0].length);
      if(tail.startsWith(prefix)||tail.startsWith(district)||tail.startsWith(city)){body=body.slice(z[0].length);continue}
    }
    if(k.startsWith(prefix)){body=body.slice(prefix.length);continue}
    if(k.startsWith(city)){
      const tail=k.slice(city.length),other=(admin.districts[city]||[]).find(d=>tail.startsWith(d));
      if(other&&other!==district)return {body,conflict:true};
      body=body.slice(city.length);continue;
    }
    if(k.startsWith(district)){
      // A repeated district could also begin a real official road.
      const sameRoad=Array.from({length:Math.min(40,k.length)},(_,i)=>i+1).some(n=>n>district.length&&doorTail(k.slice(n))&&(admin.roads?.[k.slice(0,n)]||[]).includes(prefix));
      if(sameRoad)break;
      body=body.slice(district.length);continue;
    }
    const differentCity=CITIES.find(c=>c!==city&&k.startsWith(c));
    const differentDistrict=(admin.districts[city]||[]).find(d=>d!==district&&k.startsWith(d));
    if(differentCity||differentDistrict)return {body,conflict:true};
    break;
  }
  return {body,conflict:false};
}
function adminInfo(base,admin,postalCode=""){
  const city=CITIES.find(c=>base.startsWith(c))||"";
  const rest=base.slice(city.length);
  const known=city?(admin.districts[city]||[]):Object.values(admin.districts).flat();
  const district=[...new Set(known)].sort((a,b)=>b.length-a.length).find(d=>adminKey(rest).startsWith(d)&&rest.length>d.length)||"";
  const repeated=trimRepeatedAdmin(rest.slice(district.length),city,district,admin);
  let body=repeated.body;
  if(repeated.conflict)return {city,district,body,base:city+district+body,completed:false,adminCandidates:[],originalIncomplete:false,adminConflict:true};
  const all=[];
  for(const [c,ds] of Object.entries(admin.districts)){
    if(city&&city!==c)continue;
    for(const d of ds){if(district&&district!==d)continue;all.push(c+d)}
  }
  // A road must match its full name, not an arbitrary substring or a shorter road prefix.
  const normalizedBody=adminKey(body);
  const village=[...Object.keys(admin.villages||{})].filter(v=>normalizedBody.startsWith(v)).sort((a,b)=>b.length-a.length)[0]||"";
  const villageMatches=village?(admin.villages[village]||[]):[];
  const roadText=village?normalizedBody.slice(village.length).replace(/^\d+鄰/u,""):normalizedBody;
  let roadMatches=[],roadKey="",postalCorrected=false;
  for(let i=Math.min(roadText.length,40);i>0;i--){
    const tail=roadText.slice(i);
    if(!doorTail(tail))continue;
    if(admin.roads[roadText.slice(0,i)]){
      roadKey=roadText.slice(0,i);
      roadMatches=admin.roads[roadKey];
      break
    }
  }
  const byVillage=villageMatches.length?all.filter(a=>villageMatches.includes(a)):all;
  // Only a district-scoped postal spelling with a single verified target may repair text.
  // A real road in any plausible district takes precedence over a replacement.
  if(!roadMatches.some(prefix=>byVillage.includes(prefix))&&admin.postal_road_aliases){
    for(let i=Math.min(roadText.length,40);i>0;i--){
      if(!doorTail(roadText.slice(i)))continue;
      const mappings=admin.postal_road_aliases[roadText.slice(0,i)];
      if(!mappings)continue;
      const options=Object.entries(mappings).filter(([prefix,target])=>byVillage.includes(prefix)&&(admin.roads[target]||[]).includes(prefix));
      if(options.length===1){
        const [prefix,target]=options[0],offset=body.length-roadText.length;
        body=body.slice(0,offset)+(admin.road_spellings?.[target]?.[prefix]||target)+body.slice(offset+i);
        roadMatches=[prefix];roadKey=target;postalCorrected=true;
      }
      if(options.length)break;
    }
  }
  // Supplemental observed road sections may complete text, but cannot suppress an official postal alias.
  if(!roadMatches.some(prefix=>byVillage.includes(prefix))&&!postalCorrected){
    for(let i=Math.min(roadText.length,40);i>0;i--){
      if(!doorTail(roadText.slice(i)))continue;
      const key=roadText.slice(0,i),observed=admin.doorplate_roads?.[key]||[];
      if(observed.some(prefix=>byVillage.includes(prefix))){roadKey=key;roadMatches=observed;break}
    }
  }
  const byRoad=roadMatches.length?byVillage.filter(a=>roadMatches.includes(a)):byVillage;
  const narrowed=all.length===1?all:byVillage.length===1?byVillage:byRoad;
  // A unique named district is valid even where road/locality information is absent.
  let choices=city&&district?[city+district]:narrowed;
  // Postal sorting codes are not a proof of administrative borders.
  // Only use them as a disambiguation hint for an independently known street/village.
  let postalInferred=false;
  if(choices.length>1&&(roadMatches.length||villageMatches.length)&&postalCode){
    const allowed=admin.postal_districts?.[postalCode]||[];
    const reduced=choices.filter(p=>allowed.includes(p));
    if(reduced.length===1){choices=reduced;postalInferred=true}
  }
  const completed=choices.length===1&&(!city||!district);
  const prefix=choices.length===1?choices[0]:city+district;
  const resolvedCity=CITIES.find(c=>prefix.startsWith(c))||city;
  let official=choices.length===1&&roadKey?admin.road_spellings?.[roadKey]?.[prefix]:null;
  // The national road list often omits sections. Reuse only the verified base spelling,
  // and retain the observed section; never infer a district from a shorter road name.
  if(!official&&choices.length===1&&roadKey){
    const section=/^(.+?)([零一二三四五六七八九十百千0-9]+段)$/u.exec(roadKey);
    const base=section&&admin.road_spellings?.[section[1]]?.[prefix];
    if(base)official=base+section[2];
  }
  if(official&&!postalCorrected){const offset=body.length-roadText.length;body=body.slice(0,offset)+official+body.slice(offset+roadKey.length)}
  return {city:resolvedCity,district:prefix.slice(resolvedCity.length),body,base:prefix+body,completed,adminCandidates:choices.length>1&&(city||district||roadMatches.length)?choices:[],originalIncomplete:!city||!district,postalInferred};
}
// Alias keys are never authoritative address text. They only retrieve actual stored rows.
export function aliasBody(body,prefix,admin){
  let s=adminKey(body);
  for(let n=Math.min(12,s.length-1);n>1;n--){
    const v=s.slice(0,n);
    if(!(admin?.villages?.[v]||[]).includes(prefix))continue;
    const tail=s.slice(n).replace(/^\d+鄰/u,"");
    if(/[^\d之號-]/u.test(tail)&&/\d+號(?:之\d+)?$/u.test(tail))s=tail;
    break;
  }
  return s.replace(/(\d+)號之(\d+)$/u,"$1之$2號");
}
function villageOf(body,prefix,admin){
  const s=adminKey(body);
  for(let n=Math.min(12,s.length-1);n>1;n--)if((admin?.villages?.[s.slice(0,n)]||[]).includes(prefix))return s.slice(0,n);
  return "";
}
// Keep complex original text; distinguish it from a confirmed single-doorplate address.
export function describeAddressText(text){
  const notes=[...text.matchAll(/\(([^()]*)\)|\[([^\[\]]*)\]/gu)].map(m=>m[1]??m[2]);
  const core=text.replace(/\([^()]*\)|\[[^\[\]]*\]/gu,"");
  const doors=[...core.matchAll(/\d+(?:之\d+)?號(?:之\d+)?/gu)].map(m=>m[0]);
  const multiDoor=doors.length>1||/\d+(?:之\d+)?(?:[、,，]\d+(?:之\d+)?)+號/u.test(core);
  const multiFloor=/號.*(?:\d+[、,，~～至-]\d+樓|樓[、,，及與暨]\d+樓)/u.test(core);
  const kind=multiDoor?"multiple_doors":multiFloor?"multiple_floors":notes.length?"has_notes":/地號|地段/u.test(core)?"land_parcel":!doors.length?"missing_door":"single_or_other";
  return {kind,doors,notes};
}

// Text-only formatting for explicit complex-address syntax. Do not change the
// underlying lookup key, infer missing doorplates, or alter any coordinate.
function normalizeComplexText(text){
  const n=ADDRESS_NUMBER, positive=s=>{const v=addressNumber(s);return v!==null&&Number(v)>0?v:null};
  const floorToken=s=>{
    let m=new RegExp("^("+n+")(?:樓|[fF])(?:[之-]("+n+"))?$","u").exec(s);
    if(m){const f=positive(m[1]),u=m[2]?positive(m[2]):null;return f&&(!m[2]||u)?f+"樓"+(u?"之"+u:""):null}
    m=new RegExp("^(?:地下(?:室)?("+n+")(?:樓|層)|[bB]("+n+")(?:樓|[fF])?)(?:[之-]("+n+"))?$","u").exec(s);
    if(m){const f=positive(m[1]||m[2]),u=m[3]?positive(m[3]):null;return f&&(!m[3]||u)&&(!m[3]||!m[2]||/[fF樓]/u.test(s))?"地下"+f+"樓"+(u?"之"+u:""):null}
    return s==="地下室"?s:null;
  };
  const floorExpression=s=>{
    const single=floorToken(s);if(single)return single;
    const range=new RegExp("^("+n+")(?:樓|[fF])?[~～至-]("+n+")(?:樓|[fF])$","u").exec(s);
    if(range){const a=positive(range[1]),b=positive(range[2]);return a&&b&&Number(a)<Number(b)?a+"樓至"+b+"樓":null}
    if(!/[、,及與暨]/u.test(s)||!/(?:樓|[fF])$/u.test(s))return null;
    const terms=s.split(/[、,及與暨]/u);
    if(terms.length<2||terms.length>20)return null;
    const re=new RegExp("^("+n+")(?:樓|[fF])?$","u");
    const values=terms.map(x=>{const m=re.exec(x);return m?positive(m[1]):null});
    return values.every(Boolean)?values.map(x=>x+"樓").join("、"):null;
  };
  const normalizeOutside=s=>{
    // Keep shorthand scope (e.g. shared floor) intact. Mixed affix shorthand
    // such as "346之1、2、3號" is intentionally not expanded.
    const token=n+"(?:[之\\-–—]"+n+")?";
    const list=new RegExp("("+token+"(?:[、,]"+token+")+)號","gu");
    s=s.replace(list,(whole,body)=>{
      const terms=body.split(/[、,]/u);
      const pieces=terms.map(term=>term.split(/[之\-–—]/u));
      if(pieces.some(x=>x.length>2))return whole;
      const values=pieces.map(x=>x.map(positive));
      if(values.some(x=>x.some(v=>v===null)))return whole;
      // A base door followed by explicit subnumbers of that same door is
      // unambiguous. A bare number after a subnumber is not.
      if(pieces.some(x=>x.length!==pieces[0].length)&&
         !(values[0].length===1&&values.slice(1).every(x=>x.length===2&&x[0]===values[0][0])))return whole;
      return values.map(x=>x.join("之")).join("、")+"號";
    });
    // Only explicit door markers are separated; do not guess an omitted unit.
    s=s.replace(/(號)(?:,|[.．。](?=\d+(?:之\d+)?號)|(?=\d+(?:之\d+)?號))/gu,"$1、");
    s=s.replace(/(號)及(?=\d+(?:之\d+)?號)/gu,"$1、");
    // A second explicitly named road is a separate address, not a floor.
    s=s.replace(/(號)及(?=[\u3400-\u9fff]+(?:路|街|大道)(?:[一二三四五六七八九十0-9]+段)?(?:\d+(?:巷|弄|衖))*\d+(?:之\d+)?號)/gu,"$1、");
    s=s.replace(/(\d+)號之(\d+)(?=[、,]\d+(?:號|之))/gu,"$1之$2號");
    // All explicit floor groups, including groups before another door or a
    // labelled shop suffix. Preserve shared-floor scope and unknown text.
    s=s.replace(/(號)(\d+(?:樓)?[~～至-]\d+樓)(?=[、,及]\d+(?:之\d+)?號)/gu,(whole,door,range)=>door+(floorExpression(range)||range));
    s=s.replace(/(號)(\d+樓(?:\d+樓)+)(?=$|[、,及與暨])/gu,(_,door,list)=>door+list.match(/\d+樓/gu).join("、"));
    s=s.replace(/(號)(\d+)樓之(\d+)((?:[、,]之\d+)+)(?=$|[、,])/gu,(_,door,level,unit,rest)=>door+[unit,...rest.match(/\d+/gu)].map(u=>level+"樓之"+u).join("、"));
    s=s.replace(/(號)([bB]\d+(?:[fF樓])?|\d+[fF])(?![fF樓\d])(?=-[A-Za-z\u3400-\u9fff]|[\u3400-\u9fff])/gu,(whole,door,level)=>door+(floorToken(level)||level));
    const tail=/(號(?:之\d+)?)([^號()]*)$/u.exec(s);
    if(tail&&tail[2]){
      const f=floorExpression(tail[2]);if(f)s=s.slice(0,tail.index)+tail[1]+f;
      else if(/^、\d+樓(?:、\d+樓)+$/u.test(tail[2]))s=s.slice(0,tail.index)+tail[1]+tail[2].slice(1);
    }
    return s;
  };
  // Work on balanced, non-nested annotation boundaries. Unbalanced or nested
  // notes are retained without interpretation.
  const spans=text.split(/(\([^()]*\)|\[[^\[\]]*\])/gu);
  if(spans.some((s,i)=>i%2===0&&/[()[\]]/u.test(s)))return text;
  for(let i=0;i<spans.length;i++){
    if(i%2===0){spans[i]=normalizeOutside(spans[i]);continue}
    if(spans[i].startsWith("(")&&/號(?:之\d+)?$/u.test(spans[i-1])){
      const f=floorExpression(spans[i].slice(1,-1));
      if(f&&(!spans[i+1]||/^[、,]/u.test(spans[i+1]))){spans[i-1]+=f;spans[i]=""}
    }
  }
  return spans.join("");
}

function prepareCore(raw,meta){
  const postalInput=String(raw??"").normalize("NFKC").replace(/\s+/gu,"").replace(/^(?:地址|住址|通訊地址)[:：]/u,"");
  const postalCode=/^\((?:郵遞區號)?(\d{3})(?:\d{2,3})?\)(?=[\u3400-\u9fff])/u.exec(postalInput)?.[1]||/^(\d{3})(?:\d{2,3})?(?=[\u3400-\u9fff])/u.exec(postalInput)?.[1]||"";
  const cleaned=clean(raw);
  const m=/^(.+?號(?:之\d+)?)(地下(?:\d+樓|室)(?:之\d+)?|\d+樓(?:之\d+)?(?:\d+室)?)?$/.exec(cleaned);
  const multiFloor=m?null:/^([^號]+號(?:之\d+)?)([零〇○一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+(?:樓)?(?:(?:[、,及與暨])[零〇○一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+(?:樓)?)+樓)$/u.exec(cleaned);
  const floors=multiFloor?.[2].split(/[、,及與暨]/u).map(term=>addressNumber(term.replace(/樓$/u,"")));
  const floorList=floors?.length<=20&&floors.every(n=>n!==null&&Number(n)>0)?floors.map(n=>n+"樓").join("、"):"";
  const base=m?m[1]:floorList?multiFloor[1]:cleaned,floor=m?.[2]||floorList;
  const p=meta?.admin?adminInfo(base,meta.admin,postalCode):parts(base);
  if(!meta?.admin&&!p.city&&meta?.districts){const d=Object.values(meta.districts).flat().sort((a,b)=>b.length-a.length).find(d=>base.startsWith(d)&&base.length>d.length);if(d){p.district=d;p.body=base.slice(d.length)}}
  const finalBase=p.base??base;
  const valid=!p.adminConflict&&cleaned.length<=200&&/\d+號(?:之\d+)?$/.test(base);
  const originalText=finalBase+floor;
  const structure=describeAddressText(originalText);
  let normalized=!p.adminConflict&&(!valid||structure.kind==="multiple_doors")?normalizeComplexText(originalText):originalText;
  // Preserve descriptive bracketed notes verbatim after Unicode/space cleanup;
  // address-number formatting must not rewrite the descriptive content.
  if(!p.adminConflict&&(!valid||structure.kind==="multiple_doors")){
    const pattern=/\([^()]*\)|\[[^\[\]]*\]/gu;
    const originalNotes=String(raw??"").normalize("NFKC").replace(/\s+/gu,"").match(pattern)||[];
    const normalizedNotes=normalized.match(pattern)||[];
    if(originalNotes.length===normalizedNotes.length&&normalizedNotes.every((note,i)=>note===clean(originalNotes[i]))){
      let i=0;normalized=normalized.replace(pattern,()=>originalNotes[i++]);
    }
  }
  const textStructure=describeAddressText(normalized);
  return {raw,base:finalBase,floor,...p,textStructure,normalized,valid};
}
export function prepare(raw,meta){
  const corrected=prepareCore(raw,meta);
  if(meta?.admin?.postal_road_aliases){
    const original=prepareCore(raw,{...meta,admin:{...meta.admin,postal_road_aliases:undefined}});
    if(original.base!==corrected.base||original.body!==corrected.body){
      return {...corrected,postalOriginal:original};
    }
  }
  return corrected;
}
export function bucket(body){let h=2166136261;for(const b of new TextEncoder().encode(body)){h=Math.imul(h^b,16777619)>>>0}return (h&4095).toString(16).padStart(3,"0")}
export function match(p,rows,meta){
  const out={address:p.normalized,longitude:null,latitude:null,status:"not_found",candidates:[],warning:p.completed?"已依全國行政區與路名資料補全地址，但尚未確認門牌座標。":p.adminCandidates?.length>1?"可能行政區："+p.adminCandidates.slice(0,8).join("、")+"，資訊不足時不任意補全。":""};
  if(!p.valid){const hints={multiple_doors:"含多個門牌，保留全部原文資訊，請逐址確認。",multiple_floors:"含多個樓層或樓層範圍，保留全部樓層資訊。",has_notes:"含括號或備註，保留內容，請確認門牌。",land_parcel:"地號不是門牌地址，請核對。",missing_door:"缺少明確門牌，請核對，未自動補造門牌。"};return {...out,status:"invalid",warning:p.adminConflict?"行政區資訊互相矛盾，請確認原始地址。":hints[p.textStructure?.kind]||out.warning}};
  if(!meta.total||(p.city&&!meta.cities[p.city]))return {...out,status:p.completed?"normalized_only":"data_unavailable"};
  const matches=rows.filter(r=>r[0]===p.body&&(!p.city||r[1].startsWith(p.city))&&(!(p.city&&p.district)||r[1]===p.base)&&(!(!p.city&&p.district)||CITIES.some(c=>r[1].startsWith(c+p.district))));
  const unique=[...new Map(matches.map(r=>[JSON.stringify(r.slice(1,4)),r])).values()];
  if(!unique.length)return p.completed?{...out,status:"normalized_only"}:out;
  unique.sort((a,b)=>a[1].localeCompare(b[1],"zh-TW")||a[2]-b[2]||a[3]-b[3]);
  const candidates=unique.map(r=>({address:r[1]+p.floor,longitude:r[2],latitude:r[3],source:meta.sources[r[4]],precision:"doorplate"}));
  const incomplete=p.originalIncomplete??!(p.city&&p.district);
  const multiple=candidates.length>1;
  const warning=multiple?"輸入地址有 "+candidates.length+" 個可能結果（地址或座標不同）。請補全地址確認；未確認前不顯示任一候選的座標。":incomplete?(p.postalInferred?"依郵遞區號及已確認的路名／門牌補全行政區，仍請核對郵遞區號及地址。":"原始地址缺少縣市或行政區，已依目前收錄資料補全唯一門牌；其他未收錄地區仍可能有同名地址。"):"";
  if(multiple)return {...out,status:"ambiguous",warning,candidates};
  return {...out,...candidates[0],status:incomplete?"inferred":"matched",warning,candidates:[]};
}
// Exact matches are preferred; aliases are consulted only if there is no exact match.
function candidatePrefixes(p,meta){
  if(p.city&&p.district)return [p.city+p.district];
  if(p.adminCandidates?.length)return p.adminCandidates;
  return Object.entries(meta?.admin?.districts||meta?.districts||{}).flatMap(([c,ds])=>
    p.city&&p.city!==c?[]:ds.filter(d=>!p.district||d===p.district).map(d=>c+d));
}
export function queryBodies(p,meta){
  const keys=[p.body];
  if(meta?.alias_index){
    for(const prefix of candidatePrefixes(p,meta)){
      const a=aliasBody(p.body,prefix,meta.admin);
      if(a!==p.body)keys.push(a);
    }
  }
  return [...new Set(keys)];
}
export function multiParts(p,meta){
  if(p.adminConflict)return [];
  // A list of doorplates denotes separate real buildings, not a fabricated doorplate.
  const m=/^(.*?)(\d+(?:之\d+)?(?:[、,，]\d+(?:之\d+)?)+)號$/u.exec(p.base);
  return m?m[2].split(/[、,，]/u).map(n=>prepare(m[1]+n+"號"+p.floor,meta)):[];
}
function matchPrepared(p,rowsFor,meta){
  const get=q=>{
    const exactRows=rowsFor(bucket(q.body)).filter(r=>r.length===5);
    const exact=match(q,exactRows,meta);
    if(!meta.alias_index||!q.valid||(!q.originalIncomplete&&["matched","inferred","ambiguous"].includes(exact.status)))return exact;
    if(q.city&&!meta.cities[q.city])return exact;
    const prefixes=candidatePrefixes(q,meta),allowed=new Set(prefixes);
    const possible=new Map();
    for(const prefix of prefixes){
      const key=aliasBody(q.body,prefix,meta.admin);
      if(!possible.has(key))possible.set(key,new Set());
      possible.get(key).add(prefix);
    }
    const matches=[];
    for(const [key,prefs] of possible){
      for(const r of rowsFor(bucket(key))){
        if(r[0]!==key)continue;
        const city=CITIES.find(c=>r[1].startsWith(c));
        if(!city)continue;
        const district=(meta.admin?.districts?.[city]||meta.districts?.[city]||[]).find(d=>r[1].startsWith(city+d));
        const prefix=district?city+district:parts(r[1]).city+parts(r[1]).district;
        if(!prefs.has(prefix)||!allowed.has(prefix))continue;
        const actual=r[1].slice(prefix.length);
        const qv=villageOf(q.body,prefix,meta.admin),rv=villageOf(actual,prefix,meta.admin);
        if(qv&&rv&&qv!==rv)continue;
        if(aliasBody(actual,prefix,meta.admin)!==key)continue;
        matches.push(r);
      }
    }
    // The same point can serve two different doors: deduplicate by address AND coordinate.
    const unique=[...new Map(matches.map(r=>[JSON.stringify(r.slice(1,4)),r])).values()];
    if(!unique.length)return exact;
    unique.sort((a,b)=>a[1].localeCompare(b[1],"zh-TW")||a[2]-b[2]||a[3]-b[3]);
    const candidates=unique.map(r=>({address:r[1]+q.floor,longitude:r[2],latitude:r[3],source:meta.sources[r[4]],precision:"doorplate"}));
    if(candidates.length>1)return {...exact,address:q.normalized,longitude:null,latitude:null,status:"ambiguous",warning:"等價門牌比對仍有多個地址或座標，請補全行政區或選擇候選。",candidates};
    const r=unique[0];
    const explicit=q.city&&q.district;
    // Keep validated explicit village/neighbor text; if prefix is incomplete use the matched full address.
    const address=explicit?q.normalized:r[1]+q.floor;
    return {...exact,address,latitude:r[3],longitude:r[2],source:meta.sources[r[4]],precision:"doorplate",status:q.originalIncomplete?"inferred":"matched",candidates:[],warning:q.postalInferred?"依郵遞區號及已確認的路名／門牌補全行政區，仍請核對郵遞區號及地址。":"門牌座標來自同一行政區的等價地址比對；缺漏行政區依現有唯一門牌補全。"};
  };
  const exact=get(p);
  if(["matched","inferred","ambiguous"].includes(exact.status))return exact;
  const parts=multiParts(p,meta);
  if(parts.length<2||parts.length>20)return exact;
  const hits=parts.map(q=>q.postalOriginal?matchWithAliases(q,rowsFor,meta):get(q));
  if(hits.some(r=>!["matched","inferred"].includes(r.status)||!Number.isFinite(r.latitude)||!Number.isFinite(r.longitude)))return {...exact,warning:"多門牌地址並非每個門牌均已確認，暫不提供座標。"};
  const first=hits[0],rad=Math.PI/180;
  const distance=r=>{const a=Math.sin((r.latitude-first.latitude)*rad/2)**2+Math.cos(r.latitude*rad)*Math.cos(first.latitude*rad)*Math.sin((r.longitude-first.longitude)*rad/2)**2;return 12742000*Math.asin(Math.min(1,Math.sqrt(a)))};
  if(hits.some(r=>distance(r)>50))return {...exact,warning:"多門牌座標相距超過50公尺，不能以單一座標代表。"};
  return {...first,address:p.normalized,status:p.originalIncomplete?"inferred":"matched",warning:"已確認列出的所有門牌，彼此相距50公尺內；座標採第一個門牌的真實位置。"};
}
function matchWithAliasesCore(p,rowsFor,meta){
  if(p.postalOriginal){
    // Existing exact or equivalent doorplates win; never overwrite original stored coordinates.
    const original=matchPrepared(p.postalOriginal,rowsFor,meta);
    if(["matched","inferred","ambiguous"].includes(original.status))return original;
    // Otherwise use the verified postal spelling as a fallback, not a replacement.
    const corrected=matchPrepared(p,rowsFor,meta);
    return corrected;
  }
  return matchPrepared(p,rowsFor,meta);
}
// A missing terminal 號 may be repaired only with a unique indexed doorplate
// in an explicitly supplied, valid administrative district. Text only: do not
// turn the formerly invalid lookup into a coordinate result.
export function missingDoorCandidate(p,meta){
  if(p.valid||p.adminConflict||p.originalIncomplete||!p.city||!p.district||!meta?.admin?.districts?.[p.city]?.includes(p.district))return null;
  if(/[號地段信箱、,;；/()\[\]]/u.test(p.body.replace(/[一二三四五六七八九十0-9]+段/gu,"")))return null;
  if(!/^[\p{Script=Han}0-9]+[\p{Script=Han}]\d+(?:[之-]\d+)?$/u.test(p.body))return null;
  const q=prepare(p.normalized+"號",meta);
  return q.valid&&!q.adminConflict&&!q.originalIncomplete&&q.city===p.city&&q.district===p.district&&!q.postalOriginal?q:null;
}
export function matchWithAliases(p,rowsFor,meta){
  const original=matchWithAliasesCore(p,rowsFor,meta);
  const q=missingDoorCandidate(p,meta);
  if(!q||original.status!=="invalid")return original;
  const confirmed=matchPrepared(q,rowsFor,meta);
  if(confirmed.status!=="matched"||!confirmed.address)return original;
  return {...original,status:"normalized_only",address:confirmed.address,warning:"已依同一行政區唯一門牌補上號字；本次僅修正地址文字。"};
}
export function queryBuckets(p,meta){
  const repaired=missingDoorCandidate(p,meta);
  const variants=[p,...(p.postalOriginal?[p.postalOriginal]:[]),...(repaired?[repaired]:[])];
  const queries=variants.flatMap(q=>[q,...multiParts(q,meta)]);
  return [...new Set(queries.flatMap(q=>[q,...(q.postalOriginal?[q.postalOriginal]:[])])
    .flatMap(q=>queryBodies(q,meta).map(bucket)))];
}
export function coordinateKey(latitude,longitude){
  return Number(latitude).toFixed(7)+","+Number(longitude).toFixed(7);
}
export function reviewCoordinate(result,flaggedPoints){
  if(!flaggedPoints||!Number.isFinite(result.latitude)||!Number.isFinite(result.longitude)||
     !flaggedPoints.has(coordinateKey(result.latitude,result.longitude)))return result;
  return {...result,latitude:null,longitude:null,status:"coordinate_review",
    warning:(result.warning?result.warning+" ":"")+"來源座標超出政府開放的鄉鎮市區界線約250公尺緩衝區，位置需要人工複核。此為稽核警示，非認定門牌錯誤；核對前不自動提供座標。"};
}
export const HEADERS=["地址","正規化後地址","緯度","經度"];
function oneColumn(rows){
  if(!rows.length||String(rows[0][0]??"").replace(/^\ufeff/,"").trim()!=="地址"||rows[0].length!==1||rows.slice(1).some(r=>r.length>1&&r.slice(1).some(x=>String(x??"").trim()!=="")))throw Error("請使用一欄「地址」，第一列為欄名");
  return rows.slice(1).map(r=>String(r[0]??""));
}
export function parseCSV(text){
  text=text.replace(/^\ufeff/,"");
  const rows=[];let row=[],cell="",quoted=false,closed=false;
  const field=()=>{row.push(cell);cell="";closed=false};
  const endRow=()=>{field();rows.push(row);row=[]};
  for(let i=0;i<text.length;i++){
    const c=text[i];
    if(quoted){if(c==='"'){if(text[i+1]==='"'){cell+='"';i++}else{quoted=false;closed=true}}else cell+=c;continue}
    if(c===","){field();continue}
    if(c==="\r"||c==="\n"){if(c==="\r"&&text[i+1]==="\n")i++;endRow();continue}
    if(closed){if(c===" "||c==="\t")continue;throw Error("CSV 引號格式錯誤")}
    if(c==='"'&&cell===""){quoted=true;continue}
    if(c==='"')throw Error("CSV 引號格式錯誤");
    cell+=c;
  }
  if(quoted)throw Error("CSV 引號未結束");
  if(cell!==""||row.length||closed)endRow();
  return rows;
}
export function readRows(XLSX,bytes,name){
  if(/\.csv$/i.test(name)){
    let text;
    try{text=new TextDecoder("utf-8",{fatal:true}).decode(bytes)}catch{try{text=new TextDecoder("big5",{fatal:true}).decode(bytes)}catch{throw Error("CSV 編碼無法辨識，請使用 UTF-8 或 Big5")}}
    return oneColumn(parseCSV(text));
  }
  if(!/\.(xlsx|xls)$/i.test(name))throw Error("請選擇 Excel 或 CSV 檔案");
  if(!XLSX)throw Error("Excel 元件載入失敗，請重新整理");
  const wb=XLSX.read(new Uint8Array(bytes),{type:"array",raw:true,cellFormula:false});
  const sheet=wb.Sheets[wb.SheetNames[0]];
  if(!sheet)throw Error("檔案沒有工作表");
  const rows=XLSX.utils.sheet_to_json(sheet,{header:1,defval:"",blankrows:true,raw:false});
  if(rows[0])while(rows[0].length>1&&rows[0].at(-1)==="")rows[0].pop();
  return oneColumn(rows);
}
export function csvText(rows){const safe=v=>{let s=String(v??"");if(typeof v==="string"&&/^[\s]*[=+\-@\t\r]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'};return "\ufeff"+rows.map(r=>r.map(safe).join(",")).join("\r\n")}
