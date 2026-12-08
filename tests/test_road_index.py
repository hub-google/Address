import unittest
from build_admin import road_key,road_spelling
class RoadIndexTests(unittest.TestCase):
    def test_section_equivalence(self):
        for road in ("中興路三段","中興路3段","中興路３段","中興路 三段"):
            self.assertEqual(road_key(road),"中興路三段")
    def test_spelling(self):
        self.assertEqual(road_key("台中路"),"臺中路")
        self.assertEqual(road_spelling("台中路２段"),"台中路二段")
        self.assertEqual(road_key("三民路"),"三民路")
