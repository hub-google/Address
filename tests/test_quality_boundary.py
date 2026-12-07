import unittest
from unittest.mock import patch
from quality_audit import verified_boundaries, BOUND_URL, BOUND_FALLBACK

class OfficialBoundaryFallbackTests(unittest.TestCase):
    @patch("quality_audit.boundaries")
    @patch("quality_audit.download")
    def test_primary_official_boundary(self, download, boundaries):
        download.return_value=b"mock_zip"
        boundaries.return_value={("臺北市","大安區"):object()}
        result,url,digest=verified_boundaries()
        self.assertEqual(url,BOUND_URL)
        self.assertEqual(len(result),1)
        download.assert_called_once_with(BOUND_URL)
    @patch("quality_audit.boundaries")
    @patch("quality_audit.download")
    def test_official_backup_after_403(self, download, boundaries):
        download.side_effect=[PermissionError("403"),b"real_shapefile"]
        boundaries.return_value={("臺北市","大安區"):object()}
        result,url,digest=verified_boundaries()
        self.assertEqual(url,BOUND_FALLBACK)
        self.assertEqual(download.call_count,2)
    @patch("quality_audit.boundaries")
    @patch("quality_audit.download")
    def test_no_source_does_not_claim_verified(self, download, boundaries):
        download.side_effect=PermissionError("403")
        with self.assertRaisesRegex(ValueError,"all official boundary sources and checksum-verified NLSC mirror failed"):
            verified_boundaries()
        boundaries.assert_not_called()

    @patch("quality_audit.pinned_geojson_boundaries")
    @patch("quality_audit.boundaries")
    @patch("quality_audit.download")
    def test_checksum_verified_official_derivative_after_two_unavailable_government_hosts(self, download, boundaries, derivative):
        download.side_effect=[PermissionError("official temporarily blocked"),PermissionError("403"),b"checked_geometry"]
        derivative.return_value={("臺北市","大安區"):object()}
        result,url,digest=verified_boundaries()
        self.assertIn("geo.maderaojen.me/datasets/tw-townships",url)
        self.assertEqual(len(result),1)
        derivative.assert_called_once_with(b"checked_geometry")
    def test_unpinned_mirror_bytes_are_rejected(self):
        from quality_audit import pinned_geojson_boundaries
        with self.assertRaisesRegex(ValueError,"checksum mismatch"):
            pinned_geojson_boundaries(b'{"type":"FeatureCollection","features":[]}')

    def test_historical_district_name_is_reconciled_only_from_full_doorplate(self):
        from quality_audit import canonical_geo_key
        polygons={("桃園市","平鎮區"),("桃園市","中壢區"),("臺南市","左鎮區"),("臺南市","新市區")}
        self.assertEqual(canonical_geo_key(("桃園市","平鎮"),"桃園市平鎮區延平路二段221號",polygons),("桃園市","平鎮區"))
        self.assertEqual(canonical_geo_key(("臺南市","左鎮"),"臺南市左鎮區中正里中正15之3號",polygons),("臺南市","左鎮區"))
        self.assertEqual(canonical_geo_key(("臺南市","新市"),"臺南市新市區仁愛街217號",polygons),("臺南市","新市區"))
        self.assertEqual(canonical_geo_key(("桃園市","平鎮"),"桃園市中壢區新生路1號",polygons),("桃園市","平鎮"))
