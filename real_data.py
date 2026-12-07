"""Government-only doorplate ingestion. No synthetic fallback, no guessed CRS."""
import csv, hashlib, io, json, os, re, sqlite3, sys, time, unicodedata, zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import requests
from pyproj import Transformer
from address import init, insert, lookup, CITIES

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
    return re.sub(r"[\s_\-()（）,、]+","",unicodedata.normalize("NFKC",s)).lower()
def get(r,*names):
    for name in names:
        if key(name) in r and r[key(name)]: return r[key(name)]
    return ""
def district_map(spec):
    url="https://api.nlsc.gov.tw/other/ListTown1/"+spec["code"]
    p=RAW/(spec["city"]+"-districts.xml")
    download(url,p)
    root=ET.parse(p).getroot()
    m={}
    for e in root.iter():
        fields={x.tag.rsplit("}",1)[-1].lower(): (x.text or "").strip() for x in e}
        name=next((v for k,v in fields.items() if k in ("townname","townname01","name") and v),"")
        if not name: continue
        for k in ("towncode","towncode01"):
            if fields.get(k): m[fields[k]]=name
    if not m: raise ValueError("NLSC district XML not recognized")
    return m
def suffix(s,unit):
    if not s or s in ("0","-","NULL","null"): return ""
    return s if s.endswith(unit) or (unit=="號" and "號" in s) else s+unit
def convert(row,spec,m,transform):
    district=get(row,"行政區","鄉鎮市區名稱","district","townname")
    code=get(row,"鄉鎮市區代碼","areacode","towncode","鄉鎮市區代碼(鄉鎮市區代碼)")
    if not district: district=m.get(code,"")
    if not district: raise ValueError("unknown district "+code)
    street=get(row,"街路段","街_路段","街、路段","streetroadsection","street、road、section","街路段(街路段)")
    if not street:
        street=get(row,"street","街")+get(row,"road","路")
        sec=get(row,"section","段")
        if sec: street+=suffix(sec,"段")
    area=get(row,"area","地區")
    village=get(row,"village","村里","村里(村里)")
    # Use locality fields when no road name exists; do not concatenate duplicate names.
    locality=street or area or village
    if not locality: raise ValueError("missing road or locality")
    if street and area and area not in street: locality+=area
    addr=spec["city"]+district+locality+suffix(get(row,"lane","巷","巷(巷)"),"巷")+suffix(get(row,"alley","弄","弄(弄)"),"弄")+suffix(get(row,"number","號","號(號)"),"號")
    if spec["crs"]=="EPSG:4326":
        x=get(row,"WGS84經度","longitude","lon")
        y=get(row,"WGS84緯度","latitude","lat")
    else:
        x=get(row,"x_3826","橫座標","橫坐標","TWD97橫坐標","橫座標(TWD97二度分帶座標)")
        y=get(row,"y_3826","縱座標","縱坐標","TWD97縱坐標","縱座標(TWD97二度分帶座標)")
    if not x or not y: raise ValueError("missing coordinate")
    lon,lat=transform(float(x),float(y))
    return addr,lat,lon
def process(spec,db):
    city=spec["city"]; result={"city":city,"source":spec,"status":"unavailable","accepted":0,"rejected":0}
    if not spec.get("url"): return result
    path=RAW/(city+".csv")
    try:
        result["raw"]=download(spec["url"],path)
        if spec.get("index"):
            # Taichung publishes a CSV catalog of monthly source files, not the data itself.
            links=[]
            for row in rows(path):
                link=get(row,"地圖網址","下載網址")
                label=get(row,"檔案名稱","圖資特色")
                if link.startswith("https://") and "taichung.gov.tw" in (urlparse(link).hostname or "") and (urlparse(link).hostname or "").endswith(".taichung.gov.tw"):
                    links.append((label,link))
            if not links: raise ValueError("no trusted monthly data link")
            def month(v):
                m=re.search(r"115年?\D*(\d{1,2})月",v[0])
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
        errors=[]
        db.execute("SAVEPOINT city_import")
        try:
            for row in rows(path):
                try:
                    addr,lat,lon=convert(row,spec,m,t)
                    insert(db,addr,lat,lon,spec["source"],spec["page"],spec["version"])
                    result["accepted"]+=1
                except (ValueError,TypeError,KeyError,OverflowError) as exc:
                    result["rejected"]+=1
                    if len(errors)<8: errors.append(str(exc))
            result["errors"]=errors
            total=result["accepted"]+result["rejected"]
            if total<1000 or result["accepted"]/total<0.95:
                raise ValueError("source rejected by minimum row/95% parse gate")
            db.execute("RELEASE city_import")
            result["status"]="imported"
        except Exception:
            db.execute("ROLLBACK TO city_import"); db.execute("RELEASE city_import")
            raise
    except Exception as e:
        result["status"]="failed"
        result["error"]=str(e)[:500]
    return result
def main():
    ROOT.mkdir(exist_ok=True); RAW.mkdir(exist_ok=True)
    tmp=ROOT/"address.next.sqlite"; tmp.unlink(missing_ok=True)
    db=sqlite3.connect(tmp); init(db)
    catalog=json.loads(Path("sources/catalog.json").read_text(encoding="utf-8"))
    report={"generated_at":datetime.now(timezone.utc).isoformat(),"sources":[],"cities":{},"samples":[]}
    for spec in catalog:
        r=process(spec,db); report["sources"].append(r)
        print("SOURCE_RESULT "+json.dumps(r,ensure_ascii=False),flush=True)
        db.commit()
    counts=dict(db.execute("SELECT city,COUNT(DISTINCT normalized) FROM address GROUP BY city"))
    report["cities"]={c:counts.get(c,0) for c in CITIES}; report["total_distinct"]=sum(counts.values())
    # Select only actual imported rows; round-trip fullwidth/台 spelling; no synthetic coordinates.
    for city in counts:
        for (addr,) in db.execute("SELECT normalized FROM address WHERE city=? GROUP BY normalized HAVING COUNT(DISTINCT printf('%.8f,%.8f',latitude,longitude))=1 LIMIT 3",(city,)):
            raw=addr.replace("臺","台").translate(str.maketrans("0123456789","０１２３４５６７８９"))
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
