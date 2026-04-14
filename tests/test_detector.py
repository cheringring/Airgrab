"""URL 타입 감지 테스트."""
from unittest.mock import patch, MagicMock

from airgrab.detector import UrlType, _hint_from_pattern, detect


class TestHintFromPattern:
    def test_cdn_plugins(self):
        assert _hint_from_pattern("https://cdn.downloads.dataiku.com/public/dss-plugins/") == UrlType.CDN_PLUGINS

    def test_cdn_samples(self):
        assert _hint_from_pattern("https://cdn.downloads.dataiku.com/public/dss-samples/") == UrlType.CDN_SAMPLES

    def test_nexus_by_port(self):
        assert _hint_from_pattern("http://192.168.1.1:8081") == UrlType.NEXUS

    def test_nexus_by_path(self):
        assert _hint_from_pattern("http://nexus.local/repository/my-repo") == UrlType.NEXUS

    def test_unknown(self):
        assert _hint_from_pattern("https://example.com/files/") is None

    def test_cdn_case_insensitive_host(self):
        assert _hint_from_pattern("https://CDN.Downloads.Dataiku.COM/public/dss-plugins/") == UrlType.CDN_PLUGINS


class TestDetect:
    def test_cdn_plugins_no_probe(self):
        """CDN 플러그인은 패턴만으로 확정, 프로브 안 함."""
        result = detect("https://cdn.downloads.dataiku.com/public/dss-plugins/")
        assert result == UrlType.CDN_PLUGINS

    def test_cdn_samples_no_probe(self):
        result = detect("https://cdn.downloads.dataiku.com/public/dss-samples/")
        assert result == UrlType.CDN_SAMPLES

    @patch("airgrab.detector._probe_nexus", return_value=True)
    def test_nexus_with_probe(self, mock_probe):
        result = detect("http://192.168.1.1:8081")
        assert result == UrlType.NEXUS
        mock_probe.assert_called()

    @patch("airgrab.detector._probe_url", return_value=UrlType.SINGLE_FILE)
    def test_single_file_via_probe(self, mock_probe):
        result = detect("https://example.com/archive.zip")
        assert result == UrlType.SINGLE_FILE

    @patch("airgrab.detector._probe_url", return_value=UrlType.GENERIC_HTTP)
    def test_generic_http_via_probe(self, mock_probe):
        result = detect("https://example.com/files/")
        assert result == UrlType.GENERIC_HTTP
