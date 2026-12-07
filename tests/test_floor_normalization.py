import unittest
from address import clean,door_and_floor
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
