import unittest
from real_data import statistical_district_code,parse_doorplate
class TestStatisticalDistrictCodes(unittest.TestCase):
    def test_municipal(self):
        self.assertEqual(statistical_district_code("67000010"),"6700100")
        self.assertEqual(statistical_district_code("67000370"),"6703700")
        self.assertEqual(statistical_district_code("68000130"),"6801300")
    def test_county(self):
        self.assertEqual(statistical_district_code("10005010"),"1000501")
        self.assertEqual(statistical_district_code("09020010"),"0902001")
        self.assertIsNone(statistical_district_code("67000011"))
    def test_floor(self):
        self.assertEqual(parse_doorplate("嘉義市東區某路215號二樓1"),"嘉義市東區某路215號")
