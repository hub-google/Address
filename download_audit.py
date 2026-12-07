"""Full-file audit. Never treat a metadata page, index, or partial API response as a doorplate dataset."""
import argparse,csv,io,json,hashlib,math,re,zipfile,unicodedata,sys
from pathlib import Path
from urllib.parse import urlparse
import requests,gdown
from real_data import key,get
from pyproj import Transformer
from collections import Counter
ROOT=Path("download-audit")
def fetch(url,p):
    host=urlparse(url).hostname
    if host=="drive.google.com":
        m=re.fullmatch(r"/file/d/([A-Za-z0-9_-]+)/view/?",urlparse(url).path)
        if not m:raise ValueError("unsupported public Drive link")
        if not gdown.download(id=m[1],output=str(p),quiet=True):raise ValueError("Drive download failed")
    else:
        with requests.get(url,stream=True,timeout=(12,90),headers={"User-Agent":"Address/1.0 open data validation","Accept":"*/*","Accept-Encoding":"identity"}) as r:
            r.raise_for_status()
            if r.status_code!=200:raise ValueError("not a full HTTP 200 response")
            size=0
            with p.open("wb") as f:
                for b in r.iter_content(1024*1024):
                    if not b:continue
                    size+=len(b)
                    if size>1024**3:raise ValueError("file exceeds 1 GiB")
                    f.write(b)
            if r.headers.get("Content-Length") and not r.headers.get("Content-Encoding") and size!=int(r.headers["Content-Length"]):raise ValueError("truncated file")
    if not p.is_file() or not p.stat().st_size:raise ValueError("empty download")
    return {"url":url,"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
def csv_tables(p):
    data=p.read_bytes()
    if data[:2]==b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.testzip():raise ValueError("ZIP CRC failed")
            items=[x for x in z.infolist() if x.filename.lower().endswith(".csv") and not x.is_dir() and not any(part.startswith("._") or part=="__MACOSX" for part in Path(x.filename).parts)]
            if items:
                for item in items:yield from decode_csv(z.read(item),item.filename)
                return
            if "xl/workbook.xml" in z.namelist():
                from openpyxl import load_workbook
                wb=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
                for ws in wb:
                    rows=ws.values;headers=[str(v or "") for v in next(rows,[])]
                    yield ws.title,headers,(dict(zip(headers,r)) for r in rows)
                return
            raise ValueError("ZIP contains no CSV or XLSX")
    yield from decode_csv(data,p.name)
def decode_csv(data,name):
    for enc in ("utf-8-sig","cp950","big5hkscs","utf-16","gb18030"):
        try:t=data.decode(enc);break
        except UnicodeError:continue
    else:raise ValueError("unrecognized encoding "+json.dumps({"name":name,"bytes":len(data),"first_24_hex":data[:24].hex()},ensure_ascii=False))
    t=t.lstrip("\ufeff")
    if "\x00" in t[:2048] or t.lstrip().startswith(("<","{","[")):raise ValueError("HTML/XML/JSON instead of full CSV")
    r=csv.DictReader(io.StringIO(t),strict=True)
    if not r.fieldnames or len(r.fieldnames)<3:raise ValueError("not a data CSV")
    yield name,r.fieldnames,r
def normrow(row):return {key(str(k)):str(v or "").strip() for k,v in row.items() if k is not None}
def validate(p,spec):
    reports=[]
    for name,headers,rows in csv_tables(p):
        n=valid=0; xs=[];ys=[]; districts=Counter(); points=set(); geo=[]
        transformer=Transformer.from_crs(spec["crs"],"EPSG:4326",always_xy=True) if spec.get("crs") else None
        for raw in rows:
            if None in raw:raise ValueError("CSV row wider than header")
            r=normrow(raw)
            if not any(r.values()):continue
            n+=1
            district=get(r,"行政區","鄉鎮市區名稱","district","town","townname","鄉鎮市區","鄉鎮市區代碼","TownCode","areacode","鄉鎮市區代碼(鄉鎮市區代碼)","地址-行政區域代碼")
            house=get(r,"號","號樓","number","HouseNumber","號(號)")
            address=get(r,"地址","完整地址","門牌地址","address","ADDRESSALL","全名")
            loc=get(r,"街路段","街_路段","街或路段","街路段(街路段)","streetroadsection","street","road","街","地區","area","村里","village","村里(村里)")
            x=get(r,spec.get("longitude_field",""),"WGS84經度","longitude","lon","經度","x_4326","x_3826","橫座標","橫坐標","TWD97橫坐標","TWD97橫座標","橫座標(TWD97二度分帶座標)","橫座標[E 坐標]","XCoordinate","X","橫座標(橫座標)")
            y=get(r,spec.get("latitude_field",""),"WGS84緯度","latitude","lat","緯度","y_4326","y_3826","縱座標","縱坐標","TWD97縱坐標","TWD97縱座標","縱座標(TWD97二度分帶座標)","縱座標[N 坐標]","YCoordinate","Y","縱座標(縱座標)")
            try:
                a,b=float(x),float(y)
                if not (math.isfinite(a) and math.isfinite(b)):continue
                if not ((117<=a<=123 and 20<=b<=27) or (0<a<500000 and 2200000<b<3100000)):continue
                if not ((address and re.search(r"[0-9０-９一二三四五六七八九十]+(?:之[0-9０-９]+)?號",address)) or (district and house and loc)):continue
                if transformer:
                    lon,lat=transformer.transform(a,b)
                    if not (117<=lon<=123 and 20<=lat<=27):continue
                    # Conservative county bounds are a sanity check, not a claim of survey precision.
                    bounds={"基隆市":(121.60,121.86,25.03,25.25),"新竹市":(120.83,121.09,24.68,24.89),"彰化縣":(119.80,120.75,23.70,24.25),"南投縣":(120.58,121.42,23.42,24.32),"雲林縣":(119.95,120.80,23.47,23.88),"金門縣":(118.10,118.60,24.35,24.62),"臺東縣":(120.60,122.00,21.85,23.55),"澎湖縣":(119.10,119.95,23.12,23.89)}
                    box=bounds.get(spec["city"])
                    if box and not(box[0]<=lon<=box[1] and box[2]<=lat<=box[3]):continue
                    if len(geo)<1000:geo.append((lon,lat))
                valid+=1;districts[district or spec.get("district","full-address")]+=1
                if len(points)<10000:points.add((a,b))
                if len(xs)<1000:xs.append(a);ys.append(b)
            except (ValueError,TypeError):continue
        ratio=valid/max(n,1)
        if n<1000 or ratio<0.90 or len(points)<100:raise ValueError("insufficient usable doorplate rows: "+json.dumps({"file":name,"rows":n,"valid":valid,"headers":headers,"points":len(points)},ensure_ascii=False))
        reports.append({"file":name,"headers":headers,"rows":n,"valid_rows":valid,"valid_rate":ratio,"districts":dict(districts),"coordinate_range_sample":[min(xs),max(xs),min(ys),max(ys)],"wgs84_range_sample":[min(x[0] for x in geo),max(x[0] for x in geo),min(x[1] for x in geo),max(x[1] for x in geo)] if geo else None})
    if not reports:raise ValueError("no data tables")
    return reports
def main():
    p=argparse.ArgumentParser();p.add_argument("--city",required=True);a=p.parse_args()
    spec=next(s for s in json.loads(Path("sources/download-audit.json").read_text()) if s["city"]==a.city)
    ROOT.mkdir(exist_ok=True);p=ROOT/"payload"
    result={"city":a.city,"source_page":spec.get("page"),"status":"failed","attempts":[]}
    try:
        resources=spec.get("resources") or ([{"url":spec["url"],"alternatives":spec.get("alternatives",[])}] if spec.get("url") else [])
        if spec.get("index"):
            info=fetch(spec["url"],p)
            candidates=[]
            for _,_,rows in csv_tables(p):
                for row in rows:
                    r=normrow(row);url=get(r,"地圖網址","下載網址");label=get(r,"檔案名稱","圖資特色")
                    m=re.search(r"(11[0-9])年?\D*(\d{1,2})月",label) or re.search(r"(11[0-9])[./_-]?(0[1-9]|1[0-2])(?:\D|$)",label)
                    if m and 1<=int(m[2])<=12 and (urlparse(url).hostname=="drive.google.com" or (urlparse(url).hostname or "").endswith(".taichung.gov.tw")):
                        candidates.append((int(m[1])*100+int(m[2]),url,label))
            result["index"]=info;result["index_candidates"]=candidates
            if not candidates:raise ValueError("no dated official index resources")
            newest=max(x[0] for x in candidates)
            resources=[{"url":u,"label":l} for date,u,l in candidates if date==newest]
        if not resources:raise ValueError("no verified open bulk file")
        files=[]
        for resource in resources:
            ok=False
            for url in [resource["url"],*resource.get("alternatives",[])]:
                try:
                    p.unlink(missing_ok=True)
                    info=fetch(url,p)
                    tables=validate(p,{**spec,**resource})
                    files.append({**info,"tables":tables});ok=True;break
                except Exception as e:
                    result["attempts"].append({"url":url,"error":str(e)[:1600]})
            if not ok:raise ValueError("required resource failed: "+resource["url"])
        result["files"]=files
        result["rows"]=sum(t["rows"] for f in files for t in f["tables"])
        result["valid_rows"]=sum(t["valid_rows"] for f in files for t in f["tables"])
        result["status"]="format_verified" if spec.get("crs") and spec.get("license","").startswith("政府資料開放授權") else "format_verified_crs_or_license_pending"
    except Exception as e:result["error"]=str(e)[:1600]
    # A government-derived snapshot is a complete-city fallback, not a replacement
    # for only one failed district file. Never claim it is the latest official edition.
    if result["status"]!="format_verified" and spec.get("backup"):
        result["primary_status"]=result["status"]
        backup=spec["backup"]
        try:
            p.unlink(missing_ok=True)
            info=fetch(backup["url"],p)
            tables=validate(p,{**spec,**backup})
            result["backup_files"]=[{**info,"tables":tables,"provenance":backup}]
            result["backup_rows"]=sum(t["rows"] for t in tables)
            result["backup_valid_rows"]=sum(t["valid_rows"] for t in tables)
            result["backup_status"]="format_verified" if backup.get("crs") and spec.get("license","").startswith("政府資料開放授權") else "format_verified_license_pending"
        except Exception as e:
            result["backup_status"]="failed"
            result["backup_error"]=str(e)[:1600]
    try:
        pass
    finally:
        p.unlink(missing_ok=True);(ROOT/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print("DOWNLOAD_AUDIT "+json.dumps(result,ensure_ascii=False),flush=True)
    if result["status"]!="format_verified" and result.get("backup_status")!="format_verified":sys.exit(1)
if __name__=="__main__":main()
