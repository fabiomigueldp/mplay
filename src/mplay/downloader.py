from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from .config import Config, load_config
from .errors import DependencyError, DownloadError
from .models import SearchResult

LOG = logging.getLogger(__name__)


def ensure_ytdlp() -> None:
    if shutil.which("yt-dlp") is None:
        raise DependencyError("yt-dlp not found.", hint="python3 install_macos.py")


def _base_args(config: Config) -> list[str]:
    args: list[str] = []
    if config.ytdlp.cookies_from_browser:
        args.extend(["--cookies-from-browser", config.ytdlp.cookies_from_browser])
    args.extend(config.ytdlp.extra_args)
    return args


def get_info(url_or_query: str, timeout: int = 30, config: Config | None = None) -> dict:
    ensure_ytdlp()
    cfg = config or load_config()
    cmd = ["yt-dlp", "--dump-single-json", "--no-playlist", *_base_args(cfg), url_or_query]
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        raise DownloadError(
            f"yt-dlp failed to read metadata: {proc.stderr.strip() or proc.stdout.strip()}",
            hint="brew upgrade yt-dlp",
        )
    return json.loads(proc.stdout)


def search(query: str, limit: int = 10, timeout: int = 45, config: Config | None = None) -> list[SearchResult]:
    ensure_ytdlp()
    cfg = config or load_config()
    cmd = [
        "yt-dlp",
        "--dump-single-json",
        "--flat-playlist",
        f"ytsearch{limit}:{query}",
        *_base_args(cfg),
    ]
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        raise DownloadError(
            f"yt-dlp search failed: {proc.stderr.strip() or proc.stdout.strip()}",
            hint="brew upgrade yt-dlp",
        )
    data = json.loads(proc.stdout)
    entries = data.get("entries") or []
    results: list[SearchResult] = []
    for entry in entries:
        url = entry.get("webpage_url") or entry.get("url") or ""
        if url and not url.startswith("http") and entry.get("id"):
            url = f"https://www.youtube.com/watch?v={entry['id']}"
        results.append(
            SearchResult(
                title=entry.get("title") or "Untitled",
                webpage_url=url,
                id=entry.get("id"),
                uploader=entry.get("uploader") or entry.get("channel"),
                duration=entry.get("duration"),
                thumbnail=entry.get("thumbnail"),
            )
        )
    return results


def safe_filename_template() -> str:
    return "%(title).180B [%(id)s].%(ext)s"


def download(
    url: str,
    target_dir: Path,
    *,
    progress: Callable[[float, str | None], None] | None = None,
    config: Config | None = None,
) -> Path:
    ensure_ytdlp()
    cfg = config or load_config()
    target_dir.mkdir(parents=True, exist_ok=True)
    output = target_dir / safe_filename_template()
    cmd = [
        "yt-dlp",
        "--no-playlist",
        "--newline",
        "-f",
        "bestaudio/best",
        "-o",
        str(output),
        "--extract-audio",
        "--audio-format",
        cfg.downloads.audio_format,
        *_base_args(cfg),
    ]
    if cfg.downloads.embed_metadata:
        cmd.append("--embed-metadata")
    if cfg.downloads.embed_thumbnail:
        cmd.append("--embed-thumbnail")
    cmd.append(url)

    proc = subprocess.Popen(
        cmd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=str(target_dir),
    )
    final_path: Path | None = None
    percent_re = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")
    dest_re = re.compile(r"\[ExtractAudio\] Destination: (.+)$")

    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if match := percent_re.search(line):
            if progress:
                progress(float(match.group(1)), None)
        if match := dest_re.search(line):
            final_path = Path(match.group(1)).expanduser()
            if progress:
                progress(100.0, str(final_path))
    code = proc.wait()
    if code != 0:
        raise DownloadError("yt-dlp download failed.", hint="brew upgrade yt-dlp")

    if final_path and final_path.exists():
        return final_path
    files = sorted(target_dir.glob("*"), key=lambda item: item.stat().st_mtime, reverse=True)
    if files:
        return files[0]
    raise DownloadError("download completed but no output file was found")

