"""Independent, reproducible address coverage and coordinate quality audit.

Never alter a coordinate based on a reference count or an administrative boundary.
The report distinguishes raw source rows, unique normalized doors and point conflicts.
"""
import csv,gzip,hashlib,io,itertools,json,sqlite3,zipfile
from pathlib import Path
from collections import defaultdict
import numpy as np
import requests,shapefile,shapely
from shapely.geometry import shape
from shapely.ops import unary_union
from pyproj import CRS
from address import CITIES

COUNT_SOURCE="https://data.gov.tw/dataset/177733"
COUNT_URL="https://opdadm.moi.gov.tw/api/v1/no-auth/resource/api/dataset/3590D7B3-4CF3-4540-A0E6-05C126C3478C/resource/DA535AAA-10FE-43D5-B3F7-224398B2DC2D/download"
BOUND_SOURCE="https://data.gov.tw/dataset/7441"
BOUND_URL="https://maps.nlsc.gov.tw/download/%E9%84%89%E9%8E%AE%E5%B8%82%E5%8D%80%E7%95%8C%E7%B7%9A%28TWD97%E7%B6%93%E7%B7%AF%E5%BA%A6%29.zip"
BOUND_FALLBACK="https://www.tgos.tw/tgos/VirtualDir/Product/3fe61d4a-ca23-4f45-8aca-4a536f40f290/%E9%84%89%28%E9%8E%AE%E3%80%81%E5%B8%82%E3%80%81%E5%8D%80%29%E7%95%8C%E7%B7%9A1140318.zip"
# NLSC-government-licensed derivative, pinned exactly to the publisher's SHA-256.
# The mirror is never trusted without byte-for-byte checksum and full 368-township validation.
GEOJSON_MIRROR="https://geo.maderaojen.me/datasets/tw-townships/releases/v1/2026-07-04.1/data.geojson"
GEOJSON_SHA256="4ab5da8297a75c3e3fd2cb272642693a91f04299a739897dffc8d7ae029d5196"
GEOJSON_LICENSE="政府資料開放授權條款第1版｜內政部國土測繪中心｜1140318"

def text(s):return str(s or "").strip().replace("台","臺")
def download(url):
    r=requests.get(url,timeout=(20,120));r.raise_for_status();return r.content
def counts(raw):
    for enc in ("utf-8-sig","cp950"):
        try:body=raw.decode(enc);break
        except UnicodeError:pass
    else:raise ValueError("official count CSV encoding")
    out={}
    for row in csv.DictReader(io.StringIO(body)):
        row={text(k):v for k,v in row.items()}
        c=text(row.get("縣市"))
        if c not in CITIES:continue
        n=int(str(row["資料筆數"]).replace(",","").strip())
        if n<=0 or c in out:raise ValueError("duplicate or invalid official city count")
        out[c]={"raw_points":n,"year":row.get("年度"),"update_frequency":row.get("資料更新頻率")}
    if len(out)!=22:raise ValueError("official count report must contain all 22 counties")
    return out
def boundaries(raw):
    out=defaultdict(list)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        shp=next((n for n in names if n.lower().endswith(".shp")),None)
        if not shp:raise ValueError("official boundary shp missing")
        base=shp[:-4];by={n.lower():n for n in names}
        def member(ext):return z.read(by[(base+ext).lower()])
        crs=CRS.from_wkt(member(".prj").decode("utf-8-sig"))
        if not crs.is_geographic:raise ValueError("unexpected district CRS")
        last=None
        for encoding in ("utf-8","cp950"):
            try:
                rd=shapefile.Reader(shp=io.BytesIO(member(".shp")),shx=io.BytesIO(member(".shx")),dbf=io.BytesIO(member(".dbf")),encoding=encoding)
                entries=list(rd.iterShapeRecords());break
            except UnicodeDecodeError as err:last=err
        else:raise ValueError("boundary encoding") from last
        for x in entries:
            d=x.record.as_dict()
            city,district=text(d.get("COUNTYNAME")),text(d.get("TOWNNAME"))
            if city in CITIES and district:
                geo=shapely.make_valid(shape(x.shape.__geo_interface__))
                if not geo.is_empty:out[(city,district)].append(geo)
    if len(out)<368 or len({c for c,d in out})!=22:raise ValueError("incomplete nationwide boundary data")
    return {k:unary_union(v) for k,v in out.items()}
def pinned_geojson_boundaries(raw):
    actual=hashlib.sha256(raw).hexdigest()
    if actual!=GEOJSON_SHA256:
        raise ValueError("derived NLSC boundary checksum mismatch")
    doc=json.loads(raw)
    if doc.get("type")!="FeatureCollection":
        raise ValueError("NLSC boundary GeoJSON must be a FeatureCollection")
    out=defaultdict(list)
    for feature in doc.get("features",[]):
        props={str(k).lower():v for k,v in (feature.get("properties") or {}).items()}
        city=text(props.get("countyname") or props.get("county") or props.get("city"))
        district=text(props.get("townname") or props.get("town") or props.get("district"))
        if city in CITIES and district:
            g=shapely.make_valid(shape(feature["geometry"]))
            if not g.is_empty:out[(city,district)].append(g)
    if len(out)!=368 or len({c for c,_ in out})!=22:
        raise ValueError("pinned NLSC derived boundary coverage invalid: "+str(len(out)))
    return {k:unary_union(v) for k,v in out.items()}

def verified_boundaries():
    """Only accept the official NLSC SHP when geometry, CRS and 22 counties verify."""
    failures=[]
    for url in (BOUND_URL, BOUND_FALLBACK):
        try:
            raw=download(url)
            geo=boundaries(raw)
            return geo,url,hashlib.sha256(raw).hexdigest()
        except Exception as exc:
            failures.append(url+": "+str(exc)[:160])
    try:
        raw=download(GEOJSON_MIRROR)
        result=pinned_geojson_boundaries(raw)
        return result,GEOJSON_MIRROR,hashlib.sha256(raw).hexdigest()
    except Exception as exc:
        failures.append(GEOJSON_MIRROR+": "+str(exc)[:160])
    raise ValueError("all official boundary sources and checksum-verified NLSC mirror failed: "+"; ".join(failures))

def canonical_geo_key(key,full_address,available):
    """Reconcile only provable historical shortened districts; never alter coordinates."""
    if key in available:return key
    city,district=key
    if not full_address.startswith(city+district):return key
    from build_pages import reconcile_district_key
    known={d for c,d in available if c==city}
    new_d,_=reconcile_district_key(full_address,city,district,full_address[len(city+district):],known)
    candidate=(city,new_d)
    return candidate if candidate in available else key

def main():
    import sys
    if "--boundaries-only" in sys.argv:
        result,url,digest=verified_boundaries()
        print("OFFICIAL_BOUNDARIES_VERIFIED "+json.dumps({"districts":len(result),"counties":len({c for c,_ in result}),"url":url,"sha256":digest},ensure_ascii=False),flush=True)
        return
    root=Path("data")
    report=json.loads((root/"real-report.json").read_text(encoding="utf-8"))
    official={};geo={};warnings=[]
    external={}
    for label,source in (("official_counts",COUNT_SOURCE),("district_boundaries",BOUND_SOURCE)):
        try:
            if label=="official_counts":
                raw=download(COUNT_URL);result=counts(raw);url=COUNT_URL;digest=hashlib.sha256(raw).hexdigest()
                official=result
            else:
                result,url,digest=verified_boundaries()
                geo=result
            external[label]={"source":source,"download_url":url,"sha256":digest,"status":"verified","entries":len(result)}
        except Exception as err:
            warnings.append(label+": "+str(err)[:350])
            external[label]={"source":source,"status":"unavailable","error":str(err)[:350]}
    # Refuse a release without independently verified geometry. Otherwise a
    # transient source outage would silently disable the coordinate warning list.
    if len(geo)<368 or len({c for c,d in geo})!=22:
        raise RuntimeError("368行政區界線未通過驗證，拒絕產生失去座標品質檢查的正式資料")
    # TWD97 geographic boundaries differ from WGS84 by much less than this conservative buffer.
    # Buffer is only a review flag (~250m), not a claim of survey precision.
    buffered={k:v.buffer(.0025) for k,v in geo.items()}
    sources={s["city"]:s for s in report["sources"]}
    cities={}
    with sqlite3.connect((root/"address.sqlite").resolve().as_uri()+"?mode=ro",uri=True) as db:
        for c in CITIES:
            s=sources.get(c,{})
            cities[c]={"unique_doors":report["cities"].get(c,0),"source_accepted_rows":s.get("accepted",0),"source_rejected_rows":s.get("rejected",0),"source_kind":s.get("source",{}).get("source_kind","government") if report["cities"].get(c,0) else None,"official_114_raw_points":official.get(c,{}).get("raw_points"),"stored_coordinate_rows":0,"conflicting_addresses":0,"outside_district_review":0,"unassessed_coordinate_rows":0,"reconciled_legacy_coordinate_rows":0,"districts":{}}
        sql="""SELECT city,district,COUNT(*),COUNT(DISTINCT normalized) FROM address WHERE precision='doorplate' GROUP BY city,district"""
        for c,d,n,u in db.execute(sql):
            cities[c]["stored_coordinate_rows"]+=n
            cities[c]["districts"][d]={"coordinate_rows":n,"unique_doors":u,"outside_district_review":0}
        sql="""SELECT city,district,COUNT(*) FROM (SELECT city,district,normalized FROM address WHERE precision='doorplate' GROUP BY city,district,normalized HAVING MIN(latitude)!=MAX(latitude) OR MIN(longitude)!=MAX(longitude)) GROUP BY city,district"""
        for c,d,n in db.execute(sql):cities[c]["conflicting_addresses"]+=n
        samples=[]
        outside_points=set()
        boundary_keys=set(buffered)
        cursor=db.execute("SELECT city,district,normalized,latitude,longitude FROM address WHERE precision='doorplate' ORDER BY city,district")
        while True:
            batch=cursor.fetchmany(40000)
            if not batch:break
            for key,parts in itertools.groupby(batch,key=lambda x:(x[0],x[1])):
                c,d=key
                rows=list(parts)
                record=cities[c]
                grouped=defaultdict(list)
                if key in boundary_keys:
                    grouped[key]=rows
                else:
                    for row in rows:
                        safe=canonical_geo_key(key,row[2],boundary_keys)
                        if safe not in boundary_keys:
                            record["unassessed_coordinate_rows"]+=1
                            continue
                        record["reconciled_legacy_coordinate_rows"]+=1
                        grouped[safe].append(row)
                for safe,rs in grouped.items():
                    x=np.fromiter((row[4] for row in rs),dtype=float,count=len(rs))
                    y=np.fromiter((row[3] for row in rs),dtype=float,count=len(rs))
                    inside=shapely.contains_xy(buffered[safe],x,y)
                    bad=np.flatnonzero(~inside);n=len(bad)
                    record["outside_district_review"]+=n
                    record["districts"][d]["outside_district_review"]+=n
                    for i in bad:
                        row=rs[int(i)]
                        outside_points.add((row[3],row[4]))
                    if n and len(samples)<500:
                        for i in bad[:min(n,500-len(samples))]:
                            row=rs[int(i)]
                            samples.append({"city":c,"district":safe[1],"source_district":d,
                                            "address":row[2],"latitude":row[3],"longitude":row[4]})
    doc={"generated_at":report["generated_at"],"total_unique_doors":report["total_distinct"],"sources":external,"warnings":warnings,"definition":"官方114年度點位原始筆數含不同口徑，不能直接當唯一門牌覆蓋率分母；超出行政區加約250公尺緩衝為待複核點，不移動或猜測座標。","cities":cities,"outside_district_samples":samples,"outside_district_points":sorted([list(p) for p in outside_points])}
    p=root/"quality-report.json";p.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding="utf-8")
    compact={c:{k:v for k,v in d.items() if k!="districts"} for c,d in cities.items()}
    print("ADDRESS_QUALITY_AUDIT "+json.dumps({"sources":external,"warnings":warnings,"cities":compact},ensure_ascii=False),flush=True)
    print("ADDRESS_COORDINATE_REVIEW_SAMPLES "+json.dumps(samples[:30],ensure_ascii=False),flush=True)
if __name__=="__main__":main()
