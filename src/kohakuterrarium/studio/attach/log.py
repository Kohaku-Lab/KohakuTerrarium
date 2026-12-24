"""The log files of a server and its node process as one stream of lines.

It is read-only and independent of the Terrarium engine. Each line is parsed into
``{source, ts, level, module, text}`` before it is sent.
"""

import asyncio
import heapq
import os
import re
from collections.abc import Awaitable, Callable, Iterable
from datetime import datetime
from operator import itemgetter
from pathlib import Path
from typing import Any, TextIO

from kohakuterrarium.utils.logging import is_open_at

# The files to follow now, each with the name of who writes it.
LogFiles = Callable[[], Iterable[tuple[str, Path]]]
Send = Callable[[dict[str, Any]], Awaitable[None]]

_DAY = 86400
# Lines of several threads stand in the file at most this many seconds out of order.
_SWAPPED_SECONDS = 60
_FIRST_BYTES = 32_768
_FIRST_LINES = 200
_LOOK_SECONDS = 0.25

# ColoredFormatter emits ``[time] [module] [level] message`` before file output.
_LINE_RE = re.compile(
    r"^\[(?P<ts>[^\]]+)\]\s+\[(?P<module>[^\]]+)\]\s+\[(?P<level>[^\]]+)\]\s+(?P<text>.*)$"
)


def _parse_line(raw: str) -> dict[str, str]:
    """Parse one log line, preserving malformed input as unknown-level text."""
    m = _LINE_RE.match(raw.rstrip())
    if m is None:
        return {"ts": "", "level": "unknown", "module": "", "text": raw.rstrip()}
    return {
        "ts": m.group("ts"),
        "level": m.group("level").lower(),
        "module": m.group("module"),
        "text": m.group("text"),
    }


def _day_times(stamps: list[str], ends: float) -> list[float]:
    """Seconds since the epoch for the clock times of one file, whose last is at ``ends``.

    A line without a time belongs to the one before it.
    """
    end = datetime.fromtimestamp(ends)
    midnight = end.replace(hour=0, minute=0, second=0, microsecond=0)
    # The file may have been touched right after midnight.
    after, days = int((end - midnight).total_seconds()) + 1, 0
    times: list[float | None] = []
    for stamp in reversed(stamps):
        clock = _clock(stamp)
        if clock is None:
            times.append(None)
            continue
        if clock > after + _SWAPPED_SECONDS:
            days += 1
        elif clock > after:
            clock = after
        after = clock
        times.append(midnight.timestamp() - days * _DAY + clock)
    known = 0.0
    found = []
    for one in reversed(times):
        known = known if one is None else one
        found.append(known)
    return found


def _clock(stamp: str) -> int | None:
    parts = stamp.split(":")
    if len(parts) != 3 or not all(part.isdecimal() for part in parts):
        return None
    hours, minutes, seconds = map(int, parts)
    return hours * 3600 + minutes * 60 + seconds


def end_of_log(path: Path, size: int) -> list[tuple[float, dict[str, str]]]:
    """The lines in the last ``size`` bytes of a log file, each with its time."""
    with open(path, encoding="utf-8", errors="replace") as file:
        raw = _last_lines(file, size)
        return _with_times(raw, os.fstat(file.fileno()).st_mtime)


def _last_lines(file: TextIO, size: int) -> list[str]:
    start = max(0, file.seek(0, os.SEEK_END) - size)
    file.seek(start)
    if start:
        file.readline()
    return file.readlines()


def _with_times(raw: list[str], ends: float) -> list[tuple[float, dict[str, str]]]:
    lines = [_parse_line(one) for one in raw if one.strip()]
    return list(zip(_day_times([one["ts"] for one in lines], ends), lines))


class _Tail:
    """One log file from its last lines on; it may not be there yet.

    When it is deleted, the one that its process makes next is followed.
    """

    def __init__(self, source: str, path: Path) -> None:
        self.source = source
        self.path = path
        self._file: TextIO | None = None

    def read(self) -> list[tuple[float, dict[str, str]]]:
        """The lines since the last time, each with its time."""
        try:
            raw = self._first() if self._file is None else self._file.readlines()
        except FileNotFoundError:
            return []
        ends = os.fstat(self._file.fileno()).st_mtime
        if not raw and not is_open_at(self._file, self.path):
            self.close()
        return [
            (at, {"type": "line", "source": self.source, **line})
            for at, line in _with_times(raw, ends)
        ]

    def _first(self) -> list[str]:
        self._file = open(self.path, encoding="utf-8", errors="replace")
        # The cost of a page does not grow with the age of the log.
        return _last_lines(self._file, _FIRST_BYTES)[-_FIRST_LINES:]

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None


async def follow_logs(files: LogFiles, send: Send) -> None:
    """Send the last lines of all ``files`` in order of time, and then what follows.

    ``files`` is asked again and again: a process that starts brings a file of its own.
    It ends when ``send`` raises or it is cancelled.
    """
    tails: dict[Path, _Tail] = {}
    try:
        while True:
            for source, path in files():
                if path not in tails:
                    tails[path] = _Tail(source, path)
                    await send({"type": "meta", "source": source, "path": str(path)})
            batches = [tail.read() for tail in tails.values()]
            for _at, line in heapq.merge(*batches, key=itemgetter(0)):
                await send(line)
            if not any(batches):
                await asyncio.sleep(_LOOK_SECONDS)
    finally:
        for tail in tails.values():
            tail.close()


__all__ = ["LogFiles", "follow_logs"]
