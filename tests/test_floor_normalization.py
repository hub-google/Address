import sqlite3
import unittest
from address import clean, door_and_floor, init, insert, lookup
class FloorNormalizationTests(unittest.TestCase):
    def test_mixed_floor(self):
        for raw in ["北市信義區市府路一號四F之一","台北市信義區市府路1號4F-1","臺北市信義區市府路1號四樓之一"]:
            s=clean(raw)
            self.assertEqual(s,"臺北市信義區市府路1號4樓之1")
            self.assertEqual(door_and_floor(s),("臺北市信義區市府路1號","4樓之1"))
    def test_basement(self):
        self.assertEqual(clean("臺北市信義區市府路1號地下室壹層之１"),"臺北市信義區市府路1號地下1樓之1")
    def test_subnumber(self):
        self.assertEqual(door_and_floor(clean("臺北市信義區市府路1號之2")),("臺北市信義區市府路1號之2",""))

    def test_floor_range_lookup(self):
        base = "臺北市大安區測試路12號"
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        init(conn)
        insert(conn, base, 25, 121, "synthetic", "https://example.invalid", "test")
        for raw, expected in [
            ("三至五樓", "3至5樓"), ("3樓－5樓", "3樓-5樓"),
            ("３～５樓", "3~5樓"), ("三F–五F", "3樓–5樓"),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(door_and_floor(clean(base + raw)), (base, expected))
                r = lookup(conn, base + raw)
                self.assertEqual((r["status"], r["precision"]), ("matched", "doorplate"))
                self.assertEqual(r["normalized_address"], base + expected)
                self.assertEqual(door_and_floor(clean(r["normalized_address"])), (base, expected))
        for raw in [
            base+"5至3樓", base+"3至3樓", base+"0至5樓",
            base+"3樓之2至5樓", base+"地下1樓至3樓", base+"3至5樓(備註)",
            "臺北市大安區測試路12、13號3至5樓", "臺北市大安區測試路12號、13號3至5樓", "臺北市大安區測試路12至13號3至5樓",
        ]:
            with self.subTest(raw=raw):
                r = lookup(conn, raw)
                self.assertEqual(r["status"], "invalid")
                self.assertIsNone(r["latitude"])
        self.assertIsNone(lookup(conn, "臺北市大安區測試路13號3至5樓")["latitude"])
        insert(conn, base, 25.1, 121, "synthetic", "https://example.invalid", "test")
        conflict = lookup(conn, base + "3至5樓")
        self.assertEqual(conflict["status"], "ambiguous")
        self.assertIsNone(conflict["latitude"])
