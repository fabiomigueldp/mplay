from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


class PlaybackState(StrEnum):
    IDLE = "idle"
    PLAYING = "playing"
    PAUSED = "paused"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass(slots=True)
class Track:
    id: str = field(default_factory=lambda: new_id("trk"))
    title: str | None = None
    artist: str | None = None
    uploader: str | None = None
    source: str | None = None
    source_id: str | None = None
    source_url: str | None = None
    webpage_url: str | None = None
    local_path: str | None = None
    thumbnail_path: str | None = None
    duration: int | None = None
    liked: bool = False
    play_count: int = 0
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    last_played_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["liked"] = int(self.liked)
        return data


@dataclass(slots=True)
class QueueItem:
    id: str = field(default_factory=lambda: new_id("q"))
    position: int = 0
    track_id: str | None = None
    url: str | None = None
    title: str | None = None
    status: str = "queued"
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class SearchResult:
    title: str
    webpage_url: str
    id: str | None = None
    uploader: str | None = None
    duration: int | None = None
    thumbnail: str | None = None
    source: str = "yt-dlp"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class DownloadJob:
    id: str = field(default_factory=lambda: new_id("dl"))
    url: str = ""
    title: str | None = None
    status: str = "queued"
    progress: float = 0.0
    output_path: str | None = None
    error: str | None = None
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PlayerStatus:
    state: PlaybackState = PlaybackState.IDLE
    title: str | None = None
    url: str | None = None
    path: str | None = None
    position: float = 0.0
    duration: float = 0.0
    volume: float = 70.0
    muted: bool = False
    daemon_pid: int | None = None
    queue: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["state"] = str(self.state)
        return data

