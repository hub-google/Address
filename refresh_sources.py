"""One refresh, two independent source providers, atomic county replacement."""
import argparse,hashlib,json,os,re,sqlite3,unicodedata,shutil,math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from pyproj import Transformer
from address import CITIES,init,insert,clean,split
from real_data import district_map,get,suffix,parse_doorplate
from download_audit import csv_tables,normrow
from source_selection import GOV_CODES,GOV_LICENSE,national_metadata,official_files,oa_files

ROOT=Path("data")
GOOD={"imported","partial_imported"}
# Scope guard: rough geographic envelope only; authoritative district names are also required.
BOUNDS={"金門縣":(118.10,118.60,24.35,24.62),"澎湖縣":(119.10,119.95,23.12,23.89),"連江縣":(119.85,120.55,25.85,26.45),"臺東縣":(120.60,122.00,21.85,23.55),"基隆市":(121.60,121.86,25.03,25.25),"新竹市":(120.83,121.09,24.68,24.89),"南投縣":(120.58,121.42,23.42,24.32),"雲林縣":(119.95,120.80,23.47,23.88),"彰化縣":(119.80,120.75,23.70,24.25)}
def text(s):return unicodedata.normalize("NFKC",str(s or "")).strip()
def source_house_number(house,spec):
    """Source-only encoding; do not change normal user addresses or guess unknown suffixes."""
    house=re.sub(r"\s+","",text(house))
    # Real import diagnostics: Hsinchu County and Yunlin number fields use I-
    # between the door number and an optional explicit floor. OA's published
    # conform independently separates the leading number from its unit.
    if spec["city"] in ("新竹縣","雲林縣") and "I-" in house:
        # Unambiguous explicit floor/unit variants only. Bare digits after I- stay rejected.
        house=re.sub(r"(I-[0-9]+)[fF](?:[-之]([0-9]+))?$",lambda m:m[1]+"樓"+("之"+m[2] if m[2] else ""),house)
        house=re.sub(r"(I-[0-9]+樓)(?:[-－]?)([0-9]+)$",r"\1之\2",house)
        house=re.sub(r"(I-[0-9]+樓)-([0-9]+)$",r"\1之\2",house)
        m=re.fullmatch(r"([0-9]+(?:之[0-9]+)?)(?:號)?I-((?:[0-9零〇一二兩三四五六七八九十百]+樓(?:之[0-9零〇一二三四五六七八九十]+)?|地下(?:室|[0-9一二三四五六七八九十]+樓))?)",house)
        if not m:raise ValueError("unrecognized source doorplate unit")
        return m[1]+"號"+m[2]
    return re.sub(r"^(\d+號(?:之\d+)?)(\d+)樓(\d+)$",r"\1\2樓之\3",house)

def city_row(row,spec,m,transform):
    city=spec["city"]
    d=get(row,"行政區","鄉鎮市區名稱","district","town","townname","鄉鎮市區","鄉鎮市區代碼","TownCode","areacode","鄉鎮市區代碼(鄉鎮市區代碼)","地址-行政區域代碼")
    d=text(d).replace("台","臺")
    district=m.get(d,"")
    full=clean(get(row,"地址","完整地址","門牌地址","address","ADDRESSALL","全名"))
    if full:
        named=next((c for c in CITIES if full.startswith(c)),None)
        if named and named!=city:raise ValueError("wrong city in full address")
        tail=full[len(city):] if named else full
        dd=next((v for v in sorted(set(m.values()),key=len,reverse=True) if tail.startswith(v)),None)
        if dd:
            if district and dd!=district:raise ValueError("conflicting district")
            district=dd;tail=tail[len(dd):]
        if not district:raise ValueError("unknown district")
        addr=city+district+tail
    else:
        if not district:raise ValueError("unknown district "+d)
        street=get(row,"街路段","街_x3001_路段","街或路段","街路段(街路段)","streetroadsection","street")
        if not street:
            street=get(row,"街","road","路")+suffix(get(row,"section","段","路段"),"段")
        area=get(row,"area","地區","地區(地區)")
        village=get(row,"village","村里","村里(村里)")
        locality=street or area or village
        if not locality:raise ValueError("missing locality")
        if street and area and area not in street:locality+=area
        house=get(row,"號","號樓","number","HouseNumber","號(號)")
        if not house:raise ValueError("missing house number")
        # Source house numbers may have trailing blanks, a terminal suffix or an explicit floor.
        house=source_house_number(house,spec)
        addr=city+district+locality+suffix(get(row,"lane","巷","巷(巷)"),"巷")+suffix(get(row,"alley","弄","弄(弄)"),"弄")+suffix(house,"號")
    addr=parse_doorplate(addr)
    if split(addr)[:2]!=(city,district):raise ValueError("district parse mismatch")
    if spec["crs"]=="EPSG:4326":
        x=get(row,spec.get("longitude_field",""),"WGS84經度","longitude","lon","經度","x_4326","X")
        y=get(row,spec.get("latitude_field",""),"WGS84緯度","latitude","lat","緯度","y_4326","Y")
    else:
        x=get(row,spec.get("longitude_field",""),"x_3826","橫座標","橫坐標","TWD97橫坐標","TWD97橫座標","橫座標(TWD97二度分帶座標)","橫座標[E 坐標]","XCoordinate","X","橫座標(橫座標)")
        y=get(row,spec.get("latitude_field",""),"y_3826","縱座標","縱坐標","TWD97縱坐標","TWD97縱座標","縱座標(TWD97二度分帶座標)","縱座標[N 坐標]","YCoordinate","Y","縱座標(縱座標)")
    lon,lat=transform(float(x),float(y))
    if not(math.isfinite(lon) and math.isfinite(lat) and 117<=lon<=123 and 20<=lat<=27):raise ValueError("invalid coordinate")
    b=BOUNDS.get(city)
    # Wuqiu is an offshore township of Kinmen, outside the main island envelope.
    offshore=city=="金門縣" and district=="烏坵鄉" and 119.35<=lon<=119.65 and 24.85<=lat<=25.15
    if b and not(b[0]<=lon<=b[1] and b[2]<=lat<=b[3]) and not offshore:raise ValueError("coordinate outside county envelope")
    return addr,lat,lon
def import_files(spec,files,folder,prior_count):
    from collections import Counter
    path=folder/"county.sqlite";path.unlink(missing_ok=True)
    db=sqlite3.connect(path);init(db)
    n=ok=0;errors=Counter();districts=set();per_file=[];rejected_patterns=Counter()
    try:
        if not spec.get("crs"):raise ValueError("coordinate CRS not established")
        if spec.get("source_kind")=="openaddresses":
            if spec.get("license")!="CC BY 4.0" or not all(spec.get(k) for k in ("upstream_page","attribution","license_url")):raise ValueError("OA provenance/license incomplete")
        elif not spec.get("license","").startswith("政府資料開放授權條款"):raise ValueError("government redistribution license not established")
        m=district_map(spec);known=set(m.values())
        t=Transformer.from_crs(spec["crs"],"EPSG:4326",always_xy=True).transform
        # Source identifier changes with content, not with arbitrary download timestamps.
        version=spec.get("version","版本未註明")+" | sha256:"+hashlib.sha256("".join(f["sha256"] for f in files).encode()).hexdigest()[:16]
        if files[0].get("label"):version=files[0]["label"]+" | "+version
        spec=dict(spec,version=version)
        for file in files:
            file_n=file_ok=0;file_d=set()
            for _,headers,rows in csv_tables(Path(file["file"])):
                for raw in rows:
                    if None in raw:raise ValueError("invalid CSV width")
                    row=normrow(raw)
                    if not any(row.values()):continue
                    n+=1;file_n+=1
                    try:
                        addr,lat,lon=city_row(row,spec,m,t)
                        insert(db,addr,lat,lon,spec["source"],spec["page"],version)
                        ok+=1;file_ok+=1;d=split(addr)[1];districts.add(d);file_d.add(d)
                    except (ValueError,TypeError,KeyError,OverflowError) as e:
                        errors[str(e)[:120]]+=1
                        if str(e) in ("not a complete doorplate","district parse mismatch","unrecognized source doorplate unit"):
                            house=get(row,"號","號樓","number","HouseNumber","號(號)")
                            pattern=re.sub(r"[0-9０-９]","D",house)
                            rejected_patterns[(str(e),pattern[:70])]+=1
            if file_n<100 or file_ok/max(file_n,1)<.90:
                print("IMPORT_REJECT_PATTERNS "+json.dumps({"city":spec["city"],"headers":headers,"patterns":[[list(k),v] for k,v in rejected_patterns.most_common(30)]},ensure_ascii=False),flush=True)
                raise ValueError("file failed parse threshold: "+json.dumps({"file":file["file"],"rows":file_n,"valid":file_ok,"errors":errors.most_common(5)},ensure_ascii=False))
            if file.get("district") in known and file_d!={file["district"]}:raise ValueError("district file contains wrong district")
            per_file.append({"file":file["file"],"rows":file_n,"valid":file_ok,"districts":sorted(file_d)})
        distinct=db.execute("SELECT COUNT(DISTINCT normalized) FROM address").fetchone()[0]
        points=db.execute("SELECT COUNT(*) FROM (SELECT DISTINCT latitude,longitude FROM address LIMIT 100)").fetchone()[0]
        if ok<1000 or ok/max(n,1)<.95 or points<100:
            print("IMPORT_REJECT_PATTERNS "+json.dumps({"city":spec["city"],"patterns":[[list(k),v] for k,v in rejected_patterns.most_common(30)]},ensure_ascii=False),flush=True)
            raise ValueError("county failed quality gate: "+json.dumps({"rows":n,"accepted":ok,"distinct":distinct,"errors":errors.most_common(8)},ensure_ascii=False))
        # No silent partial county substitution. Known zero-record district still requires explicit review.
        missing=known-districts
        if districts-known or (missing and (len(districts)/len(known)<0.80 or prior_count)):
            raise ValueError("county district coverage incomplete: "+json.dumps({"missing":sorted(missing),"extra":sorted(districts-known)},ensure_ascii=False))
        if prior_count and distinct<prior_count*.90:raise ValueError("new dataset would lose >10% of previous unique doorplates")
        db.commit()
        if rejected_patterns:
            print("IMPORT_REJECT_PATTERNS "+json.dumps({"city":spec["city"],"patterns":[[list(k),v] for k,v in rejected_patterns.most_common(50)]},ensure_ascii=False),flush=True)
        return {"city":spec["city"],"source":spec,"status":"partial_imported" if missing else "imported","missing_districts":sorted(missing),"accepted":ok,"rejected":n-ok,"distinct":distinct,"parse_rate":ok/n,"files":files,"file_validation":per_file,"errors":dict(errors.most_common(20)),"rejected_patterns":[{"reason":k[0],"pattern":k[1],"count":v} for k,v in rejected_patterns.most_common(50)],"districts":sorted(districts),"county_db":str(path)}
    finally:db.close()
def choose(spec,old,prior_count,metadata,full=False):
    city=spec["city"];folder=ROOT/"raw"/city;folder.mkdir(parents=True,exist_ok=True)
    old_kind=(old or {}).get("source",{}).get("source_kind","government")
    # Existing complete official data stays in place during an incremental fill.
    if not full and old and old.get("status")=="imported" and prior_count and old_kind=="government":
        return {"city":city,"status":"retained_official","reason":"incremental: existing government dataset"}
    attempts=[]
    from source_selection import official_candidates
    alternate=any(x.get("alternatives") for x in official_candidates(spec,metadata))
    for prefer in ([False,True] if alternate else [False]):
        try:
            files=official_files(spec,metadata,folder,prefer_alternate=prefer)
            candidate=dict(spec,source_kind="government")
            r=import_files(candidate,files,folder,prior_count)
            r["attempts"]=attempts;return r
        except Exception as e:attempts.append({"source_kind":"government","alternate_format":prefer,"error":str(e)[:2000]})
    # A temporary government outage cannot justify overwriting previously verified official data.
    if old and old.get("status") in GOOD and prior_count and old_kind=="government":
        return {"city":city,"status":"retained_official","attempts":attempts}
    try:
        oa,files=oa_files(city,folder)
        candidate={**spec,**oa,"source":"OpenAddresses 備援｜"+oa["attribution"],"version":"OA來源設定 "+oa["config_sha256"][:12]}
        r=import_files(candidate,files,folder,prior_count);r["attempts"]=attempts;return r
    except Exception as e:attempts.append({"source_kind":"openaddresses","error":str(e)[:2000]})
    return {"city":city,"status":"retained_backup" if prior_count and old and old.get("status") in GOOD else "unavailable","attempts":attempts}
def district_regressions(db,city):
    """Compare canonical district counts, not legacy truncated district keys."""
    previous=dict(db.execute(
        "SELECT district,COUNT(DISTINCT normalized) FROM address WHERE city=? GROUP BY district",(city,)))
    incoming=dict(db.execute(
        "SELECT district,COUNT(DISTINCT normalized) FROM county.address GROUP BY district"))
    canonical={}
    for old,n in previous.items():
        name=old
        if old not in incoming and old:
            possible=[x for x in incoming if x.startswith(old) and x.endswith(("區","鎮","鄉","市"))]
            if len(possible)==1:
                exact=possible[0];prefix=city+exact
                # Require every stored full address to prove the longer canonical district.
                mismatch=db.execute(
                    "SELECT 1 FROM address WHERE city=? AND district=? "
                    "AND substr(normalized,1,?)!=? LIMIT 1",
                    (city,old,len(prefix),prefix)).fetchone()
                if not mismatch:name=exact
        canonical[name]=canonical.get(name,0)+n
    return {d:{"previous":n,"candidate":incoming.get(d,0)}
            for d,n in canonical.items()
            if (n>=100 and incoming.get(d,0)<n*.90) or (n>0 and not incoming.get(d,0))}

def main():
    p=argparse.ArgumentParser();p.add_argument("--refresh-all",action="store_true");p.add_argument("--cities",nargs="+");a=p.parse_args()
    ROOT.mkdir(exist_ok=True)
    oldpath=ROOT/"address.sqlite";reportpath=ROOT/"real-report.json";nextpath=ROOT/"address.next.sqlite"
    prior=json.loads(reportpath.read_text()) if oldpath.exists() and reportpath.exists() else {"sources":[]}
    old={r["city"]:r for r in prior["sources"]}
    nextpath.unlink(missing_ok=True);db=sqlite3.connect(nextpath)
    if oldpath.exists() and reportpath.exists():
        with sqlite3.connect(oldpath) as olddb:olddb.backup(db)
    init(db)
    counts=dict(db.execute("SELECT city,COUNT(DISTINCT normalized) FROM address GROUP BY city"))
    metadata=national_metadata()
    catalog=json.loads(Path("sources/download-audit.json").read_text())
    for spec in catalog:
        spec.setdefault("code",GOV_CODES[spec["city"]]);spec.setdefault("source",spec["city"]+"政府");spec.setdefault("version","官方資料日期待確認")
    todo=[s for s in catalog if not a.cities or s["city"] in a.cities]
    results=[]
    # Bound concurrency: full archives can be several hundred MB.
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(choose,s,old.get(s["city"]),counts.get(s["city"],0),metadata,a.refresh_all) for s in todo]
        for s,job in zip(todo,jobs):
            r=job.result();city=s["city"];results.append(r)
            if r["status"] in GOOD:
                path=r.pop("county_db")
                db.execute("ATTACH DATABASE ? AS county",(path,))
                losses=district_regressions(db,city)
                if losses:
                    db.execute("DETACH DATABASE county")
                    Path(path).unlink(missing_ok=True)
                    r={"city":city,"status":"retained_official" if old.get(city,{}).get("source",{}).get("source_kind","government")=="government" else "retained_backup","reason":"行政區門牌數下降，保留舊資料","district_losses":losses,"attempts":r.get("attempts",[])}
                    results[-1]=r
                    print("DISTRICT_REGRESSION_REJECTED "+json.dumps(r,ensure_ascii=False),flush=True)
                    continue
                try:
                    db.execute("BEGIN")
                    db.execute("DELETE FROM address WHERE city=?",(city,))
                    db.execute("INSERT INTO address SELECT * FROM county.address")
                    db.commit()
                except:db.rollback();raise
                finally:db.execute("DETACH DATABASE county")
                old[city]=r;Path(path).unlink(missing_ok=True)
            elif city not in old or old[city].get("status") not in GOOD:
                old[city]={"city":city,"status":"unavailable","source":s,"accepted":0,"rejected":0,"attempts":r.get("attempts",[])}
            print("SOURCE_SELECTION "+json.dumps(r,ensure_ascii=False),flush=True)
    counts=dict(db.execute("SELECT city,COUNT(DISTINCT normalized) FROM address GROUP BY city"))
    if not counts or db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise RuntimeError("empty or corrupt resulting database")
    db.close()
    report={"generated_at":datetime.now(timezone.utc).isoformat(),"sources":[old[c] for c in CITIES if c in old],"cities":{c:counts.get(c,0) for c in CITIES},"total_distinct":sum(counts.values()),"selection":results,"samples":[]}
    os.replace(nextpath,oldpath);reportpath.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("REFRESH_RESULT "+json.dumps({"cities":report["cities"],"total":report["total_distinct"],"selected":[{"city":r["city"],"status":r["status"],"source_kind":r.get("source",{}).get("source_kind"),"attempts":r.get("attempts",[])} for r in results]},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
