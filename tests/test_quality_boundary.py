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
        with self.assertRaisesRegex(ValueError,"all official boundary sources failed"):
            verified_boundaries()
        boundaries.assert_not_called()
