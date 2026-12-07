"""Validate a paired SQLite/report snapshot; reject missing or regressing releases."""
import argparse,json,sqlite3
from pathlib import Path
from address import CITIES

def validate(root):
    root=Path(root)
    db,report=root/"address.sqlite",root/"real-report.json"
    if not db.is_file() or not report.is_file():
        raise ValueError("SQLite/report snapshot missing")
    doc=json.loads(report.read_text(encoding="utf-8"))
    with sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True) as conn:
        if conn.execute("PRAGMA quick_check").fetchone()[0]!="ok":
            raise ValueError("SQLite snapshot integrity failed")
        counts=dict(conn.execute("SELECT city,COUNT(DISTINCT normalized) FROM address GROUP BY city"))
    actual={c:counts.get(c,0) for c in CITIES}
    if set(counts)-set(CITIES) or not sum(actual.values()) or actual!=doc.get("cities") or sum(actual.values())!=doc.get("total_distinct"):
        raise ValueError("SQLite/report coverage mismatch")
    return doc

def check_regression(doc, previous):
    for city,old in previous.get("cities",{}).items():
        if old and doc["cities"].get(city,0)<old*.90:
            raise ValueError(f"{city}: would lose >10% of published doorplates ({old} -> {doc['cities'].get(city,0)})")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",default="data")
    p.add_argument("--published",action="store_true")
    a=p.parse_args()
    doc=validate(a.root)
    if a.published:
        import requests
        response=requests.get("https://hub-google.github.io/Address/data/manifest.json",timeout=(10,40),headers={"Cache-Control":"no-cache"})
        response.raise_for_status()
        check_regression(doc,response.json())
    print("SNAPSHOT_VERIFIED "+json.dumps({"total":doc["total_distinct"],"cities":doc["cities"]},ensure_ascii=False))
if __name__=="__main__":main()
