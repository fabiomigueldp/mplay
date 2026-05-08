from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from . import paths


def setup_logging(*, daemon: bool = False) -> None:
    paths.ensure_app_dirs()
    level = logging.INFO
    handlers: list[logging.Handler] = []

    if daemon:
        handler = RotatingFileHandler(
            paths.daemon_log_file(), maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        handlers.append(handler)
    else:
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter("%(message)s"))
        handlers.append(console)

    logging.basicConfig(level=level, handlers=handlers, force=True)

