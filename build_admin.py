"""Official nationwide text index; independent of doorplate coordinates."""
import csv, io, json, re, hashlib, unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import xml.etree.ElementTree as ET
import requests
from address import CITIES
CSV_URL="https://opdadm.moi.gov.tw/api/v1/no-auth/resource/api/dataset/E2EDC47D-2D3F-4EB1-878A-4DEB6160FD4C/resource/EB1B8C49-5C2A-42E0-8CC3-6B69B37DA66F/download"
API="https://www.ris.gov.tw/rs-opendata/api/v1/datastore/ODRP049/115"
CODES=dict(zip(CITIES,"A F H B D E C O I J K N M P Q T G U V X W Z".split()))
def norm(s):return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(s or ""))).replace("台","臺")
def get(url,**kw):
    r=requests.get(url,timeout=(15,90),**kw);r.raise_for_status();return r
def road_rows():
    try:
        raw=get(CSV_URL).content
        for enc in ("utf-8-sig","cp950"):
            try:t=raw.decode(enc);break
            except UnicodeDecodeError:pass
        else:raise ValueError("encoding")
        reader=csv.DictReader(io.StringIO(t)); rows=list(reader)
        if len(rows)<20000 or not {"city","site_id","road"}.issubset(set(reader.fieldnames or [])):raise ValueError("road CSV invalid")
        return rows,CSV_URL,hashlib.sha256(raw).hexdigest()
    except Exception as e:print("ROAD_CSV_FALLBACK",str(e),flush=True)
    rows=[];page=1
    while True:
        obj=get(API,params={"page":page}).json()
        data=obj.get("responseData",[])
        if not data or int(obj.get("page",page))!=page:raise ValueError("RIS pagination invalid "+str(page))
        rows.extend(data)
        if page>=int(obj["totalPage"]):break
        page+=1
    if len(rows)!=int(obj["totalDataSize"]) or len(rows)<20000:raise ValueError("road API row count")
    return rows,API,hashlib.sha256(json.dumps(rows,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def towns(pair):
    city,code=pair;root=ET.fromstring(get("https://api.nlsc.gov.tw/other/ListTown1/"+code).content)
    names=set()
    for e in root.iter():
        fields={x.tag.rsplit("}",1)[-1].lower():(x.text or "").strip() for x in e}
        n=fields.get("townname") or fields.get("townname01") or fields.get("name")
        if n:names.add(norm(n))
    if not names:raise ValueError("missing districts "+city)
    return city,sorted(names)
def main():
    rows,url,sha=road_rows()
    districts=dict(ThreadPoolExecutor(max_workers=6).map(towns,CODES.items()))
    if len(districts)!=22 or sum(map(len,districts.values()))<368:raise ValueError("incomplete nationwide district coverage")
    roads=defaultdict(set)
    for row in rows:
        city=norm(row.get("city"));district=norm(row.get("site_id"));road=norm(row.get("road"))
        if district.startswith(city):district=district[len(city):]
        if city in districts and district in districts[city] and road:roads[road].add(city+district)
    if len(roads)<10000:raise ValueError("insufficient road index "+str(len(roads)))
    road_cities={c for v in roads.values() for c in CITIES if any(s.startswith(c) for s in v)}
    if len(road_cities)<21:raise ValueError("road coverage too small "+str(road_cities))
    out={"districts":districts,"roads":{r:sorted(v) for r,v in sorted(roads.items())},"source":"https://data.gov.tw/dataset/35321","district_source":"https://data.gov.tw/dataset/102011","download":url,"sha256":sha}
    p=Path("_site/data/admin.json");p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("ADMIN_INDEX "+json.dumps({"cities":len(districts),"districts":sum(map(len,districts.values())),"roads":len(roads),"road_cities":len(road_cities),"bytes":p.stat().st_size},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
