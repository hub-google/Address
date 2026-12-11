import HTML from "./index.html";
const REPO="lab-google/Address", REPO_ID="1486402568", OWNER_ID="250279659";
const WF=".github/workflows/google-batch-web.yml", AUD="address-batch-jobs", ISS="https://token.actions.githubusercontent.com";
const DAY=86400000, MAX_AGE=30*60000;
const security={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","X-Frame-Options":"DENY","Content-Security-Policy":"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"};
const json=(obj,status=200)=>new Response(JSON.stringify(obj),{status,headers:{...security,"Content-Type":"application/json;charset=utf-8"}});
class ApiError extends Error{constructor(status,message){super(message);this.status=status}}
const fail=(status,msg)=>{throw new ApiError(status,msg)};
const hex=buf=>Array.from(new Uint8Array(buf),b=>b.toString(16).padStart(2,"0")).join("");
const sha=async value=>hex(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value)));
const random=()=>hex(crypto.getRandomValues(new Uint8Array(32)));
const b64=s=>{s=s.replace(/-/g,"+").replace(/_/g,"/");return Uint8Array.from(atob(s+"=".repeat((4-s.length%4)%4)),x=>x.charCodeAt(0))};
const decode=s=>JSON.parse(new TextDecoder().decode(b64(s)));
let jwks=null, jwksAt=0;
async function verifyOIDC(req){
  const token=req.headers.get("Authorization")?.match(/^Bearer (.+)$/)?.[1];
  if(!token||token.length>16000)fail(401,"未授權的工作機");
  try{
    const parts=token.split(".");if(parts.length!==3)throw Error();
    const h=decode(parts[0]),p=decode(parts[1]);
    if(h.alg!=="RS256"||typeof h.kid!=="string")throw Error();
    if(!jwks||Date.now()-jwksAt>3600000||!jwks.keys.some(k=>k.kid===h.kid)){
      const r=await fetch(ISS+"/.well-known/jwks");if(!r.ok)throw Error();jwks=await r.json();jwksAt=Date.now();
    }
    const k=jwks.keys.find(k=>k.kid===h.kid);if(!k)throw Error();
    const pub=await crypto.subtle.importKey("jwk",k,{name:"RSASSA-PKCS1-v1_5",hash:"SHA-256"},false,["verify"]);
    if(!await crypto.subtle.verify("RSASSA-PKCS1-v1_5",pub,b64(parts[2]),new TextEncoder().encode(parts[0]+"."+parts[1])))throw Error();
    const now=Math.floor(Date.now()/1000);
    if(p.iss!==ISS||p.aud!==AUD||typeof p.exp!=="number"||p.exp<=now||p.nbf>now+30||p.iat>now+30||
       String(p.repository_id)!==REPO_ID||String(p.repository_owner_id)!==OWNER_ID||
       String(p.workflow_ref).toLowerCase()!==(REPO+"/"+WF+"@refs/heads/main").toLowerCase()||p.ref!=="refs/heads/main"||
       !["workflow_dispatch","push"].includes(p.event_name)||!/^\d+$/.test(String(p.run_id))||String(p.run_attempt)!=="1")throw Error();
    return p;
  }catch{fail(401,"工作機身分驗證失敗")}
}
async function body(req,max=600000){
  if(Number(req.headers.get("Content-Length")||0)>max)fail(413,"資料過大");
  const text=await req.text();if(new TextEncoder().encode(text).length>max)fail(413,"資料過大");
  try{return JSON.parse(text)}catch{fail(400,"資料格式錯誤")}
}
async function gh(path,token,opts={}){
  return fetch("https://api.github.com"+path,{...opts,redirect:"error",headers:{"Accept":"application/vnd.github+json","Authorization":"Bearer "+token,"X-GitHub-Api-Version":"2022-11-28","User-Agent":"Address-Batch-Worker","Content-Type":"application/json"}});
}
async function purge(db){await db.prepare("DELETE FROM jobs WHERE created_at < ?").bind(Date.now()-DAY).run()}
async function getJob(db,id){
  if(typeof id!=="string"||!(/^[0-9a-f-]{36}$/.test(id)||/^test-\d+$/.test(id)))fail(404,"找不到工作");
  const j=await db.prepare("SELECT * FROM jobs WHERE id=?").bind(id).first();
  if(!j||Date.now()-j.created_at>=DAY)fail(404,"找不到工作或結果已過期");
  return j;
}
async function createJob(db,id,keyHash,addresses){
  const result=await db.batch([
    db.prepare("INSERT INTO jobs(id,access_hash,created_at,state,total) SELECT ?,?,?,'queued',? WHERE NOT EXISTS (SELECT 1 FROM jobs WHERE id NOT LIKE 'test-%' AND state IN ('queued','running','merging') AND created_at>?) OR ? LIKE 'test-%'").bind(id,keyHash,Date.now(),addresses.length,Date.now()-MAX_AGE,id),
    db.prepare("INSERT INTO tasks(job_id,idx,address) SELECT ?,CAST(e.key AS INTEGER),e.value FROM json_each(?) AS e WHERE EXISTS(SELECT 1 FROM jobs WHERE id=?)").bind(id,JSON.stringify(addresses),id)
  ]);
  if(!result[0].meta.changes)fail(409,"已有查詢工作進行中，請完成後再送出。");
}
async function counts(db,id){
  const r=await db.prepare("SELECT COUNT(*) AS total, SUM(CASE WHEN state='done' THEN 1 ELSE 0 END) AS finished, SUM(CASE WHEN outcome='matched' THEN 1 ELSE 0 END) AS matched FROM tasks WHERE job_id=?").bind(id).first();
  return {total:Number(r.total||0),finished:Number(r.finished||0),matched:Number(r.matched||0)};
}
async function getRows(db,id){
  const r=await db.prepare("SELECT idx,address,normalized,lat,lng,state,outcome FROM tasks WHERE job_id=? ORDER BY idx").bind(id).all();
  return r.results;
}
const reasons={access:"Google 查詢受到存取限制，已停止派發新任務。",network:"連續網路或伺服器錯誤，已停止派發新任務。",schema:"Google 回應格式異常，已停止派發新任務。",timeout:"工作未於時限內完成。"};
const finite=(x,min,max)=>typeof x==="number"&&Number.isFinite(x)&&x>=min&&x<=max;
export default {
  async fetch(req,env){
    const u=new URL(req.url),db=env.DB;
    try{
      if(req.method==="GET"&&u.pathname==="/")return new Response(HTML,{headers:{...security,"Content-Type":"text/html;charset=utf-8"}});
      if(req.method==="GET"&&u.pathname==="/health"){
        await db.prepare("SELECT 1 AS ok").first();return json({ok:true});
      }
      if(req.method==="POST"&&u.pathname==="/api/jobs"){
        if(req.headers.get("Origin")!==u.origin)fail(403,"請從本網站送出查詢");
        const token=req.headers.get("Authorization")?.match(/^Bearer (github_pat_[A-Za-z0-9_]+)$/)?.[1];
        if(!token)fail(401,"請使用 GitHub fine-grained 權杖");
        const profile=await gh("/user",token);if(!profile.ok)fail(401,"GitHub 權杖無效或已到期");
        const actor=await profile.json();if(String(actor.id)!==OWNER_ID)fail(403,"目前僅開放 Address 專案管理者");
        const data=await body(req,650000);const a=data.addresses;
        if(!Array.isArray(a)||a.length<1||a.length>1000||a.some(x=>typeof x!=="string"||!x.trim()||x.length>300||/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(x)))fail(400,"請輸入 1 至 1,000 筆地址，每筆不超過 300 字");
        await purge(db);
        const id=crypto.randomUUID(),key=random();await createJob(db,id,await sha(key),a);
        try{
          const r=await gh("/repos/"+REPO+"/actions/workflows/google-batch-web.yml/dispatches",token,{method:"POST",body:JSON.stringify({ref:"main",inputs:{job_id:id}})});
          if(!r.ok){await db.prepare("DELETE FROM jobs WHERE id=? AND state='queued'").bind(id).run();fail(r.status===403?403:502,"GitHub 未接受執行請求，請確認 Address 的 Actions 寫入權限。")}
        }catch(e){if(e instanceof ApiError)throw e;await db.prepare("UPDATE jobs SET state='failed',stop_reason='timeout' WHERE id=? AND state='queued'").bind(id).run();fail(502,"GitHub 連線異常，請確認 Run 狀態。")}
        return json({id,key},201);
      }
      if(req.method==="GET"&&u.pathname.startsWith("/api/jobs/")){
        const id=u.pathname.split("/").pop(),j=await getJob(db,id);
        const key=req.headers.get("Authorization")?.match(/^Job ([0-9a-f]{64})$/)?.[1];
        if(!key||await sha(key)!==j.access_hash)fail(404,"找不到工作");
        let state=j.state,reason=j.stop_reason;
        if(["queued","running","merging"].includes(state)&&Date.now()-j.created_at>MAX_AGE){
          await db.prepare("UPDATE jobs SET state='partial',stop_reason=COALESCE(stop_reason,'timeout') WHERE id=? AND state IN ('queued','running','merging')").bind(id).run();state="partial";reason=reason||"timeout";
        }
        const c=await counts(db,id);const terminal=["completed","partial","failed"].includes(state);
        return json({...c,state,run_id:j.run_id,stop_reason:reasons[reason]||null,...(terminal?{rows:(await getRows(db,id)).map(x=>[x.address,x.normalized,x.lat,x.lng])}:{})});
      }
      if(!u.pathname.startsWith("/runner/")||req.method!=="POST")fail(404,"找不到頁面");
      const claims=await verifyOIDC(req),data=await body(req),run=String(claims.run_id),action=u.pathname.split("/").pop();
      let id=data.job_id;
      if(action==="prepare"&&claims.event_name==="push"&&data.selftest===true){
        id="test-"+run;const existing=await db.prepare("SELECT id FROM jobs WHERE id=?").bind(id).first();
        if(!existing)await createJob(db,id,"selftest",["臺北市信義區信義路五段7號","臺北市中正區忠孝西路一段49號"]);
      }
      const j=await getJob(db,id);
      if(action==="prepare"){
        if((claims.event_name==="push")!==id.startsWith("test-"))fail(403,"工作類型不符");
        if(j.state!=="queued"||j.run_id)fail(409,"工作已被領取");
        const r=await db.prepare("UPDATE jobs SET state='running',run_id=? WHERE id=? AND state='queued' AND run_id IS NULL").bind(run,id).run();
        if(!r.meta.changes)fail(409,"工作已被領取");
        return json({job_id:id,total:j.total,workers:Math.min(15,j.total)});
      }
      if(j.run_id!==run)fail(403,"不屬於此 Run");
      if(action==="claim"){
        if(!Number.isInteger(data.worker)||data.worker<0||data.worker>14)fail(400,"工作機編號錯誤");
        const row=await db.prepare("UPDATE tasks SET state='processing',worker=?,lease_until=? WHERE job_id=? AND idx=(SELECT idx FROM tasks WHERE job_id=? AND state='pending' ORDER BY idx LIMIT 1) AND EXISTS(SELECT 1 FROM jobs WHERE id=? AND state='running' AND stop_reason IS NULL) RETURNING idx,address").bind(String(data.worker),Date.now()+120000,id,id,id).first();
        return json({task:row||null});
      }
      if(action==="submit"){
        if(!Number.isInteger(data.idx)||data.idx<0||data.idx>=j.total||!Number.isInteger(data.worker)||data.worker<0||data.worker>14)fail(400,"任務編號錯誤");
        const allowed=["matched","review","ambiguous","not_found","empty","invalid_input","network_error","blocked","error"];
        const outcome=String(data.outcome);
        if(!allowed.includes(outcome)&&!/^http_[45]\d\d$/.test(outcome))fail(400,"結果狀態錯誤");
        let normalized=null,lat=null,lng=null;
        if(outcome==="matched"){
          if(typeof data.normalized!=="string"||!data.normalized||data.normalized.length>600||!finite(data.lat,-90,90)||!finite(data.lng,-180,180))fail(400,"座標資料不正確");
          normalized=data.normalized;lat=data.lat;lng=data.lng;
        }
        const r=await db.prepare("UPDATE tasks SET state='done',normalized=?,lat=?,lng=?,outcome=? WHERE job_id=? AND idx=? AND state='processing' AND worker=? AND EXISTS(SELECT 1 FROM jobs WHERE id=? AND state='running')").bind(normalized,lat,lng,outcome,id,data.idx,String(data.worker),id).run();
        if(!r.meta.changes)fail(409,"任務未領取或已提交");
        return json({ok:true});
      }
      if(action==="stop"){
        if(!["access","schema","network"].includes(data.reason))fail(400,"停止原因不正確");
        await db.prepare("UPDATE jobs SET stop_reason=COALESCE(stop_reason,?) WHERE id=? AND state='running'").bind(data.reason,id).run();return json({ok:true});
      }
      if(action==="merge"){
        if(!["running","merging"].includes(j.state))fail(409,"工作已結束");
        await db.prepare("UPDATE jobs SET state='merging' WHERE id=? AND state='running'").bind(id).run();
        return json({total:j.total,rows:await getRows(db,id),stop_reason:j.stop_reason});
      }
      if(action==="finish"){
        if(j.state!=="merging")fail(409,"工作不在彙整階段");
        const c=await counts(db,id);
        if(data.total!==c.total||data.finished!==c.finished||data.matched!==c.matched)fail(409,"彙整筆數不一致");
        const state=c.finished===c.total&&!j.stop_reason?"completed":"partial";
        await db.prepare("UPDATE jobs SET state=?,summary=? WHERE id=? AND state='merging'").bind(state,JSON.stringify(c),id).run();
        return json({...c,state});
      }
      fail(404,"找不到工作機操作");
    }catch(e){return e instanceof ApiError?json({error:e.message},e.status):json({error:"服務暫時無法處理請求"},500)}
  },
  async scheduled(event,env){await purge(env.DB)}
};