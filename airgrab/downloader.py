"""Download engine with skip, retry, backoff, and rich progress."""
from __future__ import annotations

import time
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from rich.console import Console
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from airgrab.config import (
    BACKOFF_FACTOR,
    CHUNK_SIZE,
    DOWNLOAD_DELAY,
    MAX_RETRIES,
    REQUEST_TIMEOUT,
)
from airgrab.fetchers import RemoteFile

console = Console()


def _make_session() -> requests.Session:
    """커넥션 풀 제한 + 자동 재시도가 적용된 Session."""
    s = requests.Session()
    adapter = HTTPAdapter(
        pool_connections=5,
        pool_maxsize=5,
        max_retries=0,  # 재시도는 우리가 직접 관리
    )
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    return s


def download_files(
    files: list[RemoteFile],
    output_dir: Path,
) -> list[RemoteFile]:
    """Download files with progress bar. Returns list of successfully saved RemoteFiles."""
    output_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[RemoteFile] = []
    session = _make_session()

    progress = Progress(
        TextColumn("[bold blue]{task.fields[filename]}"),
        BarColumn(),
        DownloadColumn(),
        TransferSpeedColumn(),
        TimeRemainingColumn(),
        console=console,
    )

    with progress:
        for rf in files:
            dest = output_dir / rf.filename

            # Skip existing
            if dest.exists() and dest.stat().st_size > 0:
                console.print(f"  [dim]skip (exists): {rf.filename}[/dim]")
                downloaded.append(rf)
                continue

            success = False
            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    resp = session.get(
                        rf.url, stream=True, timeout=REQUEST_TIMEOUT
                    )
                    resp.raise_for_status()
                    total = int(resp.headers.get("Content-Length", 0))
                    task = progress.add_task(
                        "download", filename=rf.filename, total=total or None
                    )
                    with open(dest, "wb") as f:
                        for chunk in resp.iter_content(CHUNK_SIZE):
                            f.write(chunk)
                            progress.advance(task, len(chunk))
                    success = True
                    break
                except Exception as exc:
                    wait = BACKOFF_FACTOR ** attempt
                    console.print(
                        f"  [yellow]retry {attempt}/{MAX_RETRIES} {rf.filename}: {exc}[/yellow]"
                    )
                    console.print(f"  [dim]waiting {wait:.0f}s before retry…[/dim]")
                    time.sleep(wait)
                    if dest.exists():
                        dest.unlink()

            if success:
                downloaded.append(rf)
            else:
                console.print(f"  [red]✗ Failed after {MAX_RETRIES} retries: {rf.filename}[/red]")

            # 성공이든 실패든 다음 파일 전에 딜레이
            time.sleep(DOWNLOAD_DELAY)

    session.close()
    return downloaded
