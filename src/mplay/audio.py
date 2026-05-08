from __future__ import annotations

import platform
import shutil
import subprocess

from .errors import DependencyError, MplayError


def run_text(cmd: list[str], timeout: int = 5) -> str:
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        raise MplayError(proc.stderr.strip() or proc.stdout.strip() or f"command failed: {cmd[0]}")
    return proc.stdout.strip()


def get_system_volume() -> int | None:
    if platform.system() != "Darwin" or shutil.which("osascript") is None:
        return None
    out = run_text(["osascript", "-e", "output volume of (get volume settings)"])
    try:
        return int(out)
    except ValueError:
        return None


def set_system_volume(percent: int) -> None:
    if platform.system() != "Darwin":
        raise DependencyError("System volume control is only supported on macOS.")
    run_text(["osascript", "-e", f"set volume output volume {max(0, min(100, percent))}"])


def list_output_devices() -> list[str]:
    if shutil.which("SwitchAudioSource") is None:
        return []
    out = run_text(["SwitchAudioSource", "-a", "-t", "output"])
    return [line.strip() for line in out.splitlines() if line.strip()]


def current_output_device() -> str | None:
    if shutil.which("SwitchAudioSource") is None:
        return None
    return run_text(["SwitchAudioSource", "-c", "-t", "output"])


def set_output_device(name: str) -> None:
    if shutil.which("SwitchAudioSource") is None:
        raise DependencyError(
            "SwitchAudioSource not found.",
            hint="brew install switchaudio-osx",
        )
    run_text(["SwitchAudioSource", "-s", name, "-t", "output"])

