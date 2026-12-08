"""Chunghwa Post's explicitly open street-character replacement table.
Only use mappings that agree with the current official RIS district/road index.
Never infer a doorplate or coordinates from postal spelling rules.
"""
import argparse, hashlib, io, json, re, unicodedata, zipfile
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET
import requests
from build_admin import road_key

SOURCE="https://data.gov.tw/dataset/158970"
URL="https://www.post.gov.tw/post/download/%E8%B7%AF%E8%A1%97%E5%90%8D%E6%9B%BF%E4%BB%A3%E5%AD%97%E5%B0%8D%E7%85%A7%E6%AA%94.ods"
T="{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
P="{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
def norm(s):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(s or ""))).replace("台","臺")
def ods_rows(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.getinfo("content.xml").file_size>20*1024**2:
            raise ValueError("unexpected oversized ODS")
        doc=ET.fromstring(z.read("content.xml"))
    for row in doc.iter(T+"table-row"):
        cols=[]
        for c in row:
            if c.tag not in (T+"table-cell",T+"covered-table-cell"):continue
            value="".join("".join(p.itertext()) for p in c.iter(P+"p"))
            repeat=min(int(c.get(T+"number-columns-repeated","1")),32)
            cols.extend([norm(value)]*repeat)
            if len(cols)>128:break
        if any(cols):yield cols

def parse(raw,admin):
    rows=list(ods_rows(raw)); header=None; out=defaultdict(lambda:defaultdict(set))
    accepted=rejected=0; examples=[]
    required=["縣市","區域","替代路街名稱","正確路街名稱"]
    names={x:{x} for x in required}
    names["縣市"].update(["縣市名稱","縣市別"])
    names["區域"].update(["區域名稱","行政區","行政區名稱","鄉鎮市區"])
    names["替代路街名稱"].update(["替代路街名","替代街路名稱","替代路名"])
    names["正確路街名稱"].update(["正確路街名","正確街路名稱","正確路名"])
    for row in rows:
        if header is None:
            h={k:next((i for i,v in enumerate(row) if v in names[k]),None) for k in required}
            if all(i is not None for i in h.values()):header=h
            continue
        if len(row)<=max(header.values()):rejected+=1;continue
        city,district,alias,official=(row[header[k]] for k in required)
        alias,official=road_key(alias),road_key(official)
        if district.startswith(city):district=district[len(city):]
        prefix=city+district
        if (district not in admin["districts"].get(city,[]) or not alias or not official or alias==official
            or prefix not in admin["roads"].get(official,[]) or alias in admin["roads"] and prefix in admin["roads"][alias]):
            rejected+=1;continue
        out[alias][prefix].add(official);accepted+=1
        if len(examples)<10:examples.append([prefix,alias,official])
    if header is None:raise ValueError("postal header missing: "+repr(rows[:4]))
    result={a:{p:next(iter(v)) for p,v in d.items() if len(v)==1} for a,d in out.items()}
    result={a:d for a,d in result.items() if d}
    if not result:raise ValueError("no postal spelling rules independently validated")
    return result,{"accepted":accepted,"rejected":rejected,"distinct_aliases":len(result),"examples":examples}

def main():
    p=argparse.ArgumentParser();p.add_argument("--admin",default="_site/data/admin.json");p.add_argument("--input");args=p.parse_args()
    file=Path(args.admin);admin=json.loads(file.read_text(encoding="utf-8"))
    if args.input:raw=Path(args.input).read_bytes();url="local authorized file"
    else:
        r=requests.get(URL,timeout=(15,60));r.raise_for_status();raw=r.content;url=URL
    aliases,stats=parse(raw,admin)
    admin["postal_road_aliases"]=aliases
    admin["postal_source"]={"dataset":SOURCE,"download":url,"sha256":hashlib.sha256(raw).hexdigest(),"license":"政府資料開放授權條款第1版"}
    file.write_text(json.dumps(admin,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("POSTAL_SOURCE_VERIFIED "+json.dumps({**stats,**admin["postal_source"]},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
