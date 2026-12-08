"""Official nationwide text index; independent of doorplate coordinates."""
import csv, io, json, re, hashlib, unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import xml.etree.ElementTree as ET
import requests
from address import CITIES, NUM, CN, number
CSV_URL="https://opdadm.moi.gov.tw/api/v1/no-auth/resource/api/dataset/E2EDC47D-2D3F-4EB1-878A-4DEB6160FD4C/resource/EB1B8C49-5C2A-42E0-8CC3-6B69B37DA66F/download"
API="https://www.ris.gov.tw/rs-opendata/api/v1/datastore/ODRP049/115"
CODES=dict(zip(CITIES,"A F H B D E C O I J K N M P Q T G U V X W Z".split()))
def norm(s):return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(s or ""))).replace("台","臺")
def road_spelling(s):
    value=re.sub(r"\s+","",unicodedata.normalize("NFKC",str(s or "")))
    def section(m):
        try:
            n=int(number(m[1]))
            return (CN[n] if 0<n<10 else str(n))+"段"
        except (ValueError,TypeError):return m[0]
    return re.sub("("+NUM+r")段$",section,value)
def road_key(s):return road_spelling(s).replace("台","臺")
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
VILLAGE_URL="https://opdadm.moi.gov.tw/api/v1/no-auth/resource/api/dataset/F6CC65BA-B0EF-4C36-843A-27128DDBC824/resource/1BECC7E8-CF93-4754-B615-2D0BA92C27C1/download"
def villages(districts):
    raw=get(VILLAGE_URL).content
    for enc in ("utf-8-sig","cp950"):
        try:t=raw.decode(enc);break
        except UnicodeDecodeError:pass
    else:raise ValueError("village encoding")
    reader=csv.DictReader(io.StringIO(t))
    def field(row,*names):
        for name in names:
            if row.get(name):return norm(row[name])
        return ""
    valid={c+d for c,ds in districts.items() for d in ds}
    index=defaultdict(set); pairs=set()
    for row in reader:
        prefix=field(row,"site_id","區域別","鄉鎮市區","區域別名稱")
        village=field(row,"village","村里名稱","村里","village_name")
        if prefix in valid and village.endswith(("村","里")):
            index[village].add(prefix);pairs.add((prefix,village))
    if len(pairs)<7000:raise ValueError("Incomplete village data "+str(len(pairs))+" headers "+str(reader.fieldnames))
    print("VILLAGE_INDEX "+json.dumps({"entries":len(pairs),"names":len(index),"sha256":hashlib.sha256(raw).hexdigest()},ensure_ascii=False),flush=True)
    return {k:sorted(v) for k,v in index.items()}
def main():
    rows,url,sha=road_rows()
    districts=dict(ThreadPoolExecutor(max_workers=6).map(towns,CODES.items()))
    if len(districts)!=22 or sum(map(len,districts.values()))<368:raise ValueError("incomplete nationwide district coverage")
    roads=defaultdict(set); spellings=defaultdict(lambda:defaultdict(set)); exact_spellings=defaultdict(lambda:defaultdict(set))
    for row in rows:
        city=norm(row.get("city"));district=norm(row.get("site_id"));road=road_key(row.get("road")); original=road_spelling(row.get("road"))
        if district.startswith(city):district=district[len(city):]
        if city in districts and district in districts[city] and road:
            roads[road].add(city+district)
            if "臺" in road:
                spellings[road][city+district].add(original)
                # Preserve the pre-section-normalization spelling when it is independently unique.
                if norm(row.get("road"))==road:
                    exact_spellings[road][city+district].add(original)
    if len(roads)<10000:raise ValueError("insufficient road index "+str(len(roads)))
    road_cities={c for v in roads.values() for c in CITIES if any(s.startswith(c) for s in v)}
    if len(road_cities)<21:raise ValueError("road coverage too small "+str(road_cities))
    for road,prefixes in exact_spellings.items():
        for prefix,values in prefixes.items():
            if len(values)==1:spellings[road][prefix]=values
    village_index=villages(districts)
    out={"districts":districts,"villages":village_index,"village_source":"https://data.gov.tw/dataset/131138","road_spellings":{r:{a:next(iter(v)) for a,v in d.items() if len(v)==1} for r,d in spellings.items()},"roads":{r:sorted(v) for r,v in sorted(roads.items())},"source":"https://data.gov.tw/dataset/35321","district_source":"https://data.gov.tw/dataset/102011","download":url,"sha256":sha}
    # A secondary road-to-district index from actual stored doorplates supplies road names
    # omitted by the national street list. Union, never replace, existing official choices.
    db=Path("data/address.sqlite")
    if db.is_file():
        import sqlite3
        from address import clean
        # Use only explicit street/section followed by a door or lane; never infer a house.
        road_re=re.compile(r"^(.+?(?:大道|路|街)(?:[零一二三四五六七八九十百0-9]+段)?)(?=(?:臨|附)?[0-9]+(?:之[0-9]+)?(?:巷|弄|衖|號))")
        known_villages=defaultdict(set)
        for v,prefixes in village_index.items():
            for prefix in prefixes:known_villages[prefix].add(v)
        seen=set()
        with sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True) as conn:
            for city,district,body in conn.execute("SELECT DISTINCT city,district,body FROM address WHERE precision='doorplate'"):
                if district not in districts.get(city,[]):continue
                prefix=city+district
                body=norm(clean(body))
                for v in sorted(known_villages[prefix],key=len,reverse=True):
                    if body.startswith(v):
                        body=re.sub(r"^\\d+鄰","",body[len(v):]);break
                m=road_re.match(body)
                if m:
                    road=road_key(m[1]);seen.add((road,prefix))
        # Only add observed segments when absent from the official list entirely;
        # never change an already published official road's administrative choices.
        supplements=defaultdict(set)
        for road,prefix in seen:
            if road not in out["roads"]:supplements[road].add(prefix)
        out["doorplate_roads"]={r:sorted(p) for r,p in supplements.items()}
        print("DOORPLATE_ROAD_INDEX "+json.dumps({"roads":len(supplements),"pairs":sum(map(len,supplements.values()))}),flush=True)
    p=Path("_site/data/admin.json");p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("ADMIN_INDEX "+json.dumps({"cities":len(districts),"districts":sum(map(len,districts.values())),"roads":len(roads),"road_cities":len(road_cities),"bytes":p.stat().st_size},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
