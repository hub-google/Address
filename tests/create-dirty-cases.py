"""Independent real postal locations: 5 distinct public locations per county, 110 inputs."""
import csv, io, json, re, hashlib, unicodedata
from pathlib import Path
import requests
URL="https://www.post.gov.tw/post/internet/Templates/getOpenDataFile.jsp?vkey=B484EB27-B3F0-4D02-8F62-047D20C64078"
SOURCE="https://data.gov.tw/dataset/5950"
CITIES="臺北市 新北市 桃園市 臺中市 臺南市 高雄市 基隆市 新竹市 嘉義市 新竹縣 苗栗縣 彰化縣 南投縣 雲林縣 嘉義縣 屏東縣 宜蘭縣 花蓮縣 臺東縣 澎湖縣 金門縣 連江縣".split()
def clean(s):return re.sub(r"\s+","",unicodedata.normalize("NFKC",s or "")).replace("台北市","臺北市").replace("台中市","臺中市").replace("台南市","臺南市").replace("台東縣","臺東縣")
def fullwidth(s):return s.translate(str.maketrans("0123456789","０１２３４５６７８９"))
def chinese(s):return s.translate(str.maketrans("0123456789","零一二三四五六七八九"))
def main():
    root=Path("test-evidence");root.mkdir(exist_ok=True)
    r=requests.get(URL,timeout=(20,120));r.raise_for_status()
    raw=r.content
    for enc in ("utf-8-sig","cp950"):
        try:text=raw.decode(enc);break
        except UnicodeError:continue
    else:raise ValueError("unknown encoding")
    reader=csv.DictReader(io.StringIO(text));reader.fieldnames=[clean(x) for x in reader.fieldnames]
    required={"縣市","鄉鎮市區","地址","經度","緯度"}
    if not required.issubset(reader.fieldnames):raise ValueError("unexpected official CSV headers "+str(reader.fieldnames))
    by={c:{} for c in CITIES}
    for row in reader:
        city=clean(row["縣市"]);district=clean(row["鄉鎮市區"]);address=clean(row["地址"])
        if city not in by or not district:continue
        if not address.startswith(city):address=city+(address if address.startswith(district) else district+address)
        # Test only real, straightforward base addresses from the independent source.
        # Do not discard unusual doorplate structures merely to maximize scores.
        address=re.sub(r"^[0-9]{3,6}(?=[\u3400-\u9fff])","",address)
        try:lon=float(row["經度"]);lat=float(row["緯度"])
        except (TypeError,ValueError):continue
        if not 117<lon<123 or not 20<lat<27:continue
        if not address.startswith(city+district) or not re.search(r"號(?:之[0-9]+)?$",address):continue
        address=re.sub(r"([1-9])段",lambda m:"一二三四五六七八九"[int(m[1])-1]+"段",address)
        address=re.sub(r"(\d+)-(\d+)號",r"\1之\2號",address)
        by[city][address]=(district,lat,lon,row.get("局名",""),clean(row.get("六碼郵遞區號","")))
    cases=[]
    for city in CITIES:
        # Stable, reproducible sample; first choose different districts where possible.
        rows=sorted(by[city].items(),key=lambda x:hashlib.sha256(x[0].encode()).hexdigest())
        picked=[];districts=set()
        for a,v in rows:
            if v[0] not in districts:
                picked.append((a,v));districts.add(v[0])
            if len(picked)==5:break
        for a,v in rows:
            if len(picked)==5:break
            if (a,v) not in picked:picked.append((a,v))
        if len(picked)<5:raise ValueError(city+" fewer than five real postal offices; no synthetic replacements")
        for j,(a,(d,lat,lon,name,zipc)) in enumerate(picked):
            expected=a
            if j==0:
                dirty="  "+fullwidth(a.replace("臺","台"))+" ． ";kind="全形、台臺、空白、句點"
            elif j==1:
                dirty="地址："+a.replace("臺","台").replace(d,d+" ");kind="地址標籤、空白"
            elif j==2:
                dirty=city+a[len(city+d):];kind="缺行政區"
            elif j==3:
                dirty=a[len(city):];kind="缺縣市"
            else:
                dirty=(zipc if re.fullmatch(r"\d{3,6}",zipc) else "")+a+"四F之一";expected=a+"4樓之1";kind="郵遞區號、混合樓層（測試變形，非真實樓層）"
            cases.append(dict(id=len(cases)+1,city=city,facility=name,raw=dirty,expected=expected,reference_lat=lat,reference_lon=lon,kind=kind,source=SOURCE,postal_code=zipc,district=d))
    assert len(cases)==110 and len({c["city"] for c in cases})==22
    (root/"cases.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding="utf-8")
    (root/"source.json").write_text(json.dumps({"url":URL,"sha256":hashlib.sha256(raw).hexdigest(),"source":SOURCE,"cases":len(cases)},indent=2),encoding="utf-8")
    print("REAL_CASES "+str(len(cases))+" across 22 counties")
if __name__=="__main__":main()
