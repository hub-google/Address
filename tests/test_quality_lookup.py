import json,sqlite3,tempfile,unittest
from pathlib import Path
from address import init,insert,lookup

class QualityFlaggedPythonLookup(unittest.TestCase):
    def test_only_matching_quality_revision_hides_coordinate(self):
        with tempfile.TemporaryDirectory() as path:
            root=Path(path);db=root/"address.sqlite"
            with sqlite3.connect(db) as conn:
                init(conn)
                insert(conn,"臺北市大安區仁愛路一段1號",25.1,121.5,"官方","https://data.gov.tw/dataset/1","version")
                conn.commit()
                report={"generated_at":"verified","total_distinct":1}
                (root/"real-report.json").write_text(json.dumps(report))
                quality={"generated_at":"verified","total_unique_doors":1,"cities":{"臺北市":{"unassessed_coordinate_rows":0}},
                         "sources":{"district_boundaries":{"status":"verified","entries":368}},
                         "outside_district_points":[[25.1,121.5]]}
                (root/"quality-report.json").write_text(json.dumps(quality))
                actual=lookup(conn,"臺北市大安區仁愛路一段1號")
                self.assertEqual(actual["status"],"coordinate_review")
                self.assertIsNone(actual["latitude"]);self.assertIsNone(actual["longitude"])
                quality["generated_at"]="outdated"
                (root/"quality-report.json").write_text(json.dumps(quality))
                actual=lookup(conn,"臺北市大安區仁愛路一段1號")
                self.assertEqual(actual["status"],"matched")
                self.assertEqual(actual["latitude"],25.1)
    def test_memory_database_without_quality_never_guesses(self):
        conn=sqlite3.connect(":memory:")
        try:
            init(conn)
            insert(conn,"臺北市大安區仁愛路一段1號",25.1,121.5,"官方","https://data.gov.tw/dataset/1","v1")
            self.assertEqual(lookup(conn,"臺北市大安區仁愛路一段1號")["status"],"matched")
        finally:conn.close()
