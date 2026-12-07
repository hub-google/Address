import sqlite3
import unittest
from address import init
from refresh_sources import district_regressions

class DistrictRegressionTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        init(self.db)
        self.db.execute("ATTACH DATABASE ':memory:' AS county")
        self.db.execute("CREATE TABLE county.address AS SELECT * FROM address WHERE 0")
    def tearDown(self):
        self.db.close()
    def row(self,table,normalized,city,district,body):
        self.db.execute("INSERT INTO "+table+" VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (normalized,city,district,body,24.9,121.2,"source","https://data.gov.tw/dataset/1","date","doorplate"))
    def test_legacy_truncated_key_not_false_regression(self):
        address="桃園市平鎮區延平路二段221號"
        self.row("address",address,"桃園市","平鎮","區延平路二段221號")
        self.row("county.address",address,"桃園市","平鎮區","延平路二段221號")
        self.assertEqual(district_regressions(self.db,"桃園市"),{})
    def test_real_old_area_missing_is_rejected(self):
        self.row("address","桃園市中壢區新生路1號","桃園市","中壢區","新生路1號")
        self.row("county.address","桃園市平鎮區延平路1號","桃園市","平鎮區","延平路1號")
        self.assertIn("中壢區",district_regressions(self.db,"桃園市"))
    def test_similar_prefix_cannot_remap_unproven_address(self):
        self.row("address","桃園市平鎮南路1號","桃園市","平鎮","南路1號")
        self.row("county.address","桃園市平鎮區延平路1號","桃園市","平鎮區","延平路1號")
        self.assertIn("平鎮",district_regressions(self.db,"桃園市"))
    def test_exact_district_with_large_loss_is_rejected(self):
        for i in range(120):
            a="臺北市中山區吉林路"+str(i+1)+"號"
            self.row("address",a,"臺北市","中山區","吉林路"+str(i+1)+"號")
        for i in range(50):
            a="臺北市中山區吉林路"+str(i+1)+"號"
            self.row("county.address",a,"臺北市","中山區","吉林路"+str(i+1)+"號")
        self.assertEqual(district_regressions(self.db,"臺北市")["中山區"],{"previous":120,"candidate":50})
if __name__=="__main__":unittest.main()
