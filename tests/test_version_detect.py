"""버전 감지 로직 유닛 테스트.

실제 HTTP 요청 없이 _ver_key, _pick_latest_dir, _pick_latest_zip_version을 검증한다.
"""
import pytest

from airgrab.fetchers import _is_downloadable, _pick_latest_dir, _pick_latest_file_version, _ver_key


# ---------------------------------------------------------------------------
# _ver_key
# ---------------------------------------------------------------------------

class TestVerKey:
    def test_dss_style(self):
        assert _ver_key("dss-14.4") == (14, 4)

    def test_semver(self):
        assert _ver_key("v3.2.1") == (3, 2, 1)

    def test_calver(self):
        assert _ver_key("2024.1") == (2024, 1)

    def test_no_numbers(self):
        assert _ver_key("latest") == ()

    def test_sorting(self):
        names = ["dss-9.0", "dss-14.4", "dss-14.10", "dss-3.1"]
        assert sorted(names, key=_ver_key) == [
            "dss-3.1", "dss-9.0", "dss-14.4", "dss-14.10",
        ]

    def test_mixed_format_sorting(self):
        names = ["v1.0.0", "v2.10.0", "v2.9.0", "v10.0.0"]
        assert sorted(names, key=_ver_key) == [
            "v1.0.0", "v2.9.0", "v2.10.0", "v10.0.0",
        ]


# ---------------------------------------------------------------------------
# _pick_latest_dir
# ---------------------------------------------------------------------------

class TestPickLatestDir:
    def test_dss_versions(self):
        links = ["../", "./", "dss-13.0/", "dss-14.4/", "dss-14.10/", "dss-9.0/"]
        assert _pick_latest_dir(links) == "dss-14.10"

    def test_calver(self):
        links = ["../", "2023.2/", "2024.1/", "2023.12/"]
        assert _pick_latest_dir(links) == "2024.1"

    def test_semver(self):
        links = ["../", "v1.0/", "v2.3/", "v2.12/", "v10.0/"]
        assert _pick_latest_dir(links) == "v10.0"

    def test_no_version_dirs(self):
        links = ["../", "./", "docs/", "images/"]
        assert _pick_latest_dir(links) is None

    def test_ignores_non_dirs(self):
        links = ["../", "dss-14.4/", "readme.txt", "v2.0/"]
        # readme.txt는 /로 안 끝나니까 무시
        assert _pick_latest_dir(links) == "dss-14.4"

    def test_single_dir(self):
        links = ["../", "release-1/"]
        assert _pick_latest_dir(links) == "release-1"

    def test_empty(self):
        assert _pick_latest_dir([]) is None


# ---------------------------------------------------------------------------
# _pick_latest_file_version
# ---------------------------------------------------------------------------

class TestPickLatestFileVersion:
    def test_dss_plugins(self):
        zips = [
            "plugin-foo-dss-14.4.zip",
            "plugin-foo-dss-13.0.zip",
            "plugin-foo-dss-14.10.zip",
        ]
        # 접두사-버전 패턴으로 추출 → dss-14.10
        assert _pick_latest_file_version(zips) == "dss-14.10"

    def test_semver_libs(self):
        zips = ["mylib-3.1.0.zip", "mylib-3.2.1.zip", "mylib-2.9.0.zip"]
        # 접두사-버전 패턴 → mylib-3.2.1
        assert _pick_latest_file_version(zips) == "mylib-3.2.1"

    def test_calver(self):
        zips = ["data-2023.2.zip", "data-2024.1.zip"]
        assert _pick_latest_file_version(zips) == "data-2024.1"

    def test_no_version_in_names(self):
        zips = ["archive.zip", "backup.zip"]
        assert _pick_latest_file_version(zips) is None

    def test_single_zip(self):
        zips = ["release-5.0.zip"]
        assert _pick_latest_file_version(zips) == "release-5.0"

    def test_mixed_prefixes(self):
        zips = [
            "alpha-1.0.zip",
            "beta-2.0.zip",
            "alpha-3.0.zip",
        ]
        assert _pick_latest_file_version(zips) == "alpha-3.0"

    def test_pure_numeric_fallback(self):
        zips = ["3.1.0.zip", "3.2.1.zip", "2.9.0.zip"]
        assert _pick_latest_file_version(zips) == "3.2.1"

    def test_whl_files(self):
        whls = ["pandas-2.1.0.whl", "pandas-2.2.3.whl", "pandas-1.5.0.whl"]
        assert _pick_latest_file_version(whls) == "pandas-2.2.3"

    def test_tar_gz_files(self):
        tars = ["numpy-1.24.0.tar.gz", "numpy-1.26.4.tar.gz"]
        assert _pick_latest_file_version(tars) == "numpy-1.26.4"

    def test_mixed_extensions(self):
        mixed = [
            "pkg-1.0.zip",
            "pkg-2.0.whl",
            "pkg-1.5.tar.gz",
        ]
        assert _pick_latest_file_version(mixed) == "pkg-2.0"

    def test_jar_files(self):
        jars = ["commons-lang-3.12.0.jar", "commons-lang-3.14.0.jar"]
        assert _pick_latest_file_version(jars) == "lang-3.14.0"

    def test_empty(self):
        assert _pick_latest_file_version([]) is None


# ---------------------------------------------------------------------------
# _is_downloadable
# ---------------------------------------------------------------------------

class TestIsDownloadable:
    def test_zip(self):
        assert _is_downloadable("file.zip") is True

    def test_whl(self):
        assert _is_downloadable("pandas-2.0.whl") is True

    def test_tar_gz(self):
        assert _is_downloadable("numpy-1.0.tar.gz") is True

    def test_parent_dir(self):
        assert _is_downloadable("../") is False

    def test_current_dir(self):
        assert _is_downloadable("./") is False

    def test_subdir(self):
        assert _is_downloadable("subdir/") is False

    def test_no_extension(self):
        assert _is_downloadable("README") is True
