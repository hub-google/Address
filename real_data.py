"""Government-only doorplate ingestion. No synthetic fallback, no guessed CRS."""
import argparse, csv, hashlib, io, json, os, re, sqlite3, sys, time, unicodedata, zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import requests
from pyproj import Transformer
from address import init, insert, lookup, CITIES, clean, door_and_floor

ROOT=Path("data")
RAW=ROOT/"raw"
REPORT=ROOT/"real-report.json"
SESSION=requests.Session()
SESSION.headers["User-Agent"]="Address/1.0 government open data importer"
def download(url,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".part")
    for attempt in range(3):
        try:
            h=hashlib.sha256(); n=0
            with SESSION.get(url,stream=True,timeout=(20,120)) as r:
                r.raise_for_status()
                with temp.open("wb") as f:
                    for chunk in r.iter_content(1024*1024):
                        if not chunk: continue
                        n+=len(chunk)
                        if n>2*1024**3: raise ValueError("source exceeds 2 GiB")
                        h.update(chunk); f.write(chunk)
            if not n: raise ValueError("empty source")
            temp.replace(path)
            return {"file":str(path),"bytes":n,"sha256":h.hexdigest(),"url":url}
        except Exception:
            temp.unlink(missing_ok=True)
            if attempt==2: raise
            time.sleep(2**attempt)
def rows(path):
    # Accept only real CSV (or CSV in ZIP). Reject HTML/login responses.
    data=path.read_bytes()
    if zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            items=[i for i in z.infolist() if i.filename.lower().endswith(".csv") and not i.is_dir()]
            if not items or sum(i.file_size for i in items)>2*1024**3: raise ValueError("unsupported archive")
            for i in items:
                yield from csv_text(z.read(i))
    else:
        yield from csv_text(data)
def csv_text(data):
    for enc in ("utf-8-sig","cp950"):
        try: s=data.decode(enc); break
        except UnicodeDecodeError: continue
    else: raise ValueError("unsupported encoding")
    if s.lstrip().startswith("<"): raise ValueError("HTML/XML instead of CSV")
    reader=csv.DictReader(io.StringIO(s))
    if not reader.fieldnames or len(reader.fieldnames)<2: raise ValueError("not CSV")
    for row in reader:
        yield {key(k):str(v or "").strip() for k,v in row.items() if k is not None}
def key(s):
    return re.sub(r"[\s\ufeff_\-()（）\[\],、]+","",unicodedata.normalize("NFKC",s)).lower()
def get(r,*names):
    for name in names:
        if key(name) in r and r[key(name)]: return r[key(name)]
    return ""
def statistical_district_code(code):
    # MOI/NLSC 8-digit codes: metropolitan city prefix CC000 + district ordinal*10.
    # DGBAS metropolitan statistical codes: CC + 3-digit ordinal + 00.
    # Example verified against both Tainan government code tables:
    # 67000010 -> 6700100; 67000370 -> 6703700.
    if not re.fullmatch(r"\d{8}",code) or not code.endswith("0"):return None
    if code[:5] in {"63000","64000","65000","66000","67000","68000"}:
        ordinal=int(code[5:])//10
        return code[:2]+f"{ordinal:03d}00" if ordinal else None
    return code[:-1] if code.startswith(("100","090")) else None

def district_map(spec):
    # DGBAS administrative-area codes: https://www.stat.gov.tw/public/Attachment/552516281BYSD8TA1.pdf
    # Taoyuan source uses seven-digit statistical codes, not NLSC's eight-digit MOI codes.
    fixed={}
    if spec["city"]=="桃園市":
        names="桃園區 中壢區 大溪區 楊梅區 蘆竹區 大園區 龜山區 八德區 龍潭區 平鎮區 新屋區 觀音區 復興區".split()
        fixed={f"68{i:03d}00":name for i,name in enumerate(names,1)}
    url="https://api.nlsc.gov.tw/other/ListTown1/"+spec["code"]
    p=RAW/(spec["city"]+"-districts.xml")
    try:
        download(url,p)
        root=ET.parse(p).getroot()
    except Exception:
        if fixed: return fixed
        raise
    m=dict(fixed)
    for e in root.iter():
        fields={x.tag.rsplit("}",1)[-1].lower(): (x.text or "").strip() for x in e}
        name=next((v for k,v in fields.items() if k in ("townname","townname01","name") and v),"")
        if not name: continue
        for k in ("towncode","towncode01"):
            if fields.get(k):
                code=fields[k];m[code]=name
                # Seven-digit legacy codes: only use exact eight-digit codes with a terminal zero.
                legacy=statistical_district_code(code)
                if legacy and legacy not in m:m[legacy]=name
                m[name]=name
    if not m: raise ValueError("NLSC district XML not recognized")
    return m
def suffix(s,unit):
    if not s or s in ("0","-","NULL","null"): return ""
    return s if s.endswith(unit) or (unit=="號" and "號" in s) else s+unit
def convert(row,spec,m,transform):
    district=get(row,"行政區","鄉鎮市區名稱","district","townname")
    code=get(row,"鄉鎮市區代碼","areacode","towncode","鄉鎮市區代碼(鄉鎮市區代碼)","地址-行政區域代碼","鄉鎮市區")
    if not district: district=m.get(code,"")
    if not district: raise ValueError("unknown district "+code)
    street=get(row,"街路段","街_路段","街、路段","streetroadsection","street、road、section","街路段(街路段)","街或路段")
    if not street:
        street=get(row,"street","街")+get(row,"road","路")
        sec=get(row,"section","段","路段")
        if sec: street+=suffix(sec,"段")
    area=get(row,"area","地區","地區(地區)")
    village=get(row,"village","村里","村里(村里)")
    # Use locality fields when no road name exists; do not concatenate duplicate names.
    locality=street or area or village
    if not locality: raise ValueError("missing road or locality")
    if street and area and area not in street: locality+=area
    addr=spec["city"]+district+locality+suffix(get(row,"lane","巷","巷(巷)"),"巷")+suffix(get(row,"alley","弄","弄(弄)"),"弄")+suffix(get(row,"number","號","號(號)","號樓","HouseNumber"),"號")
    if spec["crs"]=="EPSG:4326":
        x=get(row,"WGS84經度","longitude","lon")
        y=get(row,"WGS84緯度","latitude","lat")
    else:
        x=get(row,"x_3826","橫座標","橫坐標","TWD97橫坐標","橫座標(TWD97二度分帶座標)","橫座標[E 坐標]","XCoordinate")
        y=get(row,"y_3826","縱座標","縱坐標","TWD97縱坐標","縱座標(TWD97二度分帶座標)","縱座標[N 坐標]","YCoordinate")
    if not x or not y: raise ValueError("missing coordinate")
    lon,lat=transform(float(x),float(y))
    return addr,lat,lon
def parse_doorplate(addr):
    # The official source includes registered floors. Only explicit recognized floor
    # syntax is reduced to the building entrance. The address engine retains the
    # user's floor in output, and refuses conflicting coordinates.
    s=clean(addr)
    # Registered floor suffix without a separator: 215號2樓1 -> 215號2樓之1.
    s=re.sub(r"(號(?:之\d+)?\d+樓)(\d+)$",r"\1之\2",s)
    base,floor=door_and_floor(s)
    return base
def process(spec,db,prefetched=None):
    city=spec["city"]; result={"city":city,"source":spec,"status":"unavailable","accepted":0,"rejected":0}
    if not spec.get("url"): return result
    path=RAW/(city+".csv")
    try:
        result["raw"]=prefetched if prefetched is not None else download(spec["url"],path)
        if isinstance(result["raw"],str): raise ValueError(result["raw"])
        if spec.get("index"):
            # Taichung publishes a CSV catalog of monthly source files, not the data itself.
            links=[]
            for row in rows(path):
                link=get(row,"地圖網址","下載網址")
                label=get(row,"檔案名稱","圖資特色")
                if link.startswith(("https://","http://")):
                    host=urlparse(link).hostname or ""
                    if host=="taichung.gov.tw" or host.endswith(".taichung.gov.tw"):
                        links.append((label,link.replace("http://","https://",1) if link.startswith("http://") else link))
                    else: print("TAICHUNG_EXTERNAL_LINK_REVIEW "+json.dumps({"label":label,"host":host,"url":link},ensure_ascii=False),flush=True)
            if not links: raise ValueError("no trusted monthly data link")
            def month(v):
                m=re.search(r"115年?\D*(\d{1,2})月",v[0]) or re.search(r"115[./_-]?(0[1-9]|1[0-2])(?:\D|$)",v[0])
                return int(m[1]) if m and 1<=int(m[1])<=12 else -1
            dated=[x for x in links if month(x)>0]
            if not dated: raise ValueError("monthly version cannot be verified")
            label,link=max(dated,key=month)
            spec=dict(spec,version=label)
            path=RAW/(city+"-doorplates.csv")
            result["data"]=download(link,path)
        if not spec.get("crs"):
            result["status"]="downloaded_crs_unconfirmed"
            return result
        m=district_map(spec)
        t=Transformer.from_crs(spec["crs"],"EPSG:4326",always_xy=True).transform
        errors=[]; reasons=Counter(); floor_rows=0
        db.execute("SAVEPOINT city_import")
        try:
            for row in rows(path):
                try:
                    addr,lat,lon=convert(row,spec,m,t)
                    base=parse_doorplate(addr)
                    if base!=clean(addr): floor_rows+=1
                    insert(db,base,lat,lon,spec["source"],spec["page"],spec["version"])
                    result["accepted"]+=1
                except (ValueError,TypeError,KeyError,OverflowError) as exc:
                    result["rejected"]+=1
                    reasons[str(exc).split(" unknown")[0]]+=1
                    if len(errors)<8: errors.append({"reason":str(exc),"number":get(row,"number","號","號(號)")[:40],"district_code":get(row,"areacode","鄉鎮市區代碼","鄉鎮市區代碼(鄉鎮市區代碼)")})
            result["errors"]=errors
            result["rejection_reasons"]=dict(reasons.most_common(20))
            result["floor_rows"]=floor_rows
            total=result["accepted"]+result["rejected"]
            if result["accepted"]<1000:
                raise ValueError("source has fewer than 1000 individually verified rows")
            result["parse_rate"]=result["accepted"]/total
            db.execute("RELEASE city_import")
            result["status"]="imported" if result["parse_rate"]>=0.95 else "partial_imported"
        except Exception:
            db.execute("ROLLBACK TO city_import"); db.execute("RELEASE city_import")
            raise
    except Exception as e:
        result["status"]="failed"
        result["error"]=str(e)[:500]
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--cities",nargs="+");p.add_argument("--reuse-raw",action="store_true");p.add_argument("--extend",action="store_true");p.add_argument("--allow-partial",action="store_true");a=p.parse_args()
    ROOT.mkdir(exist_ok=True); RAW.mkdir(exist_ok=True)
    tmp=ROOT/"address.next.sqlite"; tmp.unlink(missing_ok=True)
    prior_report=None
    if a.extend and (ROOT/"address.sqlite").exists() and REPORT.exists():
        prior_report=json.loads(REPORT.read_text(encoding="utf-8"))
        with sqlite3.connect(ROOT/"address.sqlite") as old, sqlite3.connect(tmp) as new: old.backup(new)
    db=sqlite3.connect(tmp); init(db)
    catalog=json.loads(Path("sources/catalog.json").read_text(encoding="utf-8"))
    if a.cities: catalog=[x for x in catalog if x["city"] in a.cities]
    report={"generated_at":datetime.now(timezone.utc).isoformat(),"sources":list(prior_report["sources"]) if prior_report else [],"cities":{},"samples":[]}
    if prior_report:
        existing={r["city"] for r in report["sources"] if r["status"] in ("imported","partial_imported")}
        catalog=[x for x in catalog if x["city"] not in existing]
        selected={x["city"] for x in catalog}
        report["sources"]=[r for r in report["sources"] if r["city"] not in selected]
    def prefetch(spec):
        if not spec.get("url"): return None
        path=RAW/(spec["city"]+".csv")
        try:
            if a.reuse_raw and path.exists():
                with path.open("rb") as stream: sha=hashlib.file_digest(stream,"sha256").hexdigest()
                return {"file":str(path),"bytes":path.stat().st_size,"sha256":sha,"url":spec["url"]}
            return download(spec["url"],path)
        except Exception as e: return str(e)
    # Download concurrently; each importer writes to SQLite sequentially.
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending=[pool.submit(prefetch,spec) for spec in catalog]
        for spec,future in zip(catalog,pending):
            r=process(spec,db,future.result()); report["sources"].append(r)
            print("SOURCE_RESULT "+json.dumps(r,ensure_ascii=False),flush=True)
            db.commit()
            # Do not replace the prior complete report before the new database is ready.
    # A requested new city must be imported, otherwise fail and retain old database.
    if a.extend and a.cities and not a.allow_partial and any(not any(r["city"]==c and r["status"] in ("imported","partial_imported") for r in report["sources"]) for c in a.cities):
        db.close();tmp.unlink(missing_ok=True);raise SystemExit("Requested city import failed; existing database preserved")
    # The full audit below is authoritative.
    counts=dict(db.execute("SELECT city,COUNT(DISTINCT normalized) FROM address GROUP BY city"))
    report["cities"]={c:counts.get(c,0) for c in CITIES}; report["total_distinct"]=sum(counts.values())
    # Select only actual imported rows; round-trip fullwidth/台 spelling; no synthetic coordinates.
    for city in counts:
        for (addr,) in db.execute("SELECT normalized FROM address WHERE city=? GROUP BY normalized HAVING COUNT(DISTINCT printf('%!.17g,%!.17g',latitude,longitude))=1 AND COUNT(*)<51 LIMIT 3",(city,)):
            raw=addr.replace("臺","台",1).translate(str.maketrans("0123456789","０１２３４５６７８９"))
            r=lookup(db,raw)
            if r["status"]!="matched" or r["normalized_address"]!=addr:
                raise RuntimeError("real address round-trip failed: "+addr)
            report["samples"].append(r)
    # Include requested public landmark if present, without inventing coordinates.
    for a in ["北市信義區市府路１號","新北市板橋區中山路一段161號","桃園市桃園區縣府路1號"]:
        report["samples"].append(lookup(db,a))
    if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise RuntimeError("SQLite integrity failed")
    db.close()
    if report["total_distinct"]:
        os.replace(tmp,ROOT/"address.sqlite")
    else: tmp.unlink(missing_ok=True)
    REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("REAL_DATA_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
    if not report["total_distinct"]: raise SystemExit("No verified government doorplates imported")
if __name__=="__main__": main()
