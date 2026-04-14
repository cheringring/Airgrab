"""CLI 확장자 필터 로직 테스트."""
from airgrab.fetchers import RemoteFile


def _filter_by_ext(files: list[RemoteFile], ext: str | None) -> list[RemoteFile]:
    """cli.py의 확장자 필터 로직을 재현."""
    if not ext:
        return files
    exts = {e.strip().lstrip(".").lower() for e in ext.split(",")}
    return [f for f in files if any(f.filename.lower().endswith("." + e) for e in exts)]


def _make_files(*names: str) -> list[RemoteFile]:
    return [RemoteFile(url=f"http://x/{n}", filename=n) for n in names]


class TestExtFilter:
    def test_no_filter_returns_all(self):
        files = _make_files("a.zip", "b.whl", "c.tar.gz")
        assert len(_filter_by_ext(files, None)) == 3

    def test_single_ext(self):
        files = _make_files("a.zip", "b.whl", "c.tar.gz")
        result = _filter_by_ext(files, "zip")
        assert [f.filename for f in result] == ["a.zip"]

    def test_multiple_ext(self):
        files = _make_files("a.zip", "b.whl", "c.tar.gz", "d.jar")
        result = _filter_by_ext(files, "zip,whl")
        assert [f.filename for f in result] == ["a.zip", "b.whl"]

    def test_tar_gz(self):
        files = _make_files("a.zip", "b.tar.gz", "c.gz")
        result = _filter_by_ext(files, "tar.gz")
        assert [f.filename for f in result] == ["b.tar.gz"]

    def test_dot_prefix_ignored(self):
        files = _make_files("a.zip", "b.whl")
        result = _filter_by_ext(files, ".zip")
        assert [f.filename for f in result] == ["a.zip"]

    def test_case_insensitive(self):
        files = _make_files("A.ZIP", "b.Whl")
        result = _filter_by_ext(files, "zip")
        assert [f.filename for f in result] == ["A.ZIP"]

    def test_no_match(self):
        files = _make_files("a.zip", "b.whl")
        result = _filter_by_ext(files, "jar")
        assert result == []

    def test_spaces_in_ext(self):
        files = _make_files("a.zip", "b.whl")
        result = _filter_by_ext(files, " zip , whl ")
        assert len(result) == 2
