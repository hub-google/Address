"""Taiwan address lookup. No network calls during lookup."""
import argparse
import csv
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

CITIES = "臺北市 新北市 桃園市 臺中市 臺南市 高雄市 基隆市 新竹市 嘉義市 新竹縣 苗栗縣 彰化縣 南投縣 雲林縣 嘉義縣 屏東縣 宜蘭縣 花蓮縣 臺東縣 澎湖縣 金門縣 連江縣".split()
ALIASES = {c:c for c in CITIES}
ALIASES.update({c.replace("臺","台"):c for c in CITIES})
ALIASES.update({"北市":"臺北市","新北":"新北市","中市":"臺中市","南市":"臺南市","高市":"高雄市","桃市":"桃園市","台北":"臺北市","臺北":"臺北市"})
CN = "零一二三四五六七八九"
NUM = r"[零〇一二兩三四五六七八九十百千壹貳參肆伍陸柒捌玖拾佰仟0-9]+"

def number(s):
    if s.isascii() and s.isdigit():
        return str(int(s))
    s=s.replace("〇","零").replace("兩","二").translate(str.maketrans("壹貳參肆伍陸柒捌玖拾佰仟","一二三四五六七八九十百千"))
    if not any(c in s for c in "十百千"):
        return str(int("".join(str(CN.index(c)) if c in CN else c for c in s)))
    total=0
    digit=0
    for c in s:
        if c in CN: digit=CN.index(c)
        elif c in "十百千":
            total+=(digit or 1)*{"十":10,"百":100,"千":1000}[c]
            digit=0
        else: raise ValueError("mixed number")
    return str(total+digit)

def clean(s):
    s=re.sub(r"\s+","",unicodedata.normalize("NFKC",s))
    for old,new in sorted(ALIASES.items(),key=lambda x:-len(x[0])):
        if s.startswith(old):
            # Do not interpret a bare abbreviation as part of a road name.
            if old in ("新北","台北","臺北") and not re.match(r"[\u4e00-\u9fff]{1,5}[區]",s[len(old):]):
                continue
            s=new+s[len(old):]; break
    def convert(m):
        try:
            n=number(m[1])
        except ValueError:
            return m[0]
        if m[2]=="段":
            return (CN[int(n)] if 0<int(n)<10 else n)+"段"
        return n+m[2]
    s=re.sub("("+NUM+r")(段|巷|弄|衖|號|樓|鄰)",convert,s)
    # Floor notation is only transformed after a door number, not within road names.
    def floor_suffix(m):
        try:
            n=number(m[2])
            sub="之"+number(m[3]) if m[3] else ""
            return m[1]+n+"樓"+sub
        except ValueError:
            return m[0]
    s=re.sub(r"(號(?:之\d+)?)(?:("+NUM+r")[fF樓])(?:[-之]("+NUM+r"))?$",floor_suffix,s)
    def basement(m):
        try:
            return m[1]+"地下"+(number(m[2])+"樓" if m[2] else "室")+("之"+number(m[3]) if m[3] else "")
        except ValueError:
            return m[0]
    s=re.sub(r"(號(?:之\d+)?)地下(?:室)?(?:("+NUM+r")[層樓])?(?:之("+NUM+r"))?$",basement,s)
    s=re.sub(r"(\d+)[-之](\d+)號",r"\1之\2號",s)
    s=re.sub(r"(號之)("+NUM+r")(?=$|樓|地下)",lambda m:m[1]+number(m[2]) if m[2] else m[0],s)
    return s

def split(s):
    """Return city, district, street/area and number body; preserve all remainder."""
    city=next((c for c in CITIES if s.startswith(c)),"")
    rest=s[len(city):]
    # district inference without a city is not safe; index uses known district.
    m=re.match(r"^([\u4e00-\u9fff]{1,6}?"+("區" if city.endswith("市") else "[鎮鄉市]")+r")(.+)$",rest) if city else None
    return city,m[1] if m else "",m[2] if m else rest

def door_and_floor(s):
    m=re.fullmatch(r"(.+?號(?:之[0-9]+)?)(地下(?:[0-9]+樓|室)(?:之[0-9]+)?|[0-9]+樓(?:之[0-9]+)?(?:[0-9]+室)?)?",s)
    if m:
        return m[1], m[2] or ""
    span = re.fullmatch(
        rf"([^號]+號(?:之[0-9]+)?)({NUM})(樓|[fF])?(至|~|[-–—])({NUM})(樓|[fF])", s
    )
    if span:
        base, start, mark, delimiter, end, _ = span.groups()
        # Do not reinterpret lists of doorplates, parcels or notes as one door.
        if re.search(r"地號|地段|[()\[\]]|[0-9]+(?:之[0-9]+)?(?:(?:[、,至~])[0-9]+(?:之[0-9]+)?)+號", base):
            return s, ""
        try:
            start, end = number(start), number(end)
        except ValueError:
            return s, ""
        if 0 < int(start) < int(end) <= (2**53 - 1):
            return base, start + ("樓" if mark else "") + delimiter + end + "樓"
    return s, ""

SCHEMA="""
CREATE TABLE IF NOT EXISTS address (
 normalized TEXT NOT NULL, city TEXT NOT NULL, district TEXT NOT NULL,
 body TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL,
 source TEXT NOT NULL, source_url TEXT NOT NULL, version TEXT NOT NULL,
 precision TEXT NOT NULL DEFAULT 'doorplate',
 UNIQUE(normalized, latitude, longitude, source, version)
);
CREATE INDEX IF NOT EXISTS idx_normalized ON address(normalized);
CREATE INDEX IF NOT EXISTS idx_body ON address(body);
CREATE INDEX IF NOT EXISTS idx_city_body ON address(city, body);
"""
def init(conn): conn.executescript(SCHEMA)

def insert(conn, address, latitude, longitude, source, source_url, version, precision="doorplate"):
    s=clean(address)
    city,district,body=split(s)
    lat,lon=float(latitude),float(longitude)
    if not city or not district or not re.search(r"\d+號(?:之\d+)?$",body):
        raise ValueError("not a complete doorplate")
    if not (20 <= lat <= 27 and 117 <= lon <= 123):
        raise ValueError("outside Taiwan bounding box")
    if not source or not source_url.startswith("https://") or not version:
        raise ValueError("source metadata required")
    conn.execute("INSERT OR IGNORE INTO address VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (s,city,district,body,lat,lon,source,source_url,version,precision))

from functools import lru_cache

@lru_cache(maxsize=8)
def _verified_quality_points(qpath, qmtime, rpath, rmtime):
    try:
        q=json.loads(Path(qpath).read_text(encoding="utf-8"))
        r=json.loads(Path(rpath).read_text(encoding="utf-8"))
        boundary=q.get("sources",{}).get("district_boundaries",{})
        if (q.get("generated_at")!=r.get("generated_at")
            or q.get("total_unique_doors")!=r.get("total_distinct")
            or boundary.get("status")!="verified" or boundary.get("entries",0)<368
            or sum(v.get("unassessed_coordinate_rows",0) for v in q.get("cities",{}).values())!=0):
            return frozenset()
        return frozenset((round(float(lat),7),round(float(lon),7))
                         for lat,lon in q.get("outside_district_points",[]))
    except (OSError,ValueError,TypeError,KeyError):
        return frozenset()

def reviewed_coordinates(conn, latitude, longitude):
    """Suppress only points flagged by a quality report matching this exact database."""
    dbpath=conn.execute("PRAGMA database_list").fetchone()[2]
    if not dbpath:return False
    folder=Path(dbpath).parent
    quality=folder/"quality-report.json";report=folder/"real-report.json"
    if not quality.is_file() or not report.is_file():return False
    flags=_verified_quality_points(str(quality),quality.stat().st_mtime_ns,
                                   str(report),report.stat().st_mtime_ns)
    return (round(float(latitude),7),round(float(longitude),7)) in flags

def lookup(conn, raw):
    s=clean(raw)
    base,floor=door_and_floor(s)
    out=dict(input=raw,normalized_address=base+floor,latitude=None,longitude=None,
             status="not_found",match_method=None,precision=None,source=None,
             source_url=None,version=None,candidates=[])
    if not s or len(s)>200 or not re.search(r"\d+號(?:之\d+)?$",base):
        return dict(out,status="invalid")
    if conn is None or not conn.execute("SELECT 1 FROM address LIMIT 1").fetchone():
        return dict(out,status="data_unavailable")
    conn.row_factory=sqlite3.Row
    cols="normalized,latitude,longitude,source,source_url,version,precision"
    rows=conn.execute(f"SELECT {cols} FROM address WHERE normalized=? LIMIT 51",(base,)).fetchall()
    method="exact" if raw==s else "normalized_exact"
    if not rows:
        city,district,body=split(base)
        if city and district:
            if not conn.execute("SELECT 1 FROM address WHERE city=? LIMIT 1",(city,)).fetchone(): return dict(out,status="data_unavailable")
            return out
        if city:
            rows=conn.execute(f"SELECT {cols} FROM address WHERE city=? AND body=? LIMIT 51",(city,body)).fetchall()
        else:
            rows=conn.execute(f"SELECT {cols} FROM address WHERE body=? LIMIT 51",(body,)).fetchall()
        # Incomplete database coverage makes apparent uniqueness unreliable.
        if rows:
            return dict(out,status="ambiguous",match_method="incomplete_candidate",
                        candidates=[dict(r) for r in rows[:20]])
        return out
    unique={(r["normalized"],r["latitude"],r["longitude"]) for r in rows}
    if len(unique)!=1 or len(rows)==51:
        return dict(out,status="ambiguous",match_method="conflicting_source",
                    candidates=[dict(r) for r in rows[:20]])
    r=rows[0]
    if reviewed_coordinates(conn,r["latitude"],r["longitude"]):
        return dict(out,normalized_address=r["normalized"]+floor,status="coordinate_review",
                    match_method=method,precision=r["precision"],source=r["source"],
                    source_url=r["source_url"],version=r["version"])
    return dict(out,normalized_address=r["normalized"]+floor,latitude=r["latitude"],
                longitude=r["longitude"],status="matched",match_method=method,
                precision=r["precision"],source=r["source"],source_url=r["source_url"],
                version=r["version"])

def connect(path):
    p=Path(path).resolve()
    if not p.is_file(): return None
    return sqlite3.connect(p.as_uri()+"?mode=ro",uri=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("address")
    p.add_argument("--db",default="data/address.sqlite")
    a=p.parse_args()
    c=connect(a.db)
    try: print(json.dumps(lookup(c,a.address),ensure_ascii=False,indent=2))
    finally:
        if c is not None: c.close()
if __name__=="__main__": main()
