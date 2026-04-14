"""CLI entry point using click."""
from __future__ import annotations

from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel

from airgrab import __version__
from airgrab.config import DEFAULT_OUTPUT
from airgrab.detector import UrlType, detect
from airgrab.downloader import download_files
from airgrab.fetchers import (
    RemoteFile,
    fetch_cdn_plugins,
    fetch_cdn_samples,
    fetch_generic_index,
    fetch_nexus_assets,
)
from airgrab.verify import verify_files

console = Console()


def _resolve_output(output: str | None, url_type: UrlType) -> Path:
    if output:
        return Path(output)
    mapping = {
        UrlType.CDN_PLUGINS: DEFAULT_OUTPUT["plugins"],
        UrlType.CDN_SAMPLES: DEFAULT_OUTPUT["samples"],
        UrlType.NEXUS: DEFAULT_OUTPUT["packages"],
        UrlType.GENERIC_HTTP: DEFAULT_OUTPUT["generic"],
        UrlType.SINGLE_FILE: DEFAULT_OUTPUT["generic"],
    }
    return mapping.get(url_type, DEFAULT_OUTPUT["generic"])


@click.command()
@click.argument("url")
@click.option("--output", "-o", default=None, help="Output directory (overrides config default).")
@click.option("--repo", default=None, help="Nexus repository name (required for Nexus URLs).")
@click.option("--version-tag", "-V", default=None, help="Version tag override (e.g. dss-14.4). Auto-detected if omitted.")
@click.option("--ext", "-e", default=None, help="File extension filter (e.g. zip, whl). Comma-separated for multiple. All if omitted.")
@click.option("--verify", "do_verify", is_flag=True, help="Verify after download.")
@click.option("--verify-only", "verify_only", is_flag=True, help="Verify existing files only (no download).")
@click.version_option(__version__)
def main(
    url: str,
    output: str | None,
    repo: str | None,
    version_tag: str | None,
    ext: str | None,
    do_verify: bool,
    verify_only: bool,
) -> None:
    """airgrab – download & verify assets from any URL.

    \b
    Examples:
      airgrab https://cdn.downloads.dataiku.com/public/dss-plugins/
      airgrab https://cdn.downloads.dataiku.com/public/dss-samples/ --verify
      airgrab http://192.168.221.60:8081 --repo shi-proxy -o D:\\packages
      airgrab https://some-server/files/
    """
    url_type = detect(url)
    out_dir = _resolve_output(output, url_type)

    console.print(
        Panel(
            f"[bold]URL:[/bold]  {url}\n"
            f"[bold]Type:[/bold] {url_type.name}\n"
            f"[bold]Output:[/bold] {out_dir}",
            title="airgrab",
            border_style="cyan",
        )
    )

    # --- Fetch file list ---
    console.print("\n[cyan]Fetching file list…[/cyan]")
    try:
        if url_type == UrlType.CDN_PLUGINS:
            files = fetch_cdn_plugins(url, version_tag=version_tag)
        elif url_type == UrlType.CDN_SAMPLES:
            files = fetch_cdn_samples(url, version_tag=version_tag)
        elif url_type == UrlType.NEXUS:
            if not repo:
                console.print("[red]--repo is required for Nexus URLs.[/red]")
                raise SystemExit(1)
            files = fetch_nexus_assets(url, repo)
        elif url_type == UrlType.SINGLE_FILE:
            # URL이 바로 파일을 가리키는 경우
            filename = url.rsplit("/", 1)[-1] or "download"
            files = [RemoteFile(url=url, filename=filename)]
        else:
            files = fetch_generic_index(url)
    except Exception as exc:
        console.print(f"[red]Failed to fetch file list: {exc}[/red]")
        raise SystemExit(1)

    if not files:
        console.print("[yellow]No files found.[/yellow]")
        return

    # --- Extension filter ---
    if ext:
        exts = {e.strip().lstrip(".").lower() for e in ext.split(",")}
        before = len(files)
        files = [f for f in files if any(f.filename.lower().endswith("." + e) for e in exts)]
        console.print(f"[dim]ext filter ({', '.join(exts)}): {before} → {len(files)} file(s)[/dim]")

    if not files:
        console.print("[yellow]No files matched the filter.[/yellow]")
        return

    console.print(f"[green]Found {len(files)} file(s).[/green]\n")

    # --- Download ---
    if not verify_only:
        console.print("[cyan]Downloading…[/cyan]")
        downloaded = download_files(files, out_dir)
        console.print(f"\n[green]Downloaded {len(downloaded)}/{len(files)} file(s).[/green]\n")
    else:
        downloaded = files

    # --- Verify ---
    if do_verify or verify_only:
        console.print("[cyan]Verifying…[/cyan]")
        passed, failed = verify_files(downloaded, out_dir)
        color = "green" if failed == 0 else "red"
        console.print(f"\n[{color}]Verify: {passed} passed, {failed} failed.[/{color}]")
