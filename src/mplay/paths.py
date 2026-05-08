from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

APP_NAME = "mplay"


def home() -> Path:
    return Path.home()


def config_dir() -> Path:
    return Path(os.environ.get("MPLAY_CONFIG_DIR", home() / ".config" / APP_NAME)).expanduser()


def data_dir() -> Path:
    return Path(os.environ.get("MPLAY_DATA_DIR", home() / ".local" / "share" / APP_NAME)).expanduser()


def state_dir() -> Path:
    return Path(os.environ.get("MPLAY_STATE_DIR", home() / ".local" / "state" / APP_NAME)).expanduser()


def music_dir() -> Path:
    return Path(os.environ.get("MPLAY_MUSIC_DIR", home() / "Music" / APP_NAME)).expanduser()


def tracks_dir() -> Path:
    return music_dir() / "tracks"


def cache_dir() -> Path:
    return music_dir() / "cache"


def logs_dir() -> Path:
    return state_dir() / "logs"


def config_file() -> Path:
    return config_dir() / "config.toml"


def db_file() -> Path:
    return data_dir() / "mplay.db"


def daemon_socket() -> Path:
    return state_dir() / "mplayd.sock"


def daemon_pid_file() -> Path:
    return state_dir() / "mplayd.pid"


def mpv_socket() -> Path:
    return state_dir() / "mpv.sock"


def daemon_log_file() -> Path:
    return logs_dir() / "mplayd.log"


def mpv_log_file() -> Path:
    return logs_dir() / "mpv.log"


def downloads_log_file() -> Path:
    return logs_dir() / "downloads.log"


def ensure_app_dirs() -> None:
    for path in (
        config_dir(),
        data_dir(),
        state_dir(),
        logs_dir(),
        music_dir(),
        tracks_dir(),
        cache_dir(),
    ):
        path.mkdir(parents=True, exist_ok=True)


def normalize_target(target: str) -> str:
    """Resolve local paths before sending them to the detached daemon."""
    parsed = urlparse(target)
    if parsed.scheme and parsed.scheme not in ("file",):
        return target
    path = Path(target).expanduser()
    if path.exists():
        return str(path.resolve())
    return target
