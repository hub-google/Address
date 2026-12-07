"""CSV batch query; output JSONL to avoid spreadsheet formula injection."""
import argparse,csv,json
from address import connect,lookup
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("input");p.add_argument("output");p.add_argument("--db",default="data/address.sqlite");p.add_argument("--column",default="address")
    a=p.parse_args();db=connect(a.db)
    try:
        with open(a.input,encoding="utf-8-sig",newline="") as f,open(a.output,"w",encoding="utf-8") as o:
            reader=csv.DictReader(f)
            if a.column not in (reader.fieldnames or []): raise ValueError("missing address column")
            for row in reader: o.write(json.dumps(lookup(db,row[a.column]),ensure_ascii=False)+"\n")
    finally:
        if db is not None: db.close()
