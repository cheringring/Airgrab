"""Verification logic: byte size, ZIP integrity, SHA256, random sample."""
from __future__ import annotations

import hashlib
import random
import zipfile
from pathlib import Path

import requests
from rich.console import Console
from rich.table import Table

from airgrab.config import CHUNK_SIZE, REQUEST_TIMEOUT
from airgrab.fetchers import RemoteFile

console = Console()


def check_byte_size(file: Path, url: str) -> bool:
    """Compare local file size with remote Content-Length (HEAD, GET fallback)."""
    remote_size = -1
    try:
        resp = requests.head(url, timeout=REQUEST_TIMEOUT, allow_redirects=True)
        remote_size = int(resp.headers.get("Content-Length", -1))
    except Exception:
        pass

    # HEAD가 실패하거나 Content-Length가 없으면 GET stream으로 재시도
    if remote_size < 0:
        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT, stream=True, allow_redirects=True)
            remote_size = int(resp.headers.get("Content-Length", -1))
            resp.close()
        except Exception:
            console.print(f"  [yellow]⚠ Could not get remote size for {file.name}[/yellow]")
            return True  # can't verify, treat as ok

    if remote_size < 0:
        return True
    local_size = file.stat().st_size
    ok = local_size == remote_size
    if not ok:
        console.print(
            f"  [red]✗ Size mismatch {file.name}: local={local_size} remote={remote_size}[/red]"
        )
    return ok


def check_zip_integrity(file: Path) -> bool:
    """Try to open and test the ZIP archive."""
    if not file.suffix.lower() == ".zip":
        return True
    try:
        with zipfile.ZipFile(file) as zf:
            bad = zf.testzip()
            if bad:
                console.print(f"  [red]✗ Corrupt entry in {file.name}: {bad}[/red]")
                return False
    except zipfile.BadZipFile:
        console.print(f"  [red]✗ Not a valid ZIP: {file.name}[/red]")
        return False
    return True


def check_sha256(file: Path, expected: str | None) -> bool:
    """Verify SHA256 hash (Nexus only)."""
    if not expected:
        return True
    h = hashlib.sha256()
    with open(file, "rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            h.update(chunk)
    digest = h.hexdigest()
    ok = digest == expected.lower()
    if not ok:
        console.print(
            f"  [red]✗ SHA256 mismatch {file.name}: {digest[:16]}… ≠ {expected[:16]}…[/red]"
        )
    return ok


def print_random_sample(file: Path) -> None:
    """Print a few internal file names from a random ZIP."""
    if not file.suffix.lower() == ".zip":
        return
    try:
        with zipfile.ZipFile(file) as zf:
            names = zf.namelist()
            sample = random.sample(names, min(5, len(names)))
            table = Table(title=f"Sample contents: {file.name}", show_lines=False)
            table.add_column("Path inside ZIP")
            for n in sample:
                table.add_row(n)
            console.print(table)
    except Exception:
        pass


def verify_files(
    files: list[RemoteFile],
    output_dir: Path,
    *,
    sample: bool = True,
) -> tuple[int, int]:
    """Run all checks on downloaded files. Returns (passed, failed)."""
    passed = failed = 0
    for rf in files:
        fp = output_dir / rf.filename
        if not fp.exists():
            console.print(f"  [red]✗ Missing: {rf.filename}[/red]")
            failed += 1
            continue

        ok = True
        ok &= check_byte_size(fp, rf.url)
        ok &= check_zip_integrity(fp)
        ok &= check_sha256(fp, rf.sha256)

        if ok:
            console.print(f"  [green]✓ {rf.filename}[/green]")
            passed += 1
        else:
            failed += 1

    # Random sample from one file
    if sample and files:
        pick = random.choice(files)
        fp = output_dir / pick.filename
        if fp.exists():
            print_random_sample(fp)

    return passed, failed
