"""다운로더 테스트 – 스킵, 재시도, 저장."""
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from airgrab.downloader import download_files
from airgrab.fetchers import RemoteFile


@pytest.fixture
def tmp_output(tmp_path):
    return tmp_path / "output"


class TestDownloadFiles:
    def test_skip_existing(self, tmp_output):
        """이미 존재하는 파일은 스킵."""
        tmp_output.mkdir()
        existing = tmp_output / "already.zip"
        existing.write_bytes(b"data")

        rf = RemoteFile(url="http://example.com/already.zip", filename="already.zip")
        result = download_files([rf], tmp_output)
        assert len(result) == 1
        assert result[0].filename == "already.zip"
        # 파일 내용이 변경되지 않았는지
        assert existing.read_bytes() == b"data"

    def test_skip_zero_byte_redownloads(self, tmp_output):
        """0바이트 파일은 스킵하지 않고 다시 받음."""
        tmp_output.mkdir()
        empty = tmp_output / "empty.zip"
        empty.write_bytes(b"")

        mock_resp = MagicMock()
        mock_resp.headers = {"Content-Length": "5"}
        mock_resp.iter_content.return_value = [b"hello"]
        mock_resp.raise_for_status = MagicMock()

        rf = RemoteFile(url="http://example.com/empty.zip", filename="empty.zip")
        with patch("airgrab.downloader.requests.get", return_value=mock_resp):
            result = download_files([rf], tmp_output)
        assert len(result) == 1
        assert empty.read_bytes() == b"hello"

    def test_creates_output_dir(self, tmp_output):
        """출력 디렉토리가 없으면 자동 생성."""
        assert not tmp_output.exists()

        mock_resp = MagicMock()
        mock_resp.headers = {"Content-Length": "3"}
        mock_resp.iter_content.return_value = [b"abc"]
        mock_resp.raise_for_status = MagicMock()

        rf = RemoteFile(url="http://example.com/file.txt", filename="file.txt")
        with patch("airgrab.downloader.requests.get", return_value=mock_resp):
            result = download_files([rf], tmp_output)
        assert tmp_output.exists()
        assert len(result) == 1

    def test_retry_on_failure(self, tmp_output):
        """실패 시 재시도 후 성공."""
        tmp_output.mkdir()

        good_resp = MagicMock()
        good_resp.headers = {"Content-Length": "2"}
        good_resp.iter_content.return_value = [b"ok"]
        good_resp.raise_for_status = MagicMock()

        rf = RemoteFile(url="http://example.com/retry.bin", filename="retry.bin")
        with patch("airgrab.downloader.requests.get", side_effect=[
            Exception("timeout"),
            good_resp,
        ]):
            result = download_files([rf], tmp_output)
        assert len(result) == 1
        assert (tmp_output / "retry.bin").read_bytes() == b"ok"

    def test_all_retries_fail(self, tmp_output):
        """모든 재시도 실패 시 빈 결과."""
        tmp_output.mkdir()
        rf = RemoteFile(url="http://example.com/fail.bin", filename="fail.bin")
        with patch("airgrab.downloader.requests.get", side_effect=Exception("fail")):
            result = download_files([rf], tmp_output)
        assert len(result) == 0
        assert not (tmp_output / "fail.bin").exists()

    def test_empty_list(self, tmp_output):
        """빈 파일 목록."""
        result = download_files([], tmp_output)
        assert result == []
