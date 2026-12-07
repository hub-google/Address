import sqlite3
import unittest
from address import clean, init, insert, lookup
# Actual published CWA weather station coordinates. Only facility-level tests;
# never included in the government doorplate production database.
CWA="https://hdps.cwa.gov.tw/static/state.html"
class AddressTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:"); init(self.db)
        for a,lat,lon in [
          ("臺北市信義區市府路1號",25.037822,121.564597),
          ("臺北市中正區公園路64號",25.037658,121.514853),
          ("新北市新店區莒光路29號",24.959207,121.525196),
          ("桃園市新屋區東興路二段946號",25.006725,121.047492),
          ("金門縣金城鎮金水里西海路一段250號",24.407306,118.289281)]:
            insert(self.db,a,lat,lon,"中央氣象署測站",CWA,"2026-12-07","facility")
    def tearDown(self): self.db.close()
    def test_normalization(self):
        self.assertEqual(clean("北市信義區市府路１號"),"臺北市信義區市府路1號")
        self.assertEqual(clean("桃園市新屋區東興路2段九四六號"),"桃園市新屋區東興路二段946號")
    def test_real_coordinates(self):
        r=lookup(self.db,"北市信義區市府路１號")
        self.assertEqual((r["status"],r["latitude"],r["longitude"],r["precision"]),("matched",25.037822,121.564597,"facility"))
        print("REAL_FACILITY_TEST "+str(r))
    def test_real_taoyuan(self):
        r=lookup(self.db,"桃園市新屋區東興路2段９４６號")
        self.assertEqual((r["latitude"],r["longitude"]),(25.006725,121.047492))
    def test_real_kinmen(self):
        self.assertEqual(lookup(self.db,"金門縣金城鎮金水里西海路1段250號")["longitude"],118.289281)
    def test_floor(self):
        r=lookup(self.db,"臺北市信義區市府路1號5F")
        self.assertEqual(r["normalized_address"],"臺北市信義區市府路1號5樓")
    def test_incomplete(self):
        self.assertEqual(lookup(self.db,"市府路1號")["status"],"ambiguous")
    def test_missing(self):
        self.assertIsNone(lookup(self.db,"臺北市信義區市府路999999號")["longitude"])
    def test_conflict(self):
        # Genuine postal outlet in the same building, not synthetic offset.
        insert(self.db,"臺北市信義區市府路1號",25.037536,121.563781,"中華郵政營業據點","https://www.post.gov.tw/post/internet/I_location/post.jsp?ID=1302&prsb_no=000149-7","2026-12-07","facility")
        self.assertEqual(lookup(self.db,"臺北市信義區市府路1號")["status"],"ambiguous")
    def test_no_data(self): self.assertEqual(lookup(None,"市府路1號")["status"],"data_unavailable")
    def test_invalid(self): self.assertEqual(lookup(self.db,"")["status"],"invalid")
if __name__=="__main__": unittest.main()
