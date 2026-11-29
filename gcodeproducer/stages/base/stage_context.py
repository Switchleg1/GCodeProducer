"""StageContext — base subsystem."""

from __future__ import annotations
from collections.abc import Callable


class StageContext:
    """What a stage is given to report with: ``log`` and ``progress``."""

    def __init__(self, log: Callable[[str], None] | None = None, progress: Callable[[float], None] | None = None):
        self._log = log
        self._progress = progress
        self.cancelled = False
        self.messages: list = []

    def log(self, msg: str) -> None:
        self.messages.append(msg)
        if self._log:
            self._log(msg)

    def progress(self, fraction: float) -> None:
        if self._progress:
            self._progress(max(0.0, min(1.0, fraction)))
