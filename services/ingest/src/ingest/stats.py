"""Counters for the periodic summary line. Thread safe, no I/O."""

import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class Snapshot:
    stored: int = 0
    invalid: int = 0
    dropped: int = 0
    last_error: str | None = None


class Stats:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stored = 0
        self._invalid = 0
        self._dropped = 0
        self._last_error: str | None = None

    def stored(self) -> None:
        with self._lock:
            self._stored += 1

    def invalid(self) -> None:
        with self._lock:
            self._invalid += 1

    def dropped(self) -> None:
        with self._lock:
            self._dropped += 1

    def error(self, text: str) -> None:
        with self._lock:
            self._last_error = text

    def snapshot(self) -> Snapshot:
        with self._lock:
            return Snapshot(self._stored, self._invalid, self._dropped, self._last_error)


def summary_line(now: Snapshot, before: Snapshot, queued: int, window_s: float) -> str:
    """One log line: totals since start, the change in the last window, the last error."""
    return (
        f"summary | stored {now.stored} (+{now.stored - before.stored} in {window_s:.0f} s)"
        f" | invalid {now.invalid} (+{now.invalid - before.invalid})"
        f" | dropped {now.dropped} | queued {queued}"
        f" | last error: {now.last_error or 'none'}"
    )
