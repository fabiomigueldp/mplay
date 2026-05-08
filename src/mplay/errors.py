class MplayError(Exception):
    """Base exception for user-facing mplay failures."""

    hint: str | None = None

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint

    def user_message(self) -> str:
        if self.hint:
            return f"{self}\nTry: {self.hint}"
        return str(self)


class DaemonConnectionError(MplayError):
    """The local daemon is unavailable or not responding."""


class PlayerError(MplayError):
    """mpv playback failed."""


class DownloadError(MplayError):
    """yt-dlp download or metadata extraction failed."""


class DependencyError(MplayError):
    """A required external program is missing or broken."""

