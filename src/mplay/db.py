from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

from . import paths
from .models import DownloadJob, QueueItem, Track, new_id, now_iso

SCHEMA_VERSION = 1


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or paths.db_file()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        self.migrate()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def migrate(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_version (
                  version INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                  key TEXT PRIMARY KEY,
                  value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tracks (
                  id TEXT PRIMARY KEY,
                  title TEXT,
                  artist TEXT,
                  uploader TEXT,
                  source TEXT,
                  source_id TEXT,
                  source_url TEXT,
                  webpage_url TEXT,
                  local_path TEXT,
                  thumbnail_path TEXT,
                  duration INTEGER,
                  liked INTEGER DEFAULT 0,
                  play_count INTEGER DEFAULT 0,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL,
                  last_played_at TEXT
                );
                CREATE TABLE IF NOT EXISTS queue (
                  id TEXT PRIMARY KEY,
                  position INTEGER NOT NULL,
                  track_id TEXT,
                  url TEXT,
                  title TEXT,
                  status TEXT NOT NULL,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS history (
                  id TEXT PRIMARY KEY,
                  track_id TEXT,
                  url TEXT,
                  title TEXT,
                  played_at TEXT NOT NULL,
                  duration_played INTEGER
                );
                CREATE TABLE IF NOT EXISTS downloads (
                  id TEXT PRIMARY KEY,
                  url TEXT NOT NULL,
                  title TEXT,
                  status TEXT NOT NULL,
                  progress REAL DEFAULT 0,
                  output_path TEXT,
                  error TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS playlists (
                  id TEXT PRIMARY KEY,
                  name TEXT NOT NULL,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS playlist_tracks (
                  playlist_id TEXT NOT NULL,
                  track_id TEXT NOT NULL,
                  position INTEGER NOT NULL,
                  PRIMARY KEY (playlist_id, track_id)
                );
                """
            )
            row = self._conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
            if row is None:
                self._conn.execute("INSERT INTO schema_version(version) VALUES (?)", (SCHEMA_VERSION,))
            elif int(row["version"]) < SCHEMA_VERSION:
                self._conn.execute("UPDATE schema_version SET version = ?", (SCHEMA_VERSION,))
            self._conn.commit()

    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, tuple(params))
            self._conn.commit()
            return cur

    def setting(self, key: str, default: str | None = None) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def upsert_track(self, track: Track) -> Track:
        track.updated_at = now_iso()
        self.execute(
            """
            INSERT INTO tracks (
              id, title, artist, uploader, source, source_id, source_url, webpage_url,
              local_path, thumbnail_path, duration, liked, play_count, created_at,
              updated_at, last_played_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
              title=excluded.title, artist=excluded.artist, uploader=excluded.uploader,
              source=excluded.source, source_id=excluded.source_id,
              source_url=excluded.source_url, webpage_url=excluded.webpage_url,
              local_path=excluded.local_path, thumbnail_path=excluded.thumbnail_path,
              duration=excluded.duration, liked=excluded.liked,
              play_count=excluded.play_count, updated_at=excluded.updated_at,
              last_played_at=excluded.last_played_at
            """,
            (
                track.id,
                track.title,
                track.artist,
                track.uploader,
                track.source,
                track.source_id,
                track.source_url,
                track.webpage_url,
                track.local_path,
                track.thumbnail_path,
                track.duration,
                int(track.liked),
                track.play_count,
                track.created_at,
                track.updated_at,
                track.last_played_at,
            ),
        )
        return track

    def get_track(self, track_id: str) -> Track | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM tracks WHERE id = ?", (track_id,)).fetchone()
        return self._track_from_row(row) if row else None

    def find_track_by_url(self, url: str) -> Track | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM tracks WHERE source_url = ? OR webpage_url = ? OR local_path = ? LIMIT 1",
                (url, url, url),
            ).fetchone()
        return self._track_from_row(row) if row else None

    def list_tracks(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tracks ORDER BY coalesce(last_played_at, created_at) DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def like_track(self, track_id: str, liked: bool = True) -> None:
        self.execute(
            "UPDATE tracks SET liked = ?, updated_at = ? WHERE id = ?",
            (int(liked), now_iso(), track_id),
        )

    def add_history(
        self, *, track_id: str | None, url: str | None, title: str | None, duration_played: int = 0
    ) -> None:
        self.execute(
            "INSERT INTO history(id, track_id, url, title, played_at, duration_played) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (new_id("hist"), track_id, url, title, now_iso(), duration_played),
        )
        if track_id:
            self.execute(
                "UPDATE tracks SET play_count = play_count + 1, last_played_at = ?, updated_at = ? "
                "WHERE id = ?",
                (now_iso(), now_iso(), track_id),
            )

    def history(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM history ORDER BY played_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def replace_queue(self, items: list[QueueItem]) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM queue")
            for idx, item in enumerate(items):
                item.position = idx
                self._conn.execute(
                    "INSERT INTO queue(id, position, track_id, url, title, status, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        item.id,
                        item.position,
                        item.track_id,
                        item.url,
                        item.title,
                        item.status,
                        item.created_at,
                    ),
                )
            self._conn.commit()

    def load_queue(self) -> list[QueueItem]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM queue ORDER BY position ASC").fetchall()
        return [QueueItem(**dict(row)) for row in rows]

    def clear_queue(self) -> None:
        self.execute("DELETE FROM queue")

    def create_download(self, job: DownloadJob) -> DownloadJob:
        self.execute(
            "INSERT INTO downloads(id, url, title, status, progress, output_path, error, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                job.id,
                job.url,
                job.title,
                job.status,
                job.progress,
                job.output_path,
                job.error,
                job.created_at,
                job.updated_at,
            ),
        )
        return job

    def update_download(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = now_iso()
        assignments = ", ".join(f"{key} = ?" for key in fields)
        params = list(fields.values()) + [job_id]
        self.execute(f"UPDATE downloads SET {assignments} WHERE id = ?", params)

    def downloads(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM downloads ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _track_from_row(row: sqlite3.Row) -> Track:
        data = dict(row)
        data["liked"] = bool(data.get("liked"))
        return Track(**data)

