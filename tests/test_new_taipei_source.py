"""Read the exact 168887 CSV shape; projection controls are not real addresses."""
import csv
import io
import json
import sqlite3
import unittest
from pathlib import Path

from pyproj import Transformer

from address import init, insert, lookup
from real_data import convert, csv_text

CATALOG = Path(__file__).resolve().parents[1] / "sources" / "catalog.json"
HEADER = ("countycode", "areacode", "village", "neighbor", "street、road、section",
          "area", "lane", "alley", "number", "x_3826", "y_3826")
CODES = {"65000010": "板橋區"}  # Official NTPC district codebook, first district.
TEST_STREET = "虛構測試路一段"
BASE = "新北市板橋區" + TEST_STREET + "12巷3弄"


class NewTaipeiSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = next(s for s in json.loads(CATALOG.read_text(encoding="utf-8"))
                        if s.get("page") == "https://data.gov.tw/dataset/168887")
        cls.transform = Transformer.from_crs(cls.spec["crs"], "EPSG:4326",
                                             always_xy=True).transform

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        init(self.db)

    def insert_control(self, number, x, y):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(HEADER)
        writer.writerow(("65000", "65000010", "某測試里", "03鄰", TEST_STREET,
                         "", "12巷", "3弄", number, x, y))
        row, = csv_text(stream.getvalue().encode("utf-8-sig"))
        addr, lat, lon = convert(row, self.spec, CODES, type(self).transform)
        insert(self.db, addr, lat, lon, self.spec["source"], self.spec["page"],
               self.spec["version"])
        return addr

    def test_official_header_projection_and_separate_number_suffixes(self):
        self.assertEqual(self.spec["crs"], "EPSG:3826")
        for tail, x, y, lon in (("10號之2", 250000, 2765777.564, 121.0),
                                 ("10之2號", 300470.412, 2765870.634, 121.5)):
            with self.subTest(tail=tail):
                addr = self.insert_control(tail, x, y)
                self.assertEqual(addr, BASE + tail)
                result = lookup(self.db, addr)
                self.assertEqual((result["status"], result["precision"]), ("matched", "doorplate"))
                self.assertEqual(result["source_url"], self.spec["page"])
                self.assertAlmostEqual(result["latitude"], 25.0, places=7)
                self.assertAlmostEqual(result["longitude"], lon, places=7)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM address").fetchone()[0], 2)

    def test_invalid_rows_do_not_create_fallback_coordinates(self):
        self.insert_control("10號", 250000, 2765777.564)
        for number, x, y, error in (("11號", "", 2765777.564, "missing coordinate"),
                                       ("11號", 2765777.564, 250000, "outside Taiwan"),
                                       ("", 250000, 2765777.564, "not a complete doorplate"),
                                       ("11號地下室", 250000, 2765777.564, "not a complete doorplate")):
            with self.subTest(number=number, error=error), self.assertRaisesRegex(ValueError, error):
                self.insert_control(number, x, y)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM address").fetchone()[0], 1)
        for suffix in ("11號", "11號地下室"):
            missing = lookup(self.db, BASE + suffix)
            self.assertNotEqual(missing["status"], "matched")
            self.assertIsNone(missing["latitude"])
            self.assertIsNone(missing["longitude"])
