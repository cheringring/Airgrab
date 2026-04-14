"""검수 로직 테스트."""
import zipfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from airgrab.fetchers import RemoteFile
from airgrab.verify import check_byte_size, check_zip_integrity, check_sha256, verify_files


class TestCheckByteSize:
    def test_match(self, tmp_path):
        f = tmp_path / "ok.zip"
        f.write_bytes(b"x" * 100)
        mock_resp = MagicMock()
        mock_resp.headers = {"Content-Length": "100"}
        with patch("airgrab.verify.requests.head", return_value=mock_resp):
            assert check_byte_size(f, "http://example.com/ok.zip") is True

    def test_mismatch(self, tmp_path):
        f = tmp_path / "bad.zip"
        f.write_bytes(b"x" * 50)
        mock_resp = MagicMock()
        mock_resp.headers = {"Content-Length": "100"}
        with patch("airgrab.verify.requests.head", return_value=mock_resp):
            assert check_byte_size(f, "http://example.com/bad.zip") is False

    def test_head_fails_returns_ok(self, tmp_path):
        f = tmp_path / "any.zip"
        f.write_bytes(b"x")
        with patch("airgrab.verify.requests.head", side_effect=Exception("fail")):
            assert check_byte_size(f, "http://example.com/any.zip") is True


class TestCheckZipIntegrity:
    def test_valid_zip(self, tmp_path):
        f = tmp_path / "good.zip"
        with zipfile.ZipFile(f, "w") as zf:
            zf.writestr("hello.txt", "world")
        assert check_zip_integrity(f) is True

    def test_corrupt_zip(self, tmp_path):
        f = tmp_path / "corrupt.zip"
        f.write_bytes(b"PK\x03\x04not a real zip")
        assert check_zip_integrity(f) is False

    def test_non_zip_skipped(self, tmp_path):
        f = tmp_path / "data.whl"
        f.write_bytes(b"whatever")
        assert check_zip_integrity(f) is True


class TestCheckSha256:
    def test_match(self, tmp_path):
        f = tmp_path / "file.bin"
        f.write_bytes(b"test")
        import hashlib
        expected = hashlib.sha256(b"test").hexdigest()
        assert check_sha256(f, expected) is True

    def test_mismatch(self, tmp_path):
        f = tmp_path / "file.bin"
        f.write_bytes(b"test")
        assert check_sha256(f, "0" * 64) is False

    def test_none_skipped(self, tmp_path):
        f = tmp_path / "file.bin"
        f.write_bytes(b"test")
        assert check_sha256(f, None) is True


class TestVerifyFiles:
    def test_missing_file(self, tmp_path):
        rf = RemoteFile(url="http://x/missing.zip", filename="missing.zip")
        passed, failed = verify_files([rf], tmp_path, sample=False)
        assert passed == 0
        assert failed == 1

    def test_all_pass(self, tmp_path):
        f = tmp_path / "ok.zip"
        with zipfile.ZipFile(f, "w") as zf:
            zf.writestr("a.txt", "a")
        rf = RemoteFile(url="http://x/ok.zip", filename="ok.zip")
        mock_resp = MagicMock()
        mock_resp.headers = {"Content-Length": str(f.stat().st_size)}
        with patch("airgrab.verify.requests.head", return_value=mock_resp):
            passed, failed = verify_files([rf], tmp_path, sample=False)
        assert passed == 1
        assert failed == 0
