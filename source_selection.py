"""Government-first source resolution. OA is a distinct, attributable, missing-city fallback."""
import csv,hashlib,io,json,re,time,os
from pathlib import Path
from urllib.parse import urlparse
import requests
from download_audit import fetch,csv_tables,normrow
from real_data import get
from address import CITIES

GOV_CODES=dict(zip(CITIES,"A F H B D E C O I J K N M P Q T G U V X W Z".split()))
OA_CODES=dict(zip(CITIES,"tpe nwt tao txg tnn khh kee hsz cyi hsq mia cha nan yun cyq pif ila hua ttt pen kin lie".split()))
NATIONAL="https://data.gov.tw/datasets/export/csv"
OA_ROOT="https://raw.githubusercontent.com/openaddresses/openaddresses/master/"
GOV_LICENSE="政府資料開放授權條款第1版"
def official_host(url):
    u=urlparse(url);h=u.hostname or ""
    return u.scheme=="https" and (h.endswith(".gov.tw") or h in {"data.taipei","gov.tw"})
def dataset_id(url):
    m=re.fullmatch(r"/dataset/(\d+)/?",urlparse(url or "").path)
    return m[1] if m and urlparse(url or "").hostname=="data.gov.tw" else None
def retry_fetch(url,p,tries=3):
    for i in range(tries):
        try:
            p.unlink(missing_ok=True)
            return fetch(url,p)
        except Exception:
            if i==tries-1:raise
            time.sleep(2**i)
def national_metadata():
    """Metadata is used only for known dataset IDs; never infer a random file as doorplates."""
    p=Path("data/national-catalog.csv");p.parent.mkdir(exist_ok=True)
    try:
        retry_fetch(NATIONAL,p,2)
        out={}
        for _,_,rows in csv_tables(p):
            for row in rows:
                r=normrow(row);i=get(r,"資料集識別碼")
                if i:out.setdefault(i,[]).append(r)
        return out
    except Exception as e:
        print("NATIONAL_CATALOG_UNAVAILABLE "+str(e)[:400],flush=True);return {}
    finally:p.unlink(missing_ok=True)
def official_candidates(spec,metadata):
    """Prefer the registered latest official resource; accept a replacement URL only if unambiguous."""
    group=spec.get("resources") or ([{"url":spec["url"],"alternatives":spec.get("alternatives",[])}] if spec.get("url") else [])
    if spec.get("index") or spec.get("resources"):return group
    hits=metadata.get(dataset_id(spec.get("page")),[])
    urls=set()
    for row in hits:
        if "csv" not in get(row,"檔案格式").lower():continue
        for url in re.findall(r'https://[^\s,;，；<>"]+',get(row,"資料下載網址")):
            if official_host(url):urls.add(url)
    if len(urls)==1:
        url=next(iter(urls))
        if not group or url!=group[0]["url"]:
            # The metadata timestamp describes metadata, not the date of doorplate observations.
            group=[{"url":url,"alternatives":list(dict.fromkeys(v for x in group for v in [x["url"],*x.get("alternatives",[])] if v!=url)),"discovery":"national_catalog"}]
    return group
def resolve_index(spec,path):
    info=retry_fetch(spec["url"],path)
    candidates=[]
    for _,_,rows in csv_tables(path):
        for row in rows:
            r=normrow(row);url=get(r,"地圖網址","下載網址");label=get(r,"檔案名稱","圖資特色")
            m=re.search(r"(11[0-9])年?\D*(\d{1,2})月",label) or re.search(r"(11[0-9])[./_-]?(0[1-9]|1[0-2])(?:\D|$)",label)
            if m and 1<=int(m[2])<=12 and (official_host(url) or (urlparse(url).scheme=="https" and urlparse(url).hostname=="drive.google.com")):
                candidates.append((int(m[1])*100+int(m[2]),url,label))
    if not candidates:raise ValueError("no dated official resources in index")
    newest=max(x[0] for x in candidates)
    return [{"url":u,"label":l,"official_index":info} for date,u,l in candidates if date==newest]
def official_files(spec,metadata,folder,prefer_alternate=False):
    resources=resolve_index(spec,folder/"index.csv") if spec.get("index") else official_candidates(spec,metadata)
    if not resources:raise ValueError("no published official bulk resource")
    files=[]
    for i,res in enumerate(resources):
        errors=[]
        p=folder/f"official-{i}.payload"
        urls=[res["url"],*res.get("alternatives",[])]
        if prefer_alternate and len(urls)>1:urls=urls[1:]+urls[:1]
        for url in urls:
            if not official_host(url) and not(res.get("official_index") and urlparse(url).hostname=="drive.google.com"):
                errors.append("not linked by approved government source: "+url);continue
            try:
                info=retry_fetch(url,p)
                # Reject index, HTML, XML, error files before accepting the candidate.
                tables=csv_tables(p);name,headers,_=next(tables);tables.close()
                if len(headers)<3:raise ValueError("not a data table")
                files.append({**res,**info,"file":str(p),"headers":headers});break
            except Exception as e:errors.append(url+" "+str(e)[:250])
        else:raise ValueError("official resource failed: "+"; ".join(errors))
    return files
def oa_config(city):
    code=OA_CODES[city];path=f"sources/tw/{code}/regionwide.json"
    r=requests.get(OA_ROOT+path,timeout=(10,30))
    if r.status_code==404:
        # Inspect the county directory even when there is no regionwide file.
        headers={"Accept":"application/vnd.github+json"}
        token=os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if token:headers["Authorization"]="Bearer "+token
        directory=requests.get("https://api.github.com/repos/openaddresses/openaddresses/contents/sources/tw/"+code,headers=headers,timeout=(10,30))
        if directory.status_code==404:raise ValueError("OA has no county source directory")
        directory.raise_for_status()
        names=[x["name"] for x in directory.json() if x.get("name","").endswith(".json")]
        raise ValueError("OA has no licensed complete-county CSV source; district/other definitions: "+",".join(names))
    r.raise_for_status();obj=r.json()
    layers=obj.get("layers",{}).get("addresses",[])
    accepted=[]
    for layer in layers:
        lic=layer.get("license") or {};conform=layer.get("conform") or {}
        url=layer.get("data","");upstream=layer.get("website","")
        if not official_host(upstream):continue
        if not (official_host(url) or (urlparse(url).scheme=="https" and urlparse(url).hostname=="data.openaddresses.io")):continue
        if lic.get("text")!="CC BY 4.0" or lic.get("url") not in ("https://data.gov.tw/license","https://creativecommons.org/licenses/by/4.0/") or not lic.get("attribution name"):continue
        if conform.get("format")!="csv" or conform.get("srs") not in ("EPSG:4326","EPSG:3825","EPSG:3826") or not isinstance(conform.get("lat"),str) or not isinstance(conform.get("lon"),str):continue
        accepted.append({"url":url,"crs":conform["srs"],"latitude_field":conform["lat"],"longitude_field":conform["lon"],"upstream_page":upstream,"attribution":lic["attribution name"],"license":"CC BY 4.0","license_url":lic["url"],"page":"https://github.com/openaddresses/openaddresses/blob/master/"+path,"config_sha256":hashlib.sha256(r.content).hexdigest(),"source_kind":"openaddresses","conform":conform})
    if len(accepted)!=1:raise ValueError("OA source missing/ambiguous or provenance, license, CRS not verified")
    return accepted[0]
def oa_files(city,folder):
    spec=oa_config(city)
    p=folder/"oa.payload";info=retry_fetch(spec["url"],p,2)
    return spec,[{**info,"file":str(p)}]
