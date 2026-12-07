import unittest,sqlite3
from address import split,init,insert
class DistrictPrefix(unittest.TestCase):
    def test_municipal_district_contains_town_character(self):
        self.assertEqual(split("高雄市前鎮區測試路1號"),("高雄市","前鎮區","測試路1號"))
        c=sqlite3.connect(":memory:");init(c);insert(c,"高雄市前鎮區測試路1號",22.6,120.3,"test","https://example.org","test")
        self.assertEqual(c.execute("select district,body from address").fetchone(),("前鎮區","測試路1號"))
    def test_county_city(self):
        self.assertEqual(split("新竹縣竹北市測試路1號"),("新竹縣","竹北市","測試路1號"))
