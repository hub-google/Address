"""Export verified doorplate rows into bounded browser-readable gzip shards."""
import argparse, gzip, hashlib, json, shutil, sqlite3, re
from collections import defaultdict
from pathlib import Path
from address import CITIES, split
def bucket(body):
    h=2166136261
    for b in body.encode("utf-8"):
        h=((h^b)*16777619)&0xffffffff
    return f"{h&4095:03x}"
def alias_body(body,known_villages):
    """Search-only equivalence. Never change the stored official address/coordinates."""
    s=body.replace("台","臺")
    for n in range(min(12,len(s)-1),1,-1):
        if s[:n] in known_villages:
            tail=re.sub(r"^\d+鄰","",s[n:])
            # Village-only numbers must not be conflated across villages.
            if re.search(r"[^\d之號-]",tail) and re.search(r"\d+號(?:之\d+)?$",tail):
                s=tail
            break
    return re.sub(r"(\d+)號之(\d+)$",r"\1之\2號",s)

def reconcile_district_key(address, city, district, body, known):
    """Safely repair a legacy boundary only when the complete address proves it."""
    if not known or district in known or not district or address!=city+district+body:
        return district,body
    canonical_city,canonical_district,canonical_body=split(address)
    if (canonical_city==city and canonical_district in known and canonical_body
            and canonical_district.startswith(district)):
        # Do not try a correction when official prefixes could identify two districts.
        matches=[name for name in known if name.startswith(district) and address.startswith(city+name)]
        if matches==[canonical_district]:
            return canonical_district,canonical_body
    return district,body

def build(db_path,report_path,site):
    site=Path(site);shutil.copytree("web",site,dirs_exist_ok=True)
    # Version assets by content; do not let an old browser module survive a new release.
    engine=site/"engine.mjs"
    ev=hashlib.sha256(engine.read_bytes()).hexdigest()[:16]
    app=site/"app.mjs"
    app.write_text(app.read_text(encoding="utf-8").replace("./engine.mjs",f"./engine.mjs?v={ev}"),encoding="utf-8")
    av=hashlib.sha256(app.read_bytes()).hexdigest()[:16]
    cv=hashlib.sha256((site/"style.css").read_bytes()).hexdigest()[:16]
    index=site/"index.html"
    index.write_text(index.read_text(encoding="utf-8").replace("./app.mjs",f"./app.mjs?v={av}").replace("./style.css",f"./style.css?v={cv}"),encoding="utf-8")
    report=json.loads(Path(report_path).read_text(encoding="utf-8"))
    admin_path=site/"data"/"admin.json"
    admin=json.loads(admin_path.read_text(encoding="utf-8")) if admin_path.exists() else {}
    villages_by_district=defaultdict(set)
    for village,prefixes in admin.get("villages",{}).items():
        for prefix in prefixes:villages_by_district[prefix].add(village)
    revision=hashlib.sha256(Path(report_path).read_bytes()+Path(__file__).read_bytes()+(admin_path.read_bytes() if admin_path.exists() else b"")).hexdigest()[:16]
    target=site/"data"/revision;target.mkdir(parents=True,exist_ok=True)
    eligible={s["source"]["page"]:s["source"] for s in report["sources"] if s["status"] in ("imported","partial_imported") and (s["source"].get("license","").startswith("政府資料開放授權條款") or (s["source"].get("source_kind")=="openaddresses" and s["source"].get("license")=="CC BY 4.0" and s["source"].get("upstream_page") and s["source"].get("attribution") and s["source"].get("license_url")))}
    conn=sqlite3.connect(Path(db_path).resolve().as_uri()+"?mode=ro",uri=True)
    if conn.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("corrupt database")
    known_districts={city:frozenset(values) for city,values in admin.get("districts",{}).items()}
    districts={c:set() for c in CITIES};rekeyed=defaultdict(int)
    counts={c:0 for c in CITIES};sources=[];source_index={};buckets=set()
    # Stream to disk with a small open-file cache; avoid holding all Taiwan addresses in RAM.
    import functools
    temp=target.parent/"temp";temp.mkdir(exist_ok=True)
    from collections import OrderedDict
    handles=OrderedDict()
    # With 4096 shards, 64 open handles cause millions of open/close operations.
    # Raise the soft fd limit when Linux permits it; keep a safe fallback.
    max_open=64
    try:
        import resource
        soft,hard=resource.getrlimit(resource.RLIMIT_NOFILE)
        fd_target=min(8192,hard) if hard!=resource.RLIM_INFINITY else 8192
        if fd_target>soft: resource.setrlimit(resource.RLIMIT_NOFILE,(fd_target,hard))
        soft=resource.getrlimit(resource.RLIMIT_NOFILE)[0]
        max_open=min(4096,max(64,soft-128))
    except (ImportError,OSError,ValueError):
        pass
    print("PAGES_IO_HANDLES "+str(max_open),flush=True)
    def write(k,line):
        if k not in handles:
            if len(handles)>=max_open: handles.popitem(last=False)[1].close()
            handles[k]=(temp/k).open("a",encoding="utf-8")
        handles.move_to_end(k);handles[k].write(line+"\n")
    try:
        prev=None
        for a,city,district,body,lon,lat,source,url,version in conn.execute("SELECT normalized,city,district,body,longitude,latitude,source,source_url,version FROM address WHERE precision='doorplate' ORDER BY normalized,longitude,latitude"):
            if url not in eligible:continue
            final_district,body=reconcile_district_key(a,city,district,body,known_districts.get(city))
            if final_district!=district:rekeyed[city+final_district]+=1
            district=final_district
            if district:districts[city].add(district)
            item=(source,url,version)
            if item not in source_index:
                source_index[item]=len(sources);sources.append(dict(name=source,url=url,version=version,source_kind=eligible[url].get("source_kind","government"),license=eligible[url].get("license"),license_url=eligible[url].get("license_url","https://data.gov.tw/license"),upstream_page=eligible[url].get("upstream_page",url),attribution=eligible[url].get("attribution",source)))
            if a!=prev:counts[city]+=1;prev=a
            k=bucket(body);buckets.add(k)
            write(k,json.dumps([body,a,lon,lat,source_index[item]],ensure_ascii=False,separators=(",",":")))
            alias=alias_body(body,villages_by_district[city+district])
            if alias!=body:
                k=bucket(alias);buckets.add(k)
                write(k,json.dumps([alias,a,lon,lat,source_index[item],body],ensure_ascii=False,separators=(",",":")))
    finally:
        for f in handles.values():f.close()
        conn.close()
    for k in sorted(buckets):
        with gzip.open(target/(k+".json.gz"),"wt",encoding="utf-8",compresslevel=6) as out,(temp/k).open(encoding="utf-8") as f:
            out.write("[");first=True
            for line in f:
                if not first:out.write(",")
                out.write(line.rstrip("\n"));first=False
            out.write("]")
    shutil.rmtree(temp)
    total=sum(counts.values())
    if not total:raise ValueError("No licensed verified doorplates; refusing empty deployment")
    manifest=dict(alias_index=bool(admin),revision=revision,total=total,cities=counts,districts={c:sorted(ds) for c,ds in districts.items()},sources=sources,buckets=sorted(buckets),generated_at=report["generated_at"],partial_sources=[{"city":s["city"],"accepted":s["accepted"],"rejected":s["rejected"],"missing_districts":s.get("missing_districts",[])} for s in report["sources"] if s["status"] in ("imported","partial_imported") and (s.get("rejected",0)>0 or s.get("missing_districts"))])
    # Publication safety: the quality report must cover this exact DB generation.
    quality_path=Path("data/quality-report.json")
    if quality_path.is_file():
        quality=json.loads(quality_path.read_text(encoding="utf-8"))
        boundary=quality.get("sources",{}).get("district_boundaries",{})
        if (quality.get("generated_at")==report.get("generated_at")
                and quality.get("total_unique_doors")==total
                and boundary.get("status")=="verified" and boundary.get("entries",0)>=368
                and isinstance(quality.get("outside_district_points"),list)
                and sum(x.get("unassessed_coordinate_rows",0) for x in quality.get("cities",{}).values())==0):
            points=quality["outside_district_points"]
            output=json.dumps({"generated_at":report["generated_at"],"points":points},
                              ensure_ascii=False,separators=(",",":")).encode("utf-8")
            (site/"data"/"quality-review.json").write_bytes(output)
            manifest["quality_flags_sha256"]=hashlib.sha256(output).hexdigest()[:16]
            manifest["coordinate_review_count"]=len(points)
            manifest["quality_status"]="district_geometry_checked"
            print("PAGES_QUALITY_FLAGS "+str(len(points)),flush=True)
        else:
            manifest["quality_status"]="unverified_or_stale"
            print("::warning::區界品質報告缺完整套疊或與門牌資料庫版本不一致，暫不主張已核實",flush=True)
    else:
        manifest["quality_status"]="not_available"
    (site/"data"/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    size=sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
    if size>900*1024**2:raise ValueError("Pages size limit; requires finer external data storage")
    print("PAGES_DATA "+json.dumps({"total":total,"cities":counts,"repaired_legacy_district_rows":dict(rekeyed),"bytes":size},ensure_ascii=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--db",default="data/address.sqlite");p.add_argument("--report",default="data/real-report.json");p.add_argument("--site",default="_site");a=p.parse_args();build(a.db,a.report,a.site)
