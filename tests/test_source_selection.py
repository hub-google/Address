import unittest
from unittest.mock import patch
from pathlib import Path
from refresh_sources import choose
from source_selection import official_host,official_candidates,oa_config,OA_CODES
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

    @patch.dict("os.environ",{"GH_TOKEN":"test-token"})
    @patch("source_selection.requests.get")
    def test_oa_directory_uses_authenticated_api(self,get):
        from unittest.mock import Mock
        raw=Mock(status_code=404)
        listing=Mock(status_code=200);listing.json.return_value=[{"name":"yilan.json"}]
        get.side_effect=[raw,listing]
        with self.assertRaisesRegex(ValueError,"district/other definitions: yilan.json"):
            oa_config("宜蘭縣")
        self.assertNotIn("headers",get.call_args_list[0].kwargs)
        self.assertEqual(get.call_args_list[1].kwargs["headers"]["Authorization"],"Bearer test-token")

class SourceDoorplateEncodingTests(unittest.TestCase):
    def test_source_delimiter(self):
        from refresh_sources import source_house_number
        from real_data import parse_doorplate
        for city in ("新竹縣","雲林縣"):
            for raw,expected in (("23I-","23號"),("２３之３I-","23之3號"),("23I-三樓","23號"),("23之3I-十一樓","23之3號"),("23I-2樓1","23號"),("23I-2F-1","23號"),("23I-2樓-1","23號")):
                with self.subTest(city=city,raw=raw):
                    self.assertEqual(parse_doorplate(source_house_number(raw,{"city":city})),expected)
    def test_unknown_units_not_guessed(self):
        from refresh_sources import source_house_number
        with self.assertRaises(ValueError):source_house_number("23I-4",{"city":"新竹縣"})
        self.assertEqual(source_house_number("23I-",{"city":"臺北市"}),"23I-")
