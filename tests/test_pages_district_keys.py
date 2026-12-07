"""Legacy index keys use exact government branch inputs, never residences."""
import contextlib
import gzip
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from address import init, insert, split
from build_pages import alias_body, bucket, build, reconcile_district_key

# Current government postal premises; regressions only, not seeded into a live database.
# Their matching official points are verified separately against the hosted index.
CONTROLS = [
  ("桃園市平鎮區延平路二段221號", 24.945645, 121.209231, "https://data.gov.tw/dataset/157689"),
  ("臺南市左鎮區中正里中正15之3號", 23.023028, 120.40991, "https://data.gov.tw/dataset/120044"),
  ("臺南市新市區仁愛街217號", 23.07584, 120.29339, "https://data.gov.tw/dataset/120044"),
]


class PagesDistrictKeys(unittest.TestCase):
    def test_corrects_only_a_proven_split_boundary(self):
        address=CONTROLS[0][0]
        city,district,body=split(address)
        self.assertEqual(reconcile_district_key(address,city,"平鎮","區"+body,{district}), (district,body))
        self.assertEqual(reconcile_district_key(address,city,"平鎮","區"+body,set()), ("平鎮","區"+body))
        self.assertEqual(reconcile_district_key(address,city,"中壢","區"+body,{district}), ("中壢","區"+body))
        self.assertEqual(reconcile_district_key(address,city,district,body,{district}), (district,body))
        # Synthetic overlapping metadata, using only a real public branch input.
        self.assertEqual(reconcile_district_key(address,city,"平鎮","區"+body,{district,"平鎮區延"}), ("平鎮","區"+body))

    def test_build_rekeys_matching_rows_preserving_real_address_and_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);site=root/"site"; data=site/"data";data.mkdir(parents=True)
            admin={"districts":{"桃園市":["平鎮區"],"臺南市":["左鎮區","新市區"]},
                   "villages":{"中正里":["臺南市左鎮區"]}}
            (data/"admin.json").write_text(json.dumps(admin,ensure_ascii=False),encoding="utf-8")
            db=root/"input.sqlite"
            with contextlib.closing(sqlite3.connect(db)) as conn:
                init(conn)
                for address,lat,lon,url in CONTROLS:
                    insert(conn,address,lat,lon,"Government fixture",url,"dated fixture")
                    c,d,b=split(address)
                    conn.execute("UPDATE address SET district=?,body=? WHERE normalized=?", (d[:-1],d[-1]+b,address))
                conn.commit()
            previous=db.read_bytes()
            report={"generated_at":"2026-12-07","sources":[
                {"city":c,"status":"imported","source":{"page":u,"license":"政府資料開放授權條款第1版"}}
                for c,u in [("桃園市",CONTROLS[0][-1]),("臺南市",CONTROLS[1][-1])]]}
            audit=root/"report.json"
            audit.write_text(json.dumps(report,ensure_ascii=False),encoding="utf-8")
            build(db,audit,site)
            self.assertEqual(db.read_bytes(),previous,"the source snapshot must not be altered")
            manifest=json.loads((data/"manifest.json").read_text())
            self.assertEqual(manifest["total"],3)
            self.assertEqual(manifest["districts"]["桃園市"],["平鎮區"])
            self.assertEqual(set(manifest["districts"]["臺南市"]),{"左鎮區","新市區"})
            def shard(b):
                p=data/manifest["revision"]/(bucket(b)+".json.gz")
                if not p.exists():return []
                with gzip.open(p,"rt",encoding="utf-8") as stream:
                    return json.load(stream)
            for address,lat,lon,_ in CONTROLS:
                c,d,b=split(address)
                actual=[r for r in shard(b) if r[0]==b and r[1]==address]
                self.assertEqual(len(actual),1)
                self.assertEqual(actual[0][2:4],[lon,lat])
                self.assertFalse(any(r[1]==address for r in shard("區"+b) if r[0]=="區"+b))
                alias=alias_body(b,{"中正里"} if d=="左鎮區" else set())
                if alias!=b:
                    self.assertTrue(any(r[1]==address and r[0]==alias and r[5]==b for r in shard(alias)))
