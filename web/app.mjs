import * as XLSX from "./vendor/xlsx.mjs";
import {prepare,bucket,match,HEADERS,readRows,csvText} from "./engine.mjs";
const $=id=>document.getElementById(id);let meta=null,output=null,single=null;const cache=new Map();
const status={normalized_only:"已補全地址，尚無門牌座標",matched:"已確認門牌",inferred:"已補全地址",not_found:"查無門牌",ambiguous:"可能有多個搜尋結果，請確認",invalid:"地址格式不完整",data_unavailable:"資料尚未涵蓋此地區",error:"資料讀取失敗"};
async function loadMeta(){const r=await fetch("./data/manifest.json",{cache:"no-cache"});if(!r.ok)throw Error("資料尚未發布");const m=await r.json();const a=await fetch("./data/admin.json",{cache:"no-cache"});if(a.ok)m.admin=await a.json();return m}
const ready=loadMeta().then(m=>{meta=m;$("coverage").textContent=""+(m.admin?"全台22縣市行政區文字索引｜":"")+"已收錄 "+m.total.toLocaleString("zh-TW")+" 筆標準門牌｜"+Object.values(m.cities).filter(x=>x>0).length+"/22 縣市有資料（不等於完整覆蓋）";for(const [c,n] of Object.entries(m.cities)){const li=document.createElement("li");li.textContent=c+"："+n.toLocaleString("zh-TW")+" 筆";$("sources").append(li)}for(const s of m.sources){const li=document.createElement("li"),a=document.createElement("a");a.href=s.url;a.textContent=s.name;li.append(a,document.createTextNode("｜"+s.version));if(s.source_kind==="openaddresses"){const up=document.createElement("a");up.href=s.upstream_page;up.textContent="｜原政府來源";li.append(up,document.createTextNode("｜"+s.license));}$("sources").append(li)}$("data-note").textContent="資料版本："+m.generated_at+"。政府原始資料優先；OpenAddresses 備援另行標示。門牌點為參考位置，不代表精確測量或樓層位置。"+(m.partial_sources?.length?" 部分匯入："+m.partial_sources.map(s=>s.city+" 排除 "+s.rejected.toLocaleString()+" 筆未確認資料").join("；"):"");$("coverage").dataset.ready="true";return m}).catch(e=>{$("coverage").textContent=e.message;$("coverage").dataset.ready="error";return null});
async function shard(key){if(!meta.buckets.includes(key))return [];if(cache.has(key))return cache.get(key);const promise=(async()=>{const r=await fetch("./data/"+meta.revision+"/"+key+".json.gz");if(!r.ok)throw Error("索引讀取失敗");const stream=r.body.pipeThrough(new DecompressionStream("gzip"));return new Response(stream).json()})();cache.set(key,promise);if(cache.size>40)cache.delete(cache.keys().next().value);try{return await promise}catch(e){cache.delete(key);throw e}}
async function query(p,rows){if(!p.valid)return {address:p.normalized,longitude:null,latitude:null,status:"invalid",candidates:[]};if(!meta)return {address:p.normalized,longitude:null,latitude:null,status:"data_unavailable",candidates:[]};try{return match(p,rows??await shard(bucket(p.body)),meta)}catch{return {address:p.normalized,longitude:null,latitude:null,status:"error",candidates:[]}}}
function renderSingle(){
  $("single-status").textContent=status[single.status];
  $("normalized").textContent=single.address||"—";
  $("latitude").textContent=single.latitude??"—";
  $("longitude").textContent=single.longitude??"—";
  $("source").textContent=single.source?"來源："+single.source.name+"｜門牌座標，非樓層位置":({normalized_only:"來源：全國路名及行政區清單（文字補全，非門牌定位）。",data_unavailable:"此縣市尚未收錄門牌資料。",not_found:"政府門牌索引未找到此地址，不提供猜測座標。",invalid:"請確認門牌與樓層格式。",error:"資料讀取失敗，請重新查詢。"}[single.status]||"尚未確認門牌。");
  $("warning").hidden=!single.warning;$("warning").textContent=single.warning||"";
  $("candidates").replaceChildren();
  for(const c of single.candidates||[]){
    const b=document.createElement("button");b.type="button";b.className="secondary";
    b.textContent=c.address+"｜"+c.latitude+", "+c.longitude;
    b.setAttribute("aria-pressed",String(c.address===single.address&&c.latitude===single.latitude&&c.longitude===single.longitude));
    b.onclick=()=>{single={...single,...c,warning:"原始輸入有多個可能結果；目前顯示您選擇的候選門牌。"};renderSingle()};
    $("candidates").append(b);
  }
  const map=$("map"),panel=$("map-panel"),frame=$("mini-map");
  const validPoint=Number.isFinite(single.latitude)&&Number.isFinite(single.longitude);
  map.hidden=panel.hidden=!validPoint;
  if(validPoint){
    const point=single.latitude+","+single.longitude;
    map.href="https://www.google.com/maps/search/?api=1&query="+encodeURIComponent(point);
    const src="https://maps.google.com/maps?q="+encodeURIComponent(point)+"&z=17&hl=zh-TW&output=embed";
    if(frame.getAttribute("src")!==src)frame.src=src;
  }else frame.removeAttribute("src");
  $("single-result").hidden=false;
}
$("single-form").onsubmit=async e=>{e.preventDefault();$("lookup").disabled=true;$("single-status").textContent="查詢中…";$("single-result").hidden=true;$("mini-map").removeAttribute("src");try{await ready;single=await query(prepare($("address").value,meta));renderSingle()}finally{$("lookup").disabled=false}};
$("copy").onclick=async()=>{if(single)try{await navigator.clipboard.writeText([single.address,single.latitude??"",single.longitude??""].join("\t"));$("single-status").textContent="已複製"}catch{$("single-status").textContent="無法複製，請手動選取"}};
function save(name,text){let url=URL.createObjectURL(new Blob([text],{type:"text/csv;charset=utf-8"}));let a=document.createElement("a");a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000)}
function excel(name,rows){if(!XLSX.utils?.book_new)throw Error("Excel 元件載入失敗");const wb=XLSX.utils.book_new();const ws=XLSX.utils.aoa_to_sheet(rows);ws["!cols"]=[{wch:42},{wch:42},{wch:17},{wch:17}];XLSX.utils.book_append_sheet(wb,ws,"地址");XLSX.writeFile(wb,name)}
$("template").onclick=()=>{try{excel("地址範本.xlsx",[["地址"]])}catch(e){$("batch-status").textContent=e.message}};
$("file").onchange=()=>{$("batch").disabled=!$("file").files.length;$("exports").hidden=true;output=null};
$("batch").onclick=async()=>{const f=$("file").files[0];if(!f)return;$("batch").disabled=true;$("file").disabled=true;$("exports").hidden=true;$("progress").hidden=false;$("progress").value=0;output=null;try{await ready;const raw=readRows(XLSX,await f.arrayBuffer(),f.name);if(!raw.length)throw Error("沒有地址資料");const prepared=raw.map(s=>prepare(s,meta)),groups=new Map();for(let i=0;i<raw.length;i++){let k=prepared[i].valid?bucket(prepared[i].body):"invalid";if(!groups.has(k))groups.set(k,[]);groups.get(k).push(i)}const results=new Array(raw.length);let done=0,ok=0,errors=0,inferred=0,ambiguous=0;const rowStatus=new Array(raw.length);const jobs=[...groups];let cursor=0;$("progress").max=raw.length;async function worker(){while(cursor<jobs.length){const [k,indices]=jobs[cursor++];let rows=null,failed=false;try{rows=meta&&k!=="invalid"?await shard(k):[]}catch{failed=true}for(const i of indices){const p=prepared[i];const r=failed?{address:p.normalized,longitude:null,latitude:null,status:"error"}:await query(p,rows);rowStatus[i]=r.status;const unresolved=r.status==="ambiguous";results[i]=[raw[i],unresolved?p.normalized:r.address,unresolved?null:r.latitude??null,unresolved?null:r.longitude??null];if(r.status==="matched"||r.status==="inferred")ok++;if(r.status==="inferred")inferred++;if(unresolved)ambiguous++;if(r.status==="error")errors++;done++}$("progress").value=done;$("batch-status").textContent="處理 "+done.toLocaleString()+" / "+raw.length.toLocaleString()+" 筆";await new Promise(resolve=>setTimeout(resolve,0))}}await Promise.all(Array.from({length:Math.min(6,jobs.length)},worker));output=[HEADERS,...results];$("preview").replaceChildren();for(const [i,r] of results.slice(0,50).entries()){const tr=document.createElement("tr");tr.className=rowStatus[i]||"";if(rowStatus[i]==="inferred")tr.title="原始地址缺少行政區或縣市，已依目前唯一門牌補全";if(rowStatus[i]==="ambiguous")tr.title="有多筆候選，請單筆確認";for(const v of r){const td=document.createElement("td");td.textContent=v??"";tr.append(td)}$("preview").append(tr)}$("batch-status").textContent="完成 "+raw.length.toLocaleString()+" 筆｜匹配 "+ok.toLocaleString()+" 筆｜未確認 "+(raw.length-ok).toLocaleString()+" 筆"+(inferred?"｜補全地址 "+inferred.toLocaleString()+" 筆（請核對）":"")+(ambiguous?"｜多筆候選 "+ambiguous.toLocaleString()+" 筆（請單筆確認）":"")+(errors?"（其中讀取失敗 "+errors+" 筆，請重試）":"");$("exports").hidden=false}catch(e){$("batch-status").textContent="處理失敗："+(e?.message||String(e));console.error("Batch error",e)}finally{$("batch").disabled=false;$("file").disabled=false}};
$("excel").onclick=()=>{if(output)try{excel("地址正規化結果.xlsx",output)}catch(e){$("batch-status").textContent="Excel 匯出失敗："+e.message;console.error(e)}};$("csv").onclick=()=>{if(output)save("地址正規化結果.csv",csvText(output))};
