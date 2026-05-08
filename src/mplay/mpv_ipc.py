from __future__ import annotations

import json
import socket
import time
from pathlib import Path
from typing import Any

from . import paths
from .errors import PlayerError


def mpv_command(*parts: Any) -> dict[str, Any]:
    return {"command": list(parts)}


class MpvIPC:
    def __init__(self, socket_path: Path | None = None, timeout: float = 2.0) -> None:
        self.socket_path = socket_path or paths.mpv_socket()
        self.timeout = timeout

    def available(self) -> bool:
        return self.socket_path.exists()

    def request(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.socket_path.exists():
            raise PlayerError(
                f"mpv socket not found at {self.socket_path}",
                hint="mplay daemon restart",
            )

        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(self.timeout)
                sock.connect(str(self.socket_path))
                sock.sendall(json.dumps(payload).encode("utf-8") + b"\n")
                raw = self._read_json_line(sock)
        except OSError as exc:
            raise PlayerError("mpv is not responding", hint="mplay daemon restart") from exc

        response = json.loads(raw)
        if response.get("error") not in (None, "success"):
            raise PlayerError(f"mpv command failed: {response.get('error')}")
        return response

    def command(self, *parts: Any) -> dict[str, Any]:
        return self.request(mpv_command(*parts))

    def loadfile(self, target: str, mode: str = "replace", options: dict[str, str] | None = None) -> None:
        command: list[Any] = ["loadfile", target, mode]
        if options:
            command.append(",".join(f"{key}={value}" for key, value in options.items()))
        self.request({"command": command})

    def set_property(self, name: str, value: Any) -> None:
        self.command("set_property", name, value)

    def get_property(self, name: str, default: Any = None) -> Any:
        try:
            return self.command("get_property", name).get("data", default)
        except PlayerError:
            return default

    def wait_until_available(self, timeout: float = 5.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.socket_path.exists():
                try:
                    self.get_property("idle-active")
                    return True
                except PlayerError:
                    time.sleep(0.1)
            else:
                time.sleep(0.1)
        return False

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
            raise PlayerError("mpv returned no response")
        return b"".join(chunks).split(b"\n", 1)[0].decode("utf-8")

