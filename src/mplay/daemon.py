from __future__ import annotations

import json
import logging
import os
import signal
import socket
import threading
from typing import Any

from . import paths
from .db import Database
from .downloader import download as download_url
from .downloader import search as search_ytdlp
from .errors import MplayError
from .logging_setup import setup_logging
from .models import DownloadJob
from .player import Player

LOG = logging.getLogger(__name__)


class MplayDaemon:
    def __init__(self) -> None:
        paths.ensure_app_dirs()
        self.db = Database()
        self.player = Player(self.db)
        self.shutdown_event = threading.Event()
        self.download_threads: dict[str, threading.Thread] = {}

    def run(self) -> int:
        self._write_pid()
        self._remove_socket()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            server.bind(str(paths.daemon_socket()))
            os.chmod(paths.daemon_socket(), 0o600)
            server.listen(20)
            server.settimeout(0.5)
            LOG.info("mplayd listening on %s", paths.daemon_socket())
            while not self.shutdown_event.is_set():
                try:
                    conn, _ = server.accept()
                except TimeoutError:
                    continue
                except OSError as exc:
                    LOG.exception("socket accept failed: %s", exc)
                    continue
                threading.Thread(target=self._handle_connection, args=(conn,), daemon=True).start()
        self.player.shutdown()
        self._cleanup()
        return 0

    def _handle_connection(self, conn: socket.socket) -> None:
        with conn:
            file = conn.makefile("rwb")
            for raw in file:
                try:
                    request = json.loads(raw.decode("utf-8"))
                    response = self.handle(request)
                except Exception as exc:  # noqa: BLE001 - daemon boundary should catch all.
                    LOG.exception("request failed")
                    if isinstance(exc, MplayError):
                        response = {"ok": False, "error": exc.user_message()}
                    else:
                        response = {"ok": False, "error": str(exc)}
                file.write(json.dumps(response).encode("utf-8") + b"\n")
                file.flush()

    def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        command = request.get("command")
        args = request.get("args") or {}
        if command == "ping":
            return {"ok": True, "pid": os.getpid()}
        if command == "status":
            return {"ok": True, "status": self.player.status().to_dict()}
        if command == "play":
            return {"ok": True, "status": self.player.play(args["target"], args.get("title"))}
        if command == "add":
            return {"ok": True, "item": self.player.add(args["target"], args.get("title"))}
        if command == "pause":
            return {"ok": True, "status": self.player.pause()}
        if command == "resume":
            return {"ok": True, "status": self.player.resume()}
        if command == "toggle":
            return {"ok": True, "status": self.player.toggle()}
        if command == "stop":
            return {"ok": True, "status": self.player.stop()}
        if command == "next":
            return {"ok": True, "status": self.player.next()}
        if command == "prev":
            return {"ok": True, "status": self.player.prev()}
        if command == "seek":
            return {"ok": True, "status": self.player.seek(float(args["seconds"]))}
        if command == "set_volume":
            return {"ok": True, "status": self.player.set_volume(float(args["percent"]))}
        if command == "mute":
            return {"ok": True, "status": self.player.mute()}
        if command == "get_queue":
            return {"ok": True, "queue": [item.to_dict() for item in self.player.queue]}
        if command == "clear_queue":
            return self.player.clear_queue()
        if command == "remove_queue_item":
            return self.player.remove_queue_item(str(args["id"]))
        if command == "move_queue_item":
            return self.player.move_queue_item(str(args["id"]), int(args["position"]))
        if command == "search":
            results = search_ytdlp(str(args["query"]), int(args.get("limit", 10)))
            return {"ok": True, "results": [result.to_dict() for result in results]}
        if command == "download":
            return self._start_download(str(args["url"]))
        if command == "download_status":
            return {"ok": True, "downloads": self.db.downloads()}
        if command == "library":
            return {"ok": True, "tracks": self.db.list_tracks()}
        if command == "like":
            return self.player.like_current(True)
        if command == "unlike":
            return self.player.like_current(False)
        if command == "history":
            return {"ok": True, "history": self.db.history()}
        if command == "shutdown":
            self.shutdown_event.set()
            return {"ok": True}
        return {"ok": False, "error": f"unknown command: {command}"}

    def _start_download(self, url: str) -> dict[str, Any]:
        job = self.db.create_download(DownloadJob(url=url, status="running"))

        def worker() -> None:
            try:
                output = download_url(
                    url,
                    paths.tracks_dir(),
                    progress=lambda pct, out: self.db.update_download(
                        job.id, progress=pct, output_path=out
                    ),
                )
                self.db.update_download(job.id, status="done", progress=100.0, output_path=str(output))
            except Exception as exc:  # noqa: BLE001 - persisted job error for UI.
                LOG.exception("download failed")
                self.db.update_download(job.id, status="error", error=str(exc))

        thread = threading.Thread(target=worker, daemon=True, name=f"download-{job.id}")
        self.download_threads[job.id] = thread
        thread.start()
        return {"ok": True, "download": job.to_dict()}

    def _write_pid(self) -> None:
        paths.daemon_pid_file().write_text(str(os.getpid()), encoding="utf-8")

    @staticmethod
    def _remove_socket() -> None:
        try:
            paths.daemon_socket().unlink(missing_ok=True)
        except OSError:
            pass

    def _cleanup(self) -> None:
        self._remove_socket()
        try:
            paths.daemon_pid_file().unlink(missing_ok=True)
        except OSError:
            pass
        self.db.close()


def _install_signal_handlers(daemon: MplayDaemon) -> None:
    def handle_signal(signum: int, _frame: object) -> None:
        LOG.info("received signal %s", signum)
        daemon.shutdown_event.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)


def main() -> None:
    setup_logging(daemon=True)
    daemon = MplayDaemon()
    _install_signal_handlers(daemon)
    raise SystemExit(daemon.run())


if __name__ == "__main__":
    main()

