from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import paths

DEFAULT_CONFIG = """[player]
volume = 70
ytdl_format = "bestaudio/best"
keep_playing_on_tui_exit = true

[downloads]
directory = "~/Music/mplay/tracks"
audio_format = "m4a"
embed_metadata = true
embed_thumbnail = true

[tui]
theme = "minimal"
refresh_interval_ms = 1000

[ytdlp]
cookies_from_browser = ""
extra_args = []
"""


@dataclass(frozen=True)
class PlayerConfig:
    volume: int = 70
    ytdl_format: str = "bestaudio/best"
    keep_playing_on_tui_exit: bool = True


@dataclass(frozen=True)
class DownloadsConfig:
    directory: Path = field(default_factory=paths.tracks_dir)
    audio_format: str = "m4a"
    embed_metadata: bool = True
    embed_thumbnail: bool = True


@dataclass(frozen=True)
class TuiConfig:
    theme: str = "minimal"
    refresh_interval_ms: int = 1000


@dataclass(frozen=True)
class YtDlpConfig:
    cookies_from_browser: str = ""
    extra_args: tuple[str, ...] = ()


@dataclass(frozen=True)
class Config:
    player: PlayerConfig = field(default_factory=PlayerConfig)
    downloads: DownloadsConfig = field(default_factory=DownloadsConfig)
    tui: TuiConfig = field(default_factory=TuiConfig)
    ytdlp: YtDlpConfig = field(default_factory=YtDlpConfig)


def ensure_default_config() -> Path:
    paths.ensure_app_dirs()
    cfg = paths.config_file()
    if not cfg.exists():
        cfg.write_text(DEFAULT_CONFIG, encoding="utf-8")
    return cfg


def load_config() -> Config:
    cfg_path = ensure_default_config()
    raw = tomllib.loads(cfg_path.read_text(encoding="utf-8"))

    player_raw = raw.get("player", {})
    downloads_raw = raw.get("downloads", {})
    tui_raw = raw.get("tui", {})
    ytdlp_raw = raw.get("ytdlp", {})

    download_dir = Path(downloads_raw.get("directory", str(paths.tracks_dir()))).expanduser()

    return Config(
        player=PlayerConfig(
            volume=int(player_raw.get("volume", 70)),
            ytdl_format=str(player_raw.get("ytdl_format", "bestaudio/best")),
            keep_playing_on_tui_exit=bool(player_raw.get("keep_playing_on_tui_exit", True)),
        ),
        downloads=DownloadsConfig(
            directory=download_dir,
            audio_format=str(downloads_raw.get("audio_format", "m4a")),
            embed_metadata=bool(downloads_raw.get("embed_metadata", True)),
            embed_thumbnail=bool(downloads_raw.get("embed_thumbnail", True)),
        ),
        tui=TuiConfig(
            theme=str(tui_raw.get("theme", "minimal")),
            refresh_interval_ms=int(tui_raw.get("refresh_interval_ms", 1000)),
        ),
        ytdlp=YtDlpConfig(
            cookies_from_browser=str(ytdlp_raw.get("cookies_from_browser", "")),
            extra_args=tuple(str(arg) for arg in ytdlp_raw.get("extra_args", [])),
        ),
    )

