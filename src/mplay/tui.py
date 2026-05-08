from __future__ import annotations

from typing import Any

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.widgets import DataTable, Footer, Header, Input, Static, TabbedContent, TabPane

from .daemon_client import DaemonClient
from .errors import MplayError
from .paths import normalize_target
from .widgets import StatusLine, fmt_time, progress_bar


class MplayApp(App[None]):
    CSS = """
    Screen {
        background: #0d1117;
        color: #d7dde8;
    }
    #topbar {
        height: 1;
        padding: 0 1;
        background: #161b22;
        color: #e6edf3;
    }
    #now {
        height: 5;
        padding: 1 2;
        border-bottom: solid #30363d;
    }
    #track_title {
        text-style: bold;
        color: #f0f6fc;
    }
    #progress {
        color: #7ee787;
    }
    TabbedContent {
        height: 1fr;
    }
    DataTable {
        height: 1fr;
        background: #0d1117;
    }
    Input {
        margin: 1 1 0 1;
    }
    StatusLine {
        padding: 0 1;
        background: #161b22;
    }
    """

    BINDINGS = [
        Binding("space", "toggle", "Play/Pause"),
        Binding("enter", "confirm", "Play"),
        Binding("/", "focus_search", "Search"),
        Binding("u", "add_url", "URL"),
        Binding("a", "add_selected", "Add"),
        Binding("p", "prev", "Prev"),
        Binding("n", "next", "Next"),
        Binding("left", "seek_back", "-5s"),
        Binding("right", "seek_forward", "+5s"),
        Binding("shift+left", "seek_back_big", "-30s"),
        Binding("shift+right", "seek_forward_big", "+30s"),
        Binding("+", "vol_up", "Vol+"),
        Binding("-", "vol_down", "Vol-"),
        Binding("m", "mute", "Mute"),
        Binding("l", "like", "Like"),
        Binding("d", "download", "Download"),
        Binding("r", "refresh_status", "Refresh"),
        Binding("?", "help_tab", "Help"),
        Binding("q", "quit", "Detach"),
        Binding("Q", "quit_stop", "Stop+Quit"),
        Binding("ctrl+c", "quit", "Detach", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.client = DaemonClient()
        self.status: dict[str, Any] = {}
        self.results: list[dict[str, Any]] = []

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static("mplay  daemon: connecting  output: macOS  vol: --", id="topbar")
        with Container(id="now"):
            yield Static("No track playing", id="track_title")
            yield Static("00:00 ━━━───────────────────────── --:--", id="progress")
        with TabbedContent(initial="now_tab"):
            with TabPane("Now Playing", id="now_tab"):
                yield DataTable(id="queue")
            with TabPane("Queue", id="queue_tab"):
                yield DataTable(id="queue_full")
            with TabPane("Search/Add", id="search_tab"):
                yield Input(placeholder="Search music or paste a URL, then press Enter", id="search_input")
                yield DataTable(id="search_results")
            with TabPane("Library", id="library_tab"):
                yield DataTable(id="library")
            with TabPane("Downloads/Jobs", id="downloads_tab"):
                yield DataTable(id="downloads")
            with TabPane("Help", id="help_tab"):
                yield Static(
                    "space pause   enter play   / search   u url   a add   d download\n"
                    "p previous   n next   arrows seek   +/- volume   m mute   l like\n"
                    "q detach TUI and keep audio playing   Q stop playback and quit",
                    id="help_text",
                )
        yield StatusLine("/ search  u url  space pause  d download  l like  q detach")
        yield Footer()

    def on_mount(self) -> None:
        for table_id in ("queue", "queue_full"):
            table = self.query_one(f"#{table_id}", DataTable)
            table.cursor_type = "row"
            table.add_columns("#", "Title", "Status")
        search = self.query_one("#search_results", DataTable)
        search.cursor_type = "row"
        search.add_columns("#", "Title", "Uploader", "Duration")
        library = self.query_one("#library", DataTable)
        library.cursor_type = "row"
        library.add_columns("Title", "Uploader", "Plays", "Liked")
        downloads = self.query_one("#downloads", DataTable)
        downloads.cursor_type = "row"
        downloads.add_columns("Title/URL", "Status", "Progress", "Output")
        self.client.ensure_running()
        self.set_interval(1.0, self.action_refresh_status)
        self.action_refresh_status()

    def action_refresh_status(self) -> None:
        try:
            response = self.client.request("status")
            self.status = response["status"]
            self._render_status()
            self._load_library_jobs()
        except Exception as exc:  # noqa: BLE001 - TUI boundary.
            self.query_one(StatusLine).update(f"reconnecting: {exc}")

    def _render_status(self) -> None:
        state = self.status.get("state", "idle")
        title = self.status.get("title") or self.status.get("url") or "No track playing"
        pos = float(self.status.get("position") or 0)
        dur = float(self.status.get("duration") or 0)
        vol = float(self.status.get("volume") or 0)
        muted = " muted" if self.status.get("muted") else ""
        self.query_one("#topbar", Static).update(
            f"mplay  daemon: {self.status.get('daemon_pid')}  output: macOS  vol: {vol:.0f}{muted}"
        )
        icon = "▶" if state == "playing" else "Ⅱ" if state == "paused" else "■"
        self.query_one("#track_title", Static).update(f"{icon} {title}")
        self.query_one("#progress", Static).update(
            f"{fmt_time(pos)} {progress_bar(pos, dur, 32)} {fmt_time(dur)}"
        )
        self._populate_queue(self.status.get("queue") or [])
        self.query_one(StatusLine).update(
            "/ search  u url  space pause  d download  l like  q detach"
        )

    def _populate_queue(self, queue: list[dict[str, Any]]) -> None:
        for table_id in ("queue", "queue_full"):
            table = self.query_one(f"#{table_id}", DataTable)
            table.clear()
            for idx, item in enumerate(queue, start=1):
                table.add_row(str(idx), item.get("title") or item.get("url") or "", item.get("status", "queued"))

    def _load_library_jobs(self) -> None:
        try:
            library_resp = self.client.request("library")
            library = self.query_one("#library", DataTable)
            library.clear()
            for track in library_resp.get("tracks", [])[:200]:
                library.add_row(
                    track.get("title") or track.get("local_path") or track.get("source_url") or "",
                    track.get("uploader") or "",
                    str(track.get("play_count") or 0),
                    "yes" if track.get("liked") else "",
                )
            downloads_resp = self.client.request("download_status")
            downloads = self.query_one("#downloads", DataTable)
            downloads.clear()
            for job in downloads_resp.get("downloads", [])[:50]:
                downloads.add_row(
                    job.get("title") or job.get("url") or "",
                    job.get("status") or "",
                    f"{float(job.get('progress') or 0):.0f}%",
                    job.get("output_path") or job.get("error") or "",
                )
        except Exception:
            pass

    @on(Input.Submitted, "#search_input")
    def on_search_submitted(self, event: Input.Submitted) -> None:
        value = event.value.strip()
        if not value:
            return
        normalized = normalize_target(value)
        if value.startswith(("http://", "https://", "/", "~")) or normalized != value:
            self._request("add", {"target": normalized})
            event.input.value = ""
            return
        self.query_one(StatusLine).update(f"searching: {value}")
        self.run_worker(lambda: self._search(value), thread=True)

    def _search(self, query: str) -> None:
        try:
            response = self.client.request("search", {"query": query, "limit": 10})
            self.results = response.get("results", [])
            self.call_from_thread(self._render_search_results)
        except Exception as exc:  # noqa: BLE001
            self.call_from_thread(self.query_one(StatusLine).update, f"search failed: {exc}")

    def _render_search_results(self) -> None:
        table = self.query_one("#search_results", DataTable)
        table.clear()
        for idx, result in enumerate(self.results, start=1):
            table.add_row(
                str(idx),
                result.get("title") or "",
                result.get("uploader") or "",
                fmt_time(result.get("duration")),
            )
        self.query_one(StatusLine).update("enter play selected  a add selected  d download selected")

    def action_toggle(self) -> None:
        self._request("toggle")

    def action_confirm(self) -> None:
        focus = self.focused
        if isinstance(focus, DataTable) and focus.id == "search_results":
            result = self._selected_search_result()
            if result:
                self._request("play", {"target": result["webpage_url"], "title": result.get("title")})

    def action_focus_search(self) -> None:
        self.query_one("#search_input", Input).focus()

    def action_add_url(self) -> None:
        inp = self.query_one("#search_input", Input)
        inp.placeholder = "Paste URL or local path, then press Enter"
        inp.focus()

    def action_add_selected(self) -> None:
        result = self._selected_search_result()
        if result:
            self._request("add", {"target": result["webpage_url"], "title": result.get("title")})

    def action_prev(self) -> None:
        self._request("prev")

    def action_next(self) -> None:
        self._request("next")

    def action_seek_back(self) -> None:
        self._request("seek", {"seconds": -5})

    def action_seek_forward(self) -> None:
        self._request("seek", {"seconds": 5})

    def action_seek_back_big(self) -> None:
        self._request("seek", {"seconds": -30})

    def action_seek_forward_big(self) -> None:
        self._request("seek", {"seconds": 30})

    def action_vol_up(self) -> None:
        self._request("set_volume", {"percent": min(100, float(self.status.get("volume") or 70) + 5)})

    def action_vol_down(self) -> None:
        self._request("set_volume", {"percent": max(0, float(self.status.get("volume") or 70) - 5)})

    def action_mute(self) -> None:
        self._request("mute")

    def action_like(self) -> None:
        self._request("like")

    def action_download(self) -> None:
        result = self._selected_search_result()
        url = result["webpage_url"] if result else self.status.get("url") or self.status.get("path")
        if url:
            self._request("download", {"url": url})

    def action_help_tab(self) -> None:
        self.query_one(TabbedContent).active = "help_tab"

    def action_quit_stop(self) -> None:
        try:
            self.client.request("stop")
        finally:
            self.exit()

    def _selected_search_result(self) -> dict[str, Any] | None:
        table = self.query_one("#search_results", DataTable)
        if table.cursor_row is None or table.cursor_row >= len(self.results):
            return None
        return self.results[table.cursor_row]

    def _request(self, command: str, args: dict[str, Any] | None = None) -> None:
        try:
            self.client.request(command, args)
            self.action_refresh_status()
        except MplayError as exc:
            self.query_one(StatusLine).update(exc.user_message().replace("\n", " "))
        except Exception as exc:  # noqa: BLE001
            self.query_one(StatusLine).update(str(exc))


def run() -> None:
    MplayApp().run()
