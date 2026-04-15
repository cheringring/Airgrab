"""Fetch file lists from various sources."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from urllib.parse import urljoin

import requests
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from airgrab.config import NEXUS_REPO, REQUEST_TIMEOUT

console = Console()


@dataclass
class RemoteFile:
    """Represents a downloadable remote file."""
    url: str
    filename: str
    sha256: str | None = None  # only Nexus provides this


# ---------------------------------------------------------------------------
# CDN helpers
# ---------------------------------------------------------------------------

def _cdn_index_links(base_url: str) -> list[str]:
    """Parse an Apache/Nginx HTML directory index and return hrefs."""
    resp = requests.get(base_url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return re.findall(r'href="([^"?#]+)"', resp.text)


def _ver_key(name: str) -> tuple[int, ...]:
    """문자열에서 숫자 부분만 추출해서 정렬 키로 사용. 예: 'dss-14.4' → (14, 4), 'v3.2.1' → (3, 2, 1)"""
    nums = re.findall(r"\d+", name)
    return tuple(int(n) for n in nums)


def _pick_latest_dir(links: list[str]) -> str | None:
    """디렉토리 목록에서 숫자가 포함된 최신 디렉토리를 고른다. 패턴 무관."""
    dirs = []
    for link in links:
        name = link.strip("/")
        if name in ("..", ".") or not link.endswith("/"):
            continue
        # 숫자가 하나라도 있어야 버전 디렉토리로 간주
        if re.search(r"\d", name):
            dirs.append(name)
    if not dirs:
        return None
    dirs.sort(key=_ver_key)
    return dirs[-1]


def _is_downloadable(name: str) -> bool:
    """디렉토리 링크나 네비게이션이 아닌 실제 파일인지 판별."""
    if name in ("../", "./") or name.endswith("/"):
        return False
    # 확장자가 있는 파일이면 다운로드 대상
    # 확장자 없어도 디렉토리가 아니면 파일로 간주
    return True


def _pick_latest_file_version(filenames: list[str]) -> str | None:
    """파일명 목록에서 공통 버전 토큰(숫자 포함)을 추출하고 최신을 고른다.

    예: ['plugin-dss-14.4.zip', 'plugin-dss-15.0.zip'] → 'dss-15.0'
        ['mylib-3.2.1.whl', 'mylib-3.1.0.whl'] → 'mylib-3.2.1'
    """
    # 파일명에서 버전 토큰 추출.
    # 1차: 접두사-숫자.숫자 (예: dss-14.4, v3.2.1)
    # 2차: 순수 숫자.숫자 (예: 3.2.1, 2024.1)
    prefix_pattern = re.compile(r"([a-zA-Z]+-\d+(?:\.\d+)+)")
    pure_pattern = re.compile(r"(\d+(?:\.\d+)+)")

    versions: set[str] = set()
    for name in filenames:
        # 확장자 제거 (.tar.gz 같은 이중 확장자도 처리)
        stem = re.sub(r"(?:\.tar)?\.(?:zip|gz|whl|jar|tar|bz2|xz|tgz|egg|rpm|deb|msi|exe|dmg|pkg)$", "", name)
        m = prefix_pattern.search(stem)
        if m:
            versions.add(m.group(1))

    # 접두사 패턴이 하나도 없으면 순수 숫자 패턴으로 폴백
    if not versions:
        for name in filenames:
            stem = re.sub(r"(?:\.tar)?\.(?:zip|gz|whl|jar|tar|bz2|xz|tgz|egg|rpm|deb|msi|exe|dmg|pkg)$", "", name)
            m = pure_pattern.search(stem)
            if m:
                versions.add(m.group(1))

    if not versions:
        return None
    return max(versions, key=_ver_key)


def _resolve_version_dir(base_url: str, version_tag: str | None) -> str | None:
    """디렉토리 기반 버전 결정. 명시적 지정 > 자동 감지(최신 디렉토리)."""
    if version_tag:
        return version_tag
    try:
        links = _cdn_index_links(base_url.rstrip("/") + "/")
        detected = _pick_latest_dir(links)
        if detected:
            console.print(f"[dim]auto-detected version dir: {detected}[/dim]")
            return detected
    except Exception:
        pass
    return None


def fetch_cdn_plugins(base_url: str, version_tag: str | None = None) -> list[RemoteFile]:
    """CDN 플러그인 다운로드 목록 생성.

    구조: base_url / 플러그인명 / 버전디렉토리 / 파일
    예: .../dss-plugins/ab-test-calculator/dss-14.4/dss-plugin-ab-test-calculator-1.0.2.zip

    1. 첫 번째 플러그인 하위에서 버전 디렉토리 목록을 읽어 최신 버전 자동 감지
    2. 모든 플러그인의 해당 버전 디렉토리에서 파일 목록 수집 (병렬)
    """
    base = base_url.rstrip("/") + "/"
    top_links = _cdn_index_links(base)
    plugin_dirs = [l for l in top_links if l not in ("../", "./") and l.endswith("/")]

    if not plugin_dirs:
        console.print("[red]No plugin directories found.[/red]")
        return []

    # --- 버전 결정 ---
    version = version_tag
    if not version:
        # 첫 번째 플러그인의 하위 디렉토리에서 버전 자동 감지
        for pd in plugin_dirs:
            try:
                sub_links = _cdn_index_links(urljoin(base, pd))
                detected = _pick_latest_dir(sub_links)
                if detected:
                    version = detected
                    console.print(f"[dim]auto-detected version: {version}[/dim]")
                    break
            except Exception:
                continue

    if not version:
        console.print("[yellow]Could not detect version.[/yellow]")
        return []

    console.print(f"[cyan]Target version: {version}[/cyan]")
    console.print(f"[dim]Scanning {len(plugin_dirs)} plugins…[/dim]")

    # --- 각 플러그인의 버전 디렉토리에서 파일 수집 (병렬) ---
    def _fetch_one(plugin_link: str) -> list[RemoteFile]:
        version_url = urljoin(base, plugin_link + version + "/")
        try:
            file_links = _cdn_index_links(version_url)
        except Exception:
            return []
        result = []
        for fl in file_links:
            if _is_downloadable(fl):
                url = urljoin(version_url, fl)
                result.append(RemoteFile(url=url, filename=fl))
        return result

    files: list[RemoteFile] = []
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("Scanning plugins…", total=len(plugin_dirs))
        with ThreadPoolExecutor(max_workers=10) as pool:
            futures = {pool.submit(_fetch_one, pd): pd for pd in plugin_dirs}
            for future in as_completed(futures):
                result = future.result()
                files.extend(result)
                progress.advance(task)

    return files


def fetch_cdn_samples(base_url: str, version_tag: str | None = None) -> list[RemoteFile]:
    """List sample ZIPs. Try specified/auto-detected version dir first, fall back to latest."""
    base = base_url.rstrip("/") + "/"
    links = _cdn_index_links(base)

    version = _resolve_version_dir(base_url, version_tag)

    if version:
        console.print(f"[cyan]Target version: {version}[/cyan]")
        version_dir = version + "/"
        if version_dir in links:
            target = urljoin(base, version_dir)
        else:
            # 지정한 버전이 없으면 최신 디렉토리로 폴백
            latest = _pick_latest_dir(links)
            if not latest:
                console.print("[red]No sample directories found.[/red]")
                return []
            target = urljoin(base, latest + "/")
            console.print(
                f"[yellow]Version {version} not found, falling back to {latest}[/yellow]"
            )
    else:
        # 버전 감지 자체가 안 된 경우 최신 디렉토리
        latest = _pick_latest_dir(links)
        if not latest:
            console.print("[red]No sample directories found.[/red]")
            return []
        target = urljoin(base, latest + "/")
        console.print(f"[cyan]Using latest directory: {latest}[/cyan]")

    sub_links = _cdn_index_links(target)
    files: list[RemoteFile] = []
    for sub in sub_links:
        if not _is_downloadable(sub):
            continue
        url = urljoin(target, sub)
        files.append(RemoteFile(url=url, filename=sub))
    return files


# ---------------------------------------------------------------------------
# Nexus REST API
# ---------------------------------------------------------------------------

def fetch_nexus_assets(base_url: str, repo: str) -> list[RemoteFile]:
    """Fetch all assets from a Nexus repository via REST API."""
    base = base_url.rstrip("/")
    endpoint = f"{base}/service/rest/v1/assets"
    params: dict[str, str] = {"repository": repo}
    files: list[RemoteFile] = []
    continuation_token = None

    while True:
        if continuation_token:
            params["continuationToken"] = continuation_token
        resp = requests.get(endpoint, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("items", []):
            download_url = item.get("downloadUrl", "")
            path = item.get("path", "")
            filename = path.rsplit("/", 1)[-1] if "/" in path else path
            if not filename:
                continue
            sha256 = None
            checksum = item.get("checksum", {})
            if isinstance(checksum, dict):
                sha256 = checksum.get("sha256")
            files.append(RemoteFile(url=download_url, filename=filename, sha256=sha256))

        continuation_token = data.get("continuationToken")
        if not continuation_token:
            break

    return files


# ---------------------------------------------------------------------------
# Generic HTML directory index
# ---------------------------------------------------------------------------

def fetch_generic_index(base_url: str) -> list[RemoteFile]:
    """Parse a plain HTML directory listing and extract downloadable links.

    1단: 파일이 직접 있으면 바로 수집
    2단: 디렉토리만 있으면 최신 디렉토리 하나에 들어가서 파일 수집
    """
    base = base_url.rstrip("/") + "/"
    links = _cdn_index_links(base)

    # 파일과 디렉토리 분리
    file_links = [l for l in links if l not in ("../", "./") and not l.endswith("/")]
    dir_links = [l for l in links if l not in ("../", "./") and l.endswith("/")]

    # 1단: 파일이 있으면 바로 수집
    if file_links:
        files: list[RemoteFile] = []
        for link in file_links:
            url = urljoin(base, link)
            filename = url.rstrip("/").rsplit("/", 1)[-1]
            if filename:
                files.append(RemoteFile(url=url, filename=filename))
        return files

    # 2단: 디렉토리만 있으면 최신 버전 디렉토리에 들어감
    if dir_links:
        latest = _pick_latest_dir(links)
        if latest:
            console.print(f"[cyan]Entering latest directory: {latest}[/cyan]")
            target = urljoin(base, latest + "/")
            sub_links = _cdn_index_links(target)
            files = []
            for link in sub_links:
                if link in ("../", "./") or link.endswith("/"):
                    continue
                url = urljoin(target, link)
                filename = url.rstrip("/").rsplit("/", 1)[-1]
                if filename:
                    files.append(RemoteFile(url=url, filename=filename))
            return files

    return []
