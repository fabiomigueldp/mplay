from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from . import paths
from .config import Config, load_config
from .db import Database
from .errors import DependencyError, PlayerError
from .models import PlaybackState, PlayerStatus, QueueItem, Track
from .mpv_ipc import MpvIPC

LOG = logging.getLogger(__name__)


class Player:
    def __init__(self, db: Database | None = None, config: Config | None = None) -> None:
        paths.ensure_app_dirs()
        self.db = db or Database()
        self.config = config or load_config()
        self.ipc = MpvIPC()
        self.process: subprocess.Popen[bytes] | None = None
        self.queue: list[QueueItem] = self.db.load_queue()
        self.current: QueueItem | None = None

    def ensure_mpv(self) -> None:
        if shutil.which("mpv") is None:
            raise DependencyError("mpv not found.", hint="python3 install_macos.py")
        if self.process and self.process.poll() is None and self.ipc.available():
            return
        if self.ipc.available():
            try:
                self.ipc.get_property("idle-active")
                return
            except PlayerError:
                self._remove_stale_mpv_socket()
        self._start_mpv()

    def _start_mpv(self) -> None:
        self._remove_stale_mpv_socket()
        env = os.environ.copy()
        cmd = [
            "mpv",
            "--idle=yes",
            "--no-video",
            "--force-window=no",
            "--terminal=no",
            f"--input-ipc-server={paths.mpv_socket()}",
            "--msg-level=all=no",
            f"--log-file={paths.mpv_log_file()}",
            f"--ytdl-format={self.config.player.ytdl_format}",
        ]
        if self.config.ytdlp.cookies_from_browser:
            cmd.append(f"--ytdl-raw-options=cookies-from-browser={self.config.ytdlp.cookies_from_browser}")

        LOG.info("starting mpv")
        self.process = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
        )
        if not self.ipc.wait_until_available(timeout=6.0):
            raise PlayerError("mpv started but IPC socket did not become ready", hint="mplay doctor")
        self.ipc.set_property("volume", self.config.player.volume)

    def shutdown(self) -> None:
        try:
            if self.ipc.available():
                self.ipc.command("quit")
        except PlayerError:
            pass
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self._remove_stale_mpv_socket()

    def play(self, target: str, title: str | None = None) -> dict[str, Any]:
        self.ensure_mpv()
        track = self._track_for_target(target, title)
        item = QueueItem(track_id=track.id, url=target, title=track.title or title or target, status="playing")
        self.current = item
        self.ipc.loadfile(target, "replace")
        self.db.add_history(track_id=track.id, url=target, title=item.title)
        return self.status().to_dict()

    def add(self, target: str, title: str | None = None) -> dict[str, Any]:
        track = self._track_for_target(target, title)
        item = QueueItem(
            position=len(self.queue),
            track_id=track.id,
            url=target,
            title=track.title or title or target,
            status="queued",
        )
        self.queue.append(item)
        self._persist_queue()
        return item.to_dict()

    def next(self) -> dict[str, Any]:
        if not self.queue:
            self.stop()
            return self.status().to_dict()
        item = self.queue.pop(0)
        self._persist_queue()
        return self.play(item.url or item.track_id or "", item.title)

    def prev(self) -> dict[str, Any]:
        history = self.db.history(limit=2)
        if len(history) < 2:
            return self.status().to_dict()
        previous = history[1]
        return self.play(previous.get("url") or "", previous.get("title"))

    def pause(self) -> dict[str, Any]:
        self.ensure_mpv()
        self.ipc.set_property("pause", True)
        return self.status().to_dict()

    def resume(self) -> dict[str, Any]:
        self.ensure_mpv()
        self.ipc.set_property("pause", False)
        return self.status().to_dict()

    def toggle(self) -> dict[str, Any]:
        self.ensure_mpv()
        self.ipc.command("cycle", "pause")
        return self.status().to_dict()

    def stop(self) -> dict[str, Any]:
        self.ensure_mpv()
        self.ipc.command("stop")
        self.current = None
        return self.status().to_dict()

    def seek(self, seconds: float) -> dict[str, Any]:
        self.ensure_mpv()
        self.ipc.command("seek", seconds, "relative")
        return self.status().to_dict()

    def set_volume(self, percent: float) -> dict[str, Any]:
        self.ensure_mpv()
        self.ipc.set_property("volume", max(0, min(100, percent)))
        return self.status().to_dict()

    def mute(self) -> dict[str, Any]:
        self.ensure_mpv()
        self.ipc.command("cycle", "mute")
        return self.status().to_dict()

    def clear_queue(self) -> dict[str, Any]:
        self.queue.clear()
        self.db.clear_queue()
        return {"ok": True}

    def remove_queue_item(self, item_id: str) -> dict[str, Any]:
        self.queue = [item for item in self.queue if item.id != item_id]
        self._persist_queue()
        return {"ok": True, "queue": [item.to_dict() for item in self.queue]}

    def move_queue_item(self, item_id: str, position: int) -> dict[str, Any]:
        matches = [item for item in self.queue if item.id == item_id]
        if not matches:
            return {"ok": False, "error": "queue item not found"}
        item = matches[0]
        self.queue.remove(item)
        self.queue.insert(max(0, min(position, len(self.queue))), item)
        self._persist_queue()
        return {"ok": True, "queue": [item.to_dict() for item in self.queue]}

    def like_current(self, liked: bool = True) -> dict[str, Any]:
        if self.current and self.current.track_id:
            self.db.like_track(self.current.track_id, liked)
            return {"ok": True, "liked": liked}
        return {"ok": False, "error": "nothing is playing"}

    def status(self) -> PlayerStatus:
        daemon_pid = os.getpid()
        if not self.ipc.available():
            return PlayerStatus(
                state=PlaybackState.IDLE,
                volume=float(self.config.player.volume),
                daemon_pid=daemon_pid,
                queue=[item.to_dict() for item in self.queue],
            )

        try:
            pause = bool(self.ipc.get_property("pause", False))
            idle = bool(self.ipc.get_property("idle-active", True))
            state = PlaybackState.IDLE if idle else PlaybackState.PAUSED if pause else PlaybackState.PLAYING
            title = self.ipc.get_property("media-title") or (self.current.title if self.current else None)
            return PlayerStatus(
                state=state,
                title=title,
                url=self.current.url if self.current else None,
                path=self.ipc.get_property("path"),
                position=float(self.ipc.get_property("playback-time", 0.0) or 0.0),
                duration=float(self.ipc.get_property("duration", 0.0) or 0.0),
                volume=float(self.ipc.get_property("volume", self.config.player.volume) or 0.0),
                muted=bool(self.ipc.get_property("mute", False)),
                daemon_pid=daemon_pid,
                queue=[item.to_dict() for item in self.queue],
            )
        except PlayerError as exc:
            return PlayerStatus(
                state=PlaybackState.ERROR,
                daemon_pid=daemon_pid,
                queue=[item.to_dict() for item in self.queue],
                error=str(exc),
            )

    def _track_for_target(self, target: str, title: str | None = None) -> Track:
        existing = self.db.find_track_by_url(target)
        if existing:
            return existing
        path = Path(target).expanduser()
        is_local = path.exists()
        track = Track(
            title=title or (path.name if is_local else target),
            source="local" if is_local else "remote",
            source_url=None if is_local else target,
            webpage_url=None if is_local else target,
            local_path=str(path) if is_local else None,
        )
        return self.db.upsert_track(track)

    def _persist_queue(self) -> None:
        for idx, item in enumerate(self.queue):
            item.position = idx
        self.db.replace_queue(self.queue)

    @staticmethod
    def _remove_stale_mpv_socket() -> None:
        try:
            paths.mpv_socket().unlink(missing_ok=True)
        except OSError:
            time.sleep(0.1)

