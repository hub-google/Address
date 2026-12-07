import sqlite3
import unittest
from address import clean, init, insert, lookup

class AddressTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        init(self.db)
        # Synthetic coordinates for unit tests only; never shipped as real data.
        for a,lat,lon in [
          ("臺北市信義區市府路1號",25.0,121.0),
          ("臺北市大安區忠孝東路四段100號",25.1,121.1),
          ("金門縣金城鎮中正路100號",24.4,118.3),
          ("新北市板橋區中正路100號",25.2,121.2)]:
            insert(self.db,a,lat,lon,"synthetic-test","https://example.invalid","test")
    def tearDown(self): self.db.close()
    def test_clean(self):
        self.assertEqual(clean(" 北市信義區市府路１號 "), "臺北市信義區市府路1號")
        self.assertEqual(clean("台北市大安區忠孝東路4段一百號"),"臺北市大安區忠孝東路四段100號")
    def test_exact(self):
        r=lookup(self.db,"北市信義區市府路１號")
        self.assertEqual((r["status"],r["latitude"]),("matched",25.0))
    def test_floor(self):
        r=lookup(self.db,"臺北市信義區市府路1號5F")
        self.assertEqual(r["normalized_address"],"臺北市信義區市府路1號5樓")
        self.assertEqual(r["precision"],"doorplate")
    def test_ambiguous(self):
        r=lookup(self.db,"中正路100號")
        self.assertEqual(len(r["candidates"]),2)
        self.assertIsNone(r["latitude"])
    def test_incomplete(self):
        self.assertEqual(lookup(self.db,"市府路1號")["status"],"ambiguous")
    def test_not_found(self):
        self.assertIsNone(lookup(self.db,"臺北市信義區市府路2號")["longitude"])
    def test_conflict(self):
        insert(self.db,"臺北市信義區市府路1號",25.1,121.0,"synthetic-test","https://example.invalid","test")
        self.assertEqual(lookup(self.db,"臺北市信義區市府路1號")["status"],"ambiguous")
    def test_no_data(self):
        self.assertEqual(lookup(None,"市府路1號")["status"],"data_unavailable")
    def test_invalid(self):
        self.assertEqual(lookup(self.db,"")["status"],"invalid")
    def test_coordinate_rejection(self):
        with self.assertRaises(ValueError): insert(self.db,"臺北市信義區市府路1號",121,25,"test","https://example.invalid","test")
if __name__=="__main__": unittest.main()
