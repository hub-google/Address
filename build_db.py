"""Import explicit CSV schema or mapped official CSV; atomic database replacement."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from address import init, insert, CITIES

def convert_file(conn, spec):
    path=Path(spec["path"])
    mapping=spec.get("fields",{"address":"address","x":"longitude","y":"latitude"})
    crs=spec["crs"]
    if crs=="EPSG:4326":
        transform=lambda x,y:(x,y)
    else:
        from pyproj import Transformer
        transform=Transformer.from_crs(crs,"EPSG:4326",always_xy=True).transform
    codes=spec.get("district_codes",{})
    if isinstance(codes,str):
        codes=json.loads(Path(codes).read_text(encoding="utf-8"))
    count=accepted=rejected=0
    errors=[]
    with path.open(encoding=spec.get("encoding","utf-8-sig"),newline="") as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or not set(mapping.values()).issubset(reader.fieldnames):
            raise ValueError("CSV headers do not match configuration: "+str(reader.fieldnames))
        for row in reader:
            count+=1
            def get(key):
                return (row.get(mapping.get(key,"")) or "").strip()
            try:
                if "address" in mapping:
                    addr=get("address")
                else:
                    city=spec["city"]
                    district=get("district") or codes.get(get("district_code"),"")
                    if not district: raise ValueError("unknown district code")
                    def suffix(key,unit):
                        v=get(key)
                        return v if not v or v.endswith(unit) else v+unit
                    # Explicit field ordering chosen per dataset, not guessed.
                    addr=city+district+"".join(suffix(k,unit) for k,unit in
                        [("village",""),("neighbor","鄰"),("street",""),("area",""),
                         ("lane","巷"),("alley","弄"),("number","號")])
                lon,lat=transform(float(get("x")),float(get("y")))
                insert(conn,addr,lat,lon,spec["source"],spec["source_url"],spec["version"])
                accepted+=1
            except (ValueError,KeyError,TypeError) as e:
                rejected+=1
                if len(errors)<10: errors.append({"row":count+1,"reason":str(e)})
    with path.open("rb") as f:
        sha=hashlib.file_digest(f,"sha256").hexdigest()
    if accepted==0:
        raise ValueError(f"no accepted rows: {path}; {errors}")
    return dict(source=spec["source"],source_url=spec["source_url"],
                version=spec["version"],crs=crs,sha256=sha,total=count,
                accepted=accepted,rejected=rejected,errors=errors)

def build(manifest, target):
    specs=json.loads(Path(manifest).read_text(encoding="utf-8"))
    if not specs: raise ValueError("empty manifest")
    target=Path(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=target.parent,suffix=".sqlite")
    os.close(fd)
    try:
        with sqlite3.connect(tmp) as conn:
            init(conn)
            report=[convert_file(conn,s) for s in specs]
            counts=dict(conn.execute("SELECT city,COUNT(DISTINCT normalized) FROM address GROUP BY city"))
            if conn.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise RuntimeError("integrity check failed")
            if any(r["rejected"] for r in report):
                raise ValueError("import has rejected rows; review before publishing: "+json.dumps(report,ensure_ascii=False))
        os.replace(tmp,target)
        return {"sources":report,"cities":{c:counts.get(c,0) for c in CITIES},
                "total_distinct":sum(counts.values())}
    finally:
        Path(tmp).unlink(missing_ok=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("manifest")
    p.add_argument("--db",default="data/address.sqlite")
    a=p.parse_args()
    print(json.dumps(build(a.manifest,a.db),ensure_ascii=False,indent=2))
