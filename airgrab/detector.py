"""URL type detection – pattern hint + live probe."""
from __future__ import annotations

from enum import Enum, auto
from urllib.parse import urlparse

import requests
from rich.console import Console

from airgrab.config import REQUEST_TIMEOUT

console = Console()

# 프로브는 타입 판별용이라 짧은 타임아웃으로 충분
PROBE_TIMEOUT = 10


class UrlType(Enum):
    CDN_PLUGINS = auto()
    CDN_SAMPLES = auto()
    NEXUS = auto()
    GENERIC_HTTP = auto()
    SINGLE_FILE = auto()


# ---------------------------------------------------------------------------
# 1차: URL 패턴 힌트
# ---------------------------------------------------------------------------

def _hint_from_pattern(url: str) -> UrlType | None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()

    if "cdn.downloads.dataiku.com" in host:
        if "dss-plugins" in path:
            return UrlType.CDN_PLUGINS
        if "dss-samples" in path:
            return UrlType.CDN_SAMPLES

    if "/repository/" in path or ":8081" in url:
        return UrlType.NEXUS

    return None


# ---------------------------------------------------------------------------
# 2차: 실제 요청으로 확정
# ---------------------------------------------------------------------------

def _probe_nexus(url: str) -> bool:
    """Nexus REST API가 살아있는지 확인."""
    base = url.rstrip("/")
    try:
        resp = requests.get(
            f"{base}/service/rest/v1/status",
            timeout=PROBE_TIMEOUT,
        )
        return resp.status_code == 200
    except Exception:
        return False


def _probe_url(url: str) -> UrlType:
    """HEAD/GET 요청으로 URL 타입 확정."""
    try:
        resp = requests.head(url, timeout=PROBE_TIMEOUT, allow_redirects=True)
    except Exception:
        # HEAD 실패하면 GET으로 재시도
        try:
            resp = requests.get(url, timeout=PROBE_TIMEOUT, stream=True)
            resp.close()
        except Exception:
            return UrlType.GENERIC_HTTP

    ct = (resp.headers.get("Content-Type") or "").lower()

    # JSON 응답 → Nexus일 가능성 높음
    if "application/json" in ct:
        return UrlType.NEXUS

    # 바로 파일이 내려오는 경우 (zip, jar, tar, octet-stream 등)
    file_types = (
        "application/zip",
        "application/java-archive",
        "application/x-tar",
        "application/gzip",
        "application/octet-stream",
    )
    if any(ft in ct for ft in file_types):
        return UrlType.SINGLE_FILE

    # HTML → 디렉토리 인덱스
    if "text/html" in ct:
        return UrlType.GENERIC_HTTP

    return UrlType.GENERIC_HTTP


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect(url: str) -> UrlType:
    """URL 패턴 힌트 → 라이브 프로브 순으로 타입 결정."""
    # 1차: 패턴
    hint = _hint_from_pattern(url)
    if hint in (UrlType.CDN_PLUGINS, UrlType.CDN_SAMPLES):
        # CDN은 패턴만으로 충분
        console.print(f"[dim]detect: pattern → {hint.name}[/dim]")
        return hint

    # Nexus 힌트가 있으면 실제 API 확인
    if hint == UrlType.NEXUS:
        if _probe_nexus(url):
            console.print("[dim]detect: pattern+probe → NEXUS[/dim]")
            return UrlType.NEXUS

    # 2차: 라이브 프로브
    probed = _probe_url(url)

    # 프로브 결과가 NEXUS면 한 번 더 확인
    if probed == UrlType.NEXUS:
        if _probe_nexus(url):
            console.print("[dim]detect: probe → NEXUS[/dim]")
            return UrlType.NEXUS
        # JSON이지만 Nexus가 아닌 경우 → generic
        probed = UrlType.GENERIC_HTTP

    console.print(f"[dim]detect: probe → {probed.name}[/dim]")
    return probed
