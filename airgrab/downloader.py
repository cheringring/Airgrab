"""Download engine with skip, retry, and rich progress."""
from __future__ import annotations

from pathlib import Path

import requests
from rich.console import Console
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from airgrab.config import CHUNK_SIZE, MAX_RETRIES, REQUEST_TIMEOUT
from airgrab.fetchers import RemoteFile

console = Console()


def download_files(
    files: list[RemoteFile],
    output_dir: Path,
) -> list[RemoteFile]:
    """Download files with progress bar. Returns list of successfully saved RemoteFiles."""
    output_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[RemoteFile] = []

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
                    resp = requests.get(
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
                    console.print(
                        f"  [yellow]retry {attempt}/{MAX_RETRIES} {rf.filename}: {exc}[/yellow]"
                    )
                    if dest.exists():
                        dest.unlink()

            if success:
                downloaded.append(rf)
            else:
                console.print(f"  [red]✗ Failed after {MAX_RETRIES} retries: {rf.filename}[/red]")

    return downloaded
