"""Probe actual government file headers and coordinate fields without inventing data."""
import csv, io, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
import requests
from real_data import key

def probe(spec):
    result={"city":spec["city"],"district":spec.get("district"),"page":spec.get("page"),"url":spec.get("url"),"declared_crs":spec.get("crs")}
    if not spec.get("url"):
        return dict(result,status="missing_link")
    try:
        with requests.get(spec["url"],headers={"User-Agent":"Address/1.0 open-data schema audit"},stream=True,timeout=(15,45)) as r:
            r.raise_for_status()
            result.update(http=r.status_code,content_type=r.headers.get("Content-Type"),content_length=r.headers.get("Content-Length"),final_host=urlparse(r.url).hostname)
            data=next(r.iter_content(65536),b"")
        if data.startswith(b"PK"):
            return dict(result,status="zip_needs_full_inspection")
        for enc in ("utf-8-sig","cp950"):
            try: text=data.decode(enc,errors="strict");break
            except UnicodeDecodeError:
                try: text=data[:-4].decode(enc);break
                except UnicodeDecodeError:continue
        else:return dict(result,status="encoding_unknown")
        if text.lstrip().startswith("<"):return dict(result,status="html_instead_of_csv")
        lines=text.splitlines()
        if len(lines)<2:return dict(result,status="not_csv")
        reader=csv.DictReader(io.StringIO("\n".join(lines[:-1])))
        result["encoding"]=enc
        result["headers"]=reader.fieldnames
        if not reader.fieldnames or len(reader.fieldnames)<2:return dict(result,status="not_csv")
        numeric={}
        codes={}
        links=[]
        for i,row in enumerate(reader):
            if i>=100:break
            for k,v in row.items():
                if k is None or not v:continue
                if re.search("座標|坐標|longitude|latitude|x382[567]|y382[567]|xcoordinate|ycoordinate",key(k),re.I):
                    try:
                        n=float(v);numeric.setdefault(k,[]).append(n)
                    except ValueError:pass
                if re.search("代碼|areacode|towncode|countycode",key(k),re.I):
                    codes.setdefault(k,set()).add(v.strip())
                if spec.get("index") and v.startswith(("https://","http://")):
                    links.append(v)
        result["coordinate_ranges"]={k:[min(v),max(v)] for k,v in numeric.items()}
        result["code_samples"]={k:sorted(v)[:10] for k,v in codes.items()}
        if links:result["index_links"]=list(dict.fromkeys(links))
        return dict(result,status="csv_schema_observed")
    except Exception as e:return dict(result,status="failed",error=str(e)[:350])

def main():
    catalog=json.loads(Path("sources/catalog.json").read_text(encoding="utf-8"))
    expanded=[]
    for spec in catalog:
        if spec.get("resources"):
            for r in spec["resources"]:expanded.append(dict(spec,**r))
        else:expanded.append(spec)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(probe,expanded))
    for r in results:print("SOURCE_SCHEMA "+json.dumps(r,ensure_ascii=False),flush=True)
    Path("source-audit.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
if __name__=="__main__":main()
