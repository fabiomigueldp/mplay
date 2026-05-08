from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import paths
from .errors import DaemonConnectionError


class DaemonClient:
    def __init__(self, socket_path: Path | None = None, timeout: float = 3.0) -> None:
        paths.ensure_app_dirs()
        self.socket_path = socket_path or paths.daemon_socket()
        self.timeout = timeout

    def request(
        self, command: str, args: dict[str, Any] | None = None, *, auto_start: bool = True
    ) -> dict[str, Any]:
        if auto_start:
            self.ensure_running()
        payload = {"command": command, "args": args or {}}
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(self.timeout)
                sock.connect(str(self.socket_path))
                sock.sendall(json.dumps(payload).encode("utf-8") + b"\n")
                raw = self._read_json_line(sock)
        except OSError as exc:
            raise DaemonConnectionError(
                "Daemon is not responding.", hint="mplay daemon restart"
            ) from exc
        response = json.loads(raw)
        if not response.get("ok", False):
            raise DaemonConnectionError(str(response.get("error", "daemon command failed")))
        return response

    def ensure_running(self) -> None:
        if self.is_running():
            return
        self._cleanup_stale()
        self.start_detached()
        deadline = time.monotonic() + 8.0
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            try:
                if self.is_running():
                    return
            except Exception as exc:  # noqa: BLE001 - keep polling startup.
                last_error = exc
            time.sleep(0.15)
        detail = f" Last error: {last_error}" if last_error else ""
        raise DaemonConnectionError(
            f"Failed to start daemon.{detail}",
            hint="mplay doctor",
        )

    def is_running(self) -> bool:
        if not self.socket_path.exists():
            return False
        try:
            self.request("ping", auto_start=False)
            return True
        except DaemonConnectionError:
            return False

    def start_detached(self) -> None:
        kwargs: dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "cwd": str(Path.home()),
        }
        if os.name == "posix":
            kwargs["start_new_session"] = True
        subprocess.Popen([sys.executable, "-m", "mplay.daemon"], **kwargs)

    def stop(self) -> bool:
        try:
            self.request("shutdown", auto_start=False)
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if not self.socket_path.exists() or not self.is_running():
                    return True
                time.sleep(0.15)
        except DaemonConnectionError:
            pass
        return not self.is_pid_alive()

    def is_pid_alive(self) -> bool:
        try:
            pid = int(paths.daemon_pid_file().read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return False
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    def _cleanup_stale(self) -> None:
        if not self.is_pid_alive():
            try:
                paths.daemon_pid_file().unlink(missing_ok=True)
                paths.daemon_socket().unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def _read_json_line(sock: socket.socket) -> str:
        chunks: list[bytes] = []
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\n" in chunk:
                break
        if not chunks:
            raise DaemonConnectionError("daemon returned no response")
        return b"".join(chunks).split(b"\n", 1)[0].decode("utf-8")

