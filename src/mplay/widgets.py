from __future__ import annotations

from textual.widgets import Static


class StatusLine(Static):
    """Small reusable status banner."""

    DEFAULT_CSS = """
    StatusLine {
        height: 1;
        color: $text-muted;
    }
    """


def fmt_time(seconds: float | int | None) -> str:
    if seconds is None:
        return "--:--"
    seconds = max(0, int(seconds))
    mins, secs = divmod(seconds, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def progress_bar(position: float, duration: float, width: int = 28) -> str:
    if duration <= 0:
        return "━" * 3 + "─" * (width - 3)
    filled = int(max(0, min(1, position / duration)) * width)
    return "━" * filled + "─" * (width - filled)

