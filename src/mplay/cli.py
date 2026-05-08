from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

from . import __version__, paths
from .audio import current_output_device, get_system_volume
from .daemon_client import DaemonClient
from .errors import MplayError

console = Console()
app = typer.Typer(
    invoke_without_command=True,
    no_args_is_help=False,
    help="macOS-first SSH music player.",
)
daemon_app = typer.Typer(help="Manage the mplay daemon.")
app.add_typer(daemon_app, name="daemon")


def _client() -> DaemonClient:
    return DaemonClient()


def _print_status(status: dict[str, Any]) -> None:
    table = Table(show_header=False, box=None)
    table.add_column("key", style="dim")
    table.add_column("value")
    for key in ("state", "title", "path", "position", "duration", "volume", "muted", "daemon_pid"):
        table.add_row(key, str(status.get(key, "")))
    console.print(table)


def _run(command: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        return _client().request(command, args)
    except MplayError as exc:
        console.print(f"[red]{exc.user_message()}[/red]")
        raise typer.Exit(1) from exc


@app.callback()
def callback(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", help="Show version and exit."),
) -> None:
    if version:
        console.print(__version__)
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        from .tui import run

        run()
        raise typer.Exit()


@app.command()
def tui() -> None:
    """Open the Textual TUI."""
    from .tui import run

    run()


@app.command()
def play(target: str = typer.Argument(..., metavar="URL_OR_PATH")) -> None:
    """Play a URL or local audio path immediately."""
    _print_status(_run("play", {"target": paths.normalize_target(target)})["status"])


@app.command()
def add(target: str = typer.Argument(..., metavar="URL_OR_PATH")) -> None:
    """Add a URL or local path to the queue."""
    item = _run("add", {"target": paths.normalize_target(target)})["item"]
    console.print(f"Added: {item.get('title') or item.get('url')}")


@app.command()
def pause() -> None:
    _print_status(_run("pause")["status"])


@app.command()
def resume() -> None:
    _print_status(_run("resume")["status"])


@app.command()
def toggle() -> None:
    _print_status(_run("toggle")["status"])


@app.command()
def stop() -> None:
    _print_status(_run("stop")["status"])


@app.command("next")
def next_track() -> None:
    _print_status(_run("next")["status"])


@app.command("prev")
def previous_track() -> None:
    _print_status(_run("prev")["status"])


@app.command()
def seek(seconds: float = typer.Argument(..., metavar="SECONDS")) -> None:
    _print_status(_run("seek", {"seconds": seconds})["status"])


@app.command("vol")
def volume(percent: float = typer.Argument(..., metavar="PERCENT")) -> None:
    _print_status(_run("set_volume", {"percent": percent})["status"])


@app.command()
def mute() -> None:
    _print_status(_run("mute")["status"])


@app.command()
def status() -> None:
    _print_status(_run("status")["status"])


@app.command("queue")
def queue_cmd() -> None:
    queue = _run("get_queue")["queue"]
    table = Table("Pos", "Title", "Status")
    for idx, item in enumerate(queue, start=1):
        table.add_row(str(idx), item.get("title") or item.get("url") or "", item.get("status", ""))
    console.print(table)


@app.command()
def clear() -> None:
    _run("clear_queue")
    console.print("Queue cleared.")


@app.command()
def download(target: str = typer.Argument(..., metavar="URL_OR_PATH")) -> None:
    job = _run("download", {"url": paths.normalize_target(target)})["download"]
    console.print(f"Download started: {job['id']}")


@app.command()
def search(query: list[str] = typer.Argument(..., metavar="QUERY")) -> None:
    response = _run("search", {"query": " ".join(query), "limit": 10})
    table = Table("#", "Title", "Uploader", "URL")
    for idx, result in enumerate(response["results"], start=1):
        table.add_row(str(idx), result.get("title", ""), result.get("uploader") or "", result.get("webpage_url", ""))
    console.print(table)


@app.command()
def library() -> None:
    tracks = _run("library")["tracks"]
    table = Table("Title", "Uploader", "Plays", "Liked")
    for track in tracks:
        table.add_row(
            track.get("title") or track.get("local_path") or track.get("source_url") or "",
            track.get("uploader") or "",
            str(track.get("play_count") or 0),
            "yes" if track.get("liked") else "",
        )
    console.print(table)


@app.command()
def doctor() -> None:
    """Run a local health check."""
    checks: list[tuple[str, str, str]] = []

    def add_check(name: str, ok: bool, detail: str) -> None:
        checks.append((name, "OK" if ok else "WARN", detail))

    add_check("macOS", platform.system() == "Darwin", platform.platform())
    add_check("Python", sys.version_info >= (3, 11), sys.version.split()[0])
    for dep in ("mpv", "yt-dlp"):
        path = shutil.which(dep)
        version = ""
        if path:
            try:
                proc = subprocess.run([dep, "--version"], text=True, capture_output=True, timeout=5)
                version = (proc.stdout or proc.stderr).splitlines()[0]
            except Exception as exc:  # noqa: BLE001
                version = str(exc)
        add_check(dep, bool(path), version or "missing; run python3 install_macos.py")
    add_check("ffmpeg", shutil.which("ffmpeg") is not None, shutil.which("ffmpeg") or "optional but recommended")
    add_check(
        "switchaudio-osx",
        shutil.which("SwitchAudioSource") is not None,
        shutil.which("SwitchAudioSource") or "optional; brew install switchaudio-osx",
    )
    paths.ensure_app_dirs()
    for name, path in (
        ("config dir", paths.config_dir()),
        ("data dir", paths.data_dir()),
        ("state dir", paths.state_dir()),
        ("music dir", paths.music_dir()),
    ):
        add_check(name, path.exists() and path.is_dir(), str(path))
    try:
        from .db import Database

        db = Database()
        db.close()
        add_check("database", True, str(paths.db_file()))
    except Exception as exc:  # noqa: BLE001
        add_check("database", False, str(exc))
    client = DaemonClient()
    add_check("daemon socket", client.is_running(), str(paths.daemon_socket()))
    volume = get_system_volume()
    add_check("system volume", volume is not None, str(volume) if volume is not None else "unavailable")
    output = current_output_device()
    add_check("audio output", output is not None, output or "unknown; try afplay /System/Library/Sounds/Glass.aiff")

    table = Table("Check", "Status", "Detail")
    for name, state, detail in checks:
        style = "green" if state == "OK" else "yellow"
        table.add_row(name, f"[{style}]{state}[/{style}]", detail)
    console.print(table)


@daemon_app.command("start")
def daemon_start() -> None:
    _client().ensure_running()
    console.print("mplayd is running.")


@daemon_app.command("stop")
def daemon_stop() -> None:
    ok = _client().stop()
    console.print("mplayd stopped." if ok else "mplayd did not stop cleanly.")


@daemon_app.command("restart")
def daemon_restart() -> None:
    client = _client()
    client.stop()
    client.ensure_running()
    console.print("mplayd restarted.")


@daemon_app.command("status")
def daemon_status() -> None:
    client = _client()
    console.print("running" if client.is_running() else "stopped")


def main() -> None:
    app()
