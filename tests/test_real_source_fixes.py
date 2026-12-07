import unittest
from real_data import parse_doorplate
class RealSourceFixes(unittest.TestCase):
    def test_floor_extraction(self):
        self.assertEqual(parse_doorplate("新北市板橋區文化路一段12號3樓"),"新北市板橋區文化路一段12號")
    def test_preserve_distinct_subnumber(self):
        self.assertEqual(parse_doorplate("新北市板橋區文化路一段12號之3"),"新北市板橋區文化路一段12號之3")
        self.assertEqual(parse_doorplate("新北市板橋區文化路一段12之3號"),"新北市板橋區文化路一段12之3號")
