"""Manually download catalog files; do not claim validity before inspecting."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

def run():
    p=argparse.ArgumentParser()
    p.add_argument("--catalog",default="sources/catalog.json")
    p.add_argument("--out",default="data/raw")
    a=p.parse_args()
    root=Path(a.out); root.mkdir(parents=True,exist_ok=True)
    report=[]
    for item in json.loads(Path(a.catalog).read_text(encoding="utf-8")):
        if not item.get("url"):
            report.append({"city":item["city"],"status":"no_download_url"}); continue
        path=root/(item["city"]+".csv")
        temp=path.with_suffix(".part")
        try:
            h=hashlib.sha256(); size=0
            with urlopen(Request(item["url"],headers={"User-Agent":"Address-open-data/0.1"}),timeout=120) as res, temp.open("wb") as f:
                for chunk in iter(lambda:res.read(1024*1024),b""):
                    size+=len(chunk)
                    if size>2*1024**3: raise ValueError("file exceeds 2 GiB")
                    h.update(chunk); f.write(chunk)
            if not size: raise ValueError("empty response")
            temp.replace(path)
            report.append({"city":item["city"],"status":"downloaded_unvalidated","bytes":size,"sha256":h.hexdigest()})
        except Exception as e:
            report.append({"city":item["city"],"status":"failed","error":str(e)})
        finally: temp.unlink(missing_ok=True)
    (root/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if any(r["status"]=="failed" for r in report): raise SystemExit(1)
if __name__=="__main__": run()
