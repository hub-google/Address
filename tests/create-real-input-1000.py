"""Fixed, independently sampled public business-registration addresses.
No synthetic addresses, no lookup-engine output used in selecting cases or as truth.
"""
import csv,hashlib,io,json,re,unicodedata,zipfile
from collections import Counter,defaultdict
from pathlib import Path
import requests
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill,Alignment
SOURCE="https://data.gov.tw/dataset/8938"
URL="https://data.fda.gov.tw/data/opendata/export/97/csv"
CITIES="臺北市 新北市 桃園市 臺中市 臺南市 高雄市 基隆市 新竹市 嘉義市 新竹縣 苗栗縣 彰化縣 南投縣 雲林縣 嘉義縣 屏東縣 宜蘭縣 花蓮縣 臺東縣 澎湖縣 金門縣 連江縣".split()
ROOT=Path("tests/fixtures")
INPUT=ROOT/"real-address-1000.xlsx"
META=ROOT/"real-address-1000-reference.xlsx"
def key(s):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",s)).replace("台","臺")
def city_of(raw):
    s=key(raw)
    s=re.sub(r"^(?:地址[:：]?)?(?:\(?\d{3,6}\)?)?","",s)
    return next((c for c in CITIES if s.startswith(c)),"未明示縣市")
def defects(raw):
    tags=[]
    s=unicodedata.normalize("NFKC",raw)
    if raw!=raw.strip() or re.search(r"\s",raw):tags.append("空白／換行")
    if s!=raw:tags.append("全形／相容字元")
    if "台" in raw:tags.append("台／臺")
    if re.search(r"\d+[-－]\d+",raw):tags.append("連字號")
    if re.search(r"[（(）)／/、,，;；:：]",raw):tags.append("標點／複合地址")
    if re.search(r"樓|[0-9０-９][fFＦｆ]|地下|室|之",raw):tags.append("樓層／附號")
    if re.search(r"^[ \t]*\d{3,6}(?=[\s\u3400-\u9fff])",s):tags.append("郵遞區號")
    if city_of(raw)=="未明示縣市":tags.append("缺縣市或非標準開頭")
    if not re.search(r"[0-9０-９零一二三四五六七八九十百]+號",raw):tags.append("非一般門牌格式")
    return tags
def digest(s):return hashlib.sha256(("address-real-v1|"+s).encode()).hexdigest()
def csv_rows(data):
    if data[:2]==b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                if name.lower().endswith(".csv") and not name.startswith("__MACOSX"):
                    yield from csv_rows(z.read(name))
        return
    for enc in ("utf-8-sig","cp950","utf-16"):
        try:s=data.decode(enc);break
        except UnicodeError:continue
    else:raise ValueError("unknown registry encoding")
    reader=csv.DictReader(io.StringIO(s))
    cols={key(c):c for c in reader.fieldnames or []}
    addr=next((cols[x] for x in ("業者地址","營業地址","地址") if x in cols),None)
    name=next((cols[x] for x in ("公司或商業登記名稱","公司或商業登記名稱(中文)","業者名稱","公司名稱") if x in cols),None)
    if not addr or not name:raise ValueError("registry schema changed: "+str(reader.fieldnames))
    for r in reader:
        a=r.get(addr) or "";n=r.get(name) or ""
        # Keep public corporate business locations only; no names, IDs, phones in workbook.
        if not re.search(r"公司|合作社|法人",n) or not a.strip() or len(a)>500:continue
        if not re.search(r"[\u3400-\u9fff]",a):continue
        yield a
def save_book(path,headers,rows,widths):
    wb=Workbook();ws=wb.active;ws.title="地址";ws.append(headers)
    for row in rows:
        ws.append(row)
        for c in ws[ws.max_row]:
            if isinstance(c.value,str):c.data_type="s"
    ws.freeze_panes="A2";ws.auto_filter.ref=ws.dimensions
    for c in ws[1]:
        c.fill=PatternFill("solid",fgColor="17365D");c.font=Font(color="FFFFFF",bold=True)
    for i,w in enumerate(widths,1):
        from openpyxl.utils import get_column_letter
        ws.column_dimensions[get_column_letter(i)].width=w
    wb.save(path)
def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    if INPUT.exists() or META.exists():
        if not (INPUT.exists() and META.exists()):raise ValueError("incomplete frozen fixture")
        ws=load_workbook(INPUT,read_only=True).active
        assert ws.max_row==1001 and ws.max_column==1
        print("FROZEN_FIXTURE_REUSED");return
    r=requests.get(URL,timeout=(25,240));r.raise_for_status();data=r.content
    groups=defaultdict(dict);all_seen=set()
    for a in csv_rows(data):
        k=key(a)
        if k in all_seen:continue
        all_seen.add(k);groups[city_of(a)][k]=a
    # Deterministic stratified sample; first reserve 20 per county, then
    # distribute across all remaining counties. Half the slots prefer
    # naturally messy text, the other half are hash-random, not engine-selected.
    selected=[];seen=set();counts=Counter()
    def take(city,dirty):
        pool=groups[city]
        choices=[a for k,a in pool.items() if k not in seen]
        if not choices:return False
        if dirty:
            hard=[a for a in choices if any(t not in ("台／臺","樓層／附號") for t in defects(a))]
            if hard:choices=hard
        a=min(choices,key=digest)
        seen.add(key(a));selected.append(a);counts[city]+=1;return True
    if any(not groups[c] for c in CITIES):raise ValueError("registry lacks county coverage")
    # Rank once for speed; pool shrinks after each pick.
    ordered={}
    for c,pool in groups.items():
        seq=sorted(pool.values(),key=digest)
        ordered[c]=(seq,[a for a in seq if any(t not in ("台／臺","樓層／附號") for t in defects(a))])
    pos=defaultdict(int)
    def take(city,dirty):
        def get(which):
            seq=ordered[city][which];k=(city,which)
            while pos[k]<len(seq):
                a=seq[pos[k]];pos[k]+=1
                if key(a) not in seen:return a
            return None
        a=get(1) if dirty else None
        if a is None:a=get(0)
        if a is None:return False
        seen.add(key(a));selected.append(a);counts[city]+=1;return True
    for i in range(20):
        for c in CITIES:take(c,i%2==0)
    # Reserve some records whose county is not explicit, if present.
    for i in range(min(50,len(groups["未明示縣市"]))):take("未明示縣市",True)
    while len(selected)<1000:
        before=len(selected)
        for c in CITIES:
            if len(selected)==1000:break
            take(c,len(selected)%2==0)
        if len(selected)==before:raise ValueError("insufficient distinct real addresses")
    assert len(selected)==1000 and len(seen)==1000 and all(counts[c]>0 for c in CITIES)
    # Deterministic shuffle without alteration to source text.
    selected.sort(key=lambda a:digest("order|"+a))
    save_book(INPUT,["地址"],[[a] for a in selected],[90])
    save_book(META,["ID","原始地址","原始縣市辨識","格式特徵","資料來源","參考正規化地址","參考緯度","參考經度","真值狀態"],
        [[i,a,city_of(a),"；".join(defects(a)) or "未見明顯格式異常",SOURCE,None,None,None,"待獨立核對（來源無座標／正規化真值）"] for i,a in enumerate(selected,1)],
        [10,90,20,48,42,55,18,18,45])
    meta={"source":SOURCE,"download":URL,"license":"政府資料開放授權條款第1版","source_sha256":hashlib.sha256(data).hexdigest(),"count":len(selected),"unique_addresses":len(seen),"county_counts":dict(counts),"feature_counts":dict(Counter(t for a in selected for t in defects(a))),"original_text_unmodified":True,"reference_coordinates_available":False,"sampling":"deterministic, stratified public corporate addresses; no engine-based selection"}
    (ROOT/"real-address-1000-source.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n")
    print("REAL_INPUT_1000 "+json.dumps(meta,ensure_ascii=False))
if __name__=="__main__":main()
