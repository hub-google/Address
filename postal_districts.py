"""Load the open Chunghwa Post 3-digit postal district table.
The coordinate columns are intentionally discarded: a district center is not a doorplate.
"""
import json,hashlib,re,sys
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET
import requests
from postal_admin import norm
URL="https://www.post.gov.tw/post/download/1050812_%E8%A1%8C%E6%94%BF%E5%8D%80%E7%B6%93%E7%B7%AF%E5%BA%A6%28toPost%29.xml"
SOURCE="https://data.gov.tw/dataset/25489"
def parse(raw,admin):
    root=ET.fromstring(raw)
    prefixes={c+d for c,ds in admin["districts"].items() for d in ds}
    by=defaultdict(set); examples=[]
    for row in root.iter():
        fields={norm(x.tag.rsplit("}",1)[-1]):norm(x.text) for x in row if len(x)==0}
        code=next((v for k,v in fields.items() if "郵遞區號" in k and re.fullmatch(r"\d{3}",v)),None)
        name=next((v for k,v in fields.items() if "行政區名" in k),None)
        if not code or not name:continue
        if len(examples)<5:examples.append([code,name])
        if name in prefixes:by[code].add(name)
    if len(by)<350 or {p for v in by.values() for p in v}!=prefixes:
        raise ValueError("postal XML incomplete: "+repr({"codes":len(by),"sample":examples,"tags":[x.tag for x in list(root.iter())[:12]]}))
    return {k:sorted(v) for k,v in by.items()}
def main():
    p=Path("_site/data/admin.json");a=json.loads(p.read_text(encoding="utf-8"))
    r=requests.get(URL,timeout=(15,60));r.raise_for_status();raw=r.content
    a["postal_districts"]=parse(raw,a)
    a["postal_district_source"]={"dataset":SOURCE,"download":URL,"sha256":hashlib.sha256(raw).hexdigest()}
    p.write_text(json.dumps(a,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("POSTAL_DISTRICTS_VERIFIED "+json.dumps({"codes":len(a["postal_districts"]),"districts":len({p for v in a["postal_districts"].values() for p in v}),"examples":list(a["postal_districts"].items())[:5]},ensure_ascii=False))
if __name__=="__main__":main()
