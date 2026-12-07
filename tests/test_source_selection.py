import unittest
from unittest.mock import patch
from pathlib import Path
from refresh_sources import choose
from source_selection import official_host,official_candidates,OA_CODES
class SelectionTests(unittest.TestCase):
    def test_host(self):
        self.assertTrue(official_host("https://data.gov.tw/file"))
        self.assertFalse(official_host("https://evil.gov.tw.example.com/file"))
        self.assertFalse(official_host("https://drive.google.com/file"))
        self.assertEqual(len(OA_CODES),22)
    def test_metadata(self):
        spec={"page":"https://data.gov.tw/dataset/123","url":"https://a.gov.tw/old"}
        result=official_candidates(spec,{"123":[{"檔案格式":"CSV","資料下載網址":"https://a.gov.tw/new"}]})
        self.assertEqual(result[0]["url"],"https://a.gov.tw/new")
        self.assertEqual(result[0]["alternatives"],["https://a.gov.tw/old"])
    @patch("refresh_sources.oa_files")
    @patch("refresh_sources.official_files",side_effect=RuntimeError("unavailable"))
    def test_no_overwrite_official(self,official,oa):
        old={"status":"imported","source":{"source_kind":"government"}}
        r=choose({"city":"臺北市"},old,1000,{},True)
        self.assertEqual(r["status"],"retained_official");oa.assert_not_called()
    @patch("refresh_sources.import_files")
    @patch("refresh_sources.oa_files")
    @patch("refresh_sources.official_files",side_effect=RuntimeError("unavailable"))
    def test_missing_city_fallback(self,official,oa,imp):
        oa.return_value=({"attribution":"test","config_sha256":"abcdef","source_kind":"openaddresses"},[])
        imp.return_value={"city":"臺北市","status":"imported"}
        r=choose({"city":"臺北市"},None,0,{})
        oa.assert_called_once();self.assertEqual(r["attempts"][0]["source_kind"],"government")
    @patch("refresh_sources.oa_files")
    @patch("refresh_sources.import_files")
    @patch("refresh_sources.official_files",return_value=[])
    def test_official_first(self,official,imp,oa):
        imp.return_value={"city":"臺北市","status":"imported"}
        choose({"city":"臺北市"},None,0,{})
        oa.assert_not_called()
