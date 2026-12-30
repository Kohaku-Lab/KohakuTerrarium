"""One line in the terminal that says what opening a saved session is doing."""

import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import cells
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.progress import progress_sink

Standing = deferred("kohakuterrarium.session.migrations.converting:Standing")

# An opening shorter than this shows nothing.
SHOWN_AFTER = 1.0
_REDRAW = 0.25
_STEPS = {"opening": "Opening session", "loading": "Restoring creatures"}
CONVERTING = "Converting"
# What to know while a session is converted.
CONVERTS = (
    "KT is converting this conversation to its new format. This happens once and can "
    "take several minutes for a long conversation. Keep KT running until it is done: "
    "if KT is closed, it starts over. The old file stays as it is."
)


class ProgressLine:
    """Draws the latest step over the one before, or below it when not in a terminal."""

    def __init__(self, path: Path, stream: TextIO) -> None:
        self._path = path
        self._stream = stream
        self._redraws = stream.isatty()
        self._lock = threading.Lock()
        self._standing = Standing()
        # How long the conversion took, once it is over.
        self._converted: int | None = None
        # The user has read that the session is converted.
        self._told = False
        self._began = time.monotonic()
        self._drawn = ""
        self._ended = threading.Event()

    def report(self, phase: str, done: int | None, total: int | None) -> None:
        """Take one step reported by the opening; called from any thread."""
        with self._lock:
            converted, seconds = self._standing.converts, self._standing.seconds
            self._standing.report(phase, done, total)
            if converted and not self._standing.converts:
                self._converted = seconds

    def run(self) -> None:
        """Keep the line current until :meth:`end`; runs on a thread of its own."""
        if self._ended.wait(SHOWN_AFTER):
            return
        while True:
            with self._lock:
                self._draw()
            if self._ended.wait(_REDRAW):
                return

    def _draw(self) -> None:
        if self._ended.is_set():
            return
        if self._standing.converts:
            if not self._told:
                self._clear()
                self._stream.write(f"{say(CONVERTS)}\n")
                self._told = True
            step = say(CONVERTING)
            shown = f"{step} {self._standing.done}% ({clock(self._standing.seconds)})"
        elif self._standing.phase in _STEPS:
            step = say(_STEPS[self._standing.phase])
            shown = f"{step} ({clock(int(time.monotonic() - self._began))})"
        else:
            return
        if self._redraws:
            self._put(shown)
        elif step != self._drawn:
            self._stream.write(f"{step}\n")
            self._stream.flush()
            self._drawn = step

    def _put(self, text: str) -> None:
        over = " " * max(0, cells(self._drawn) - cells(text))
        self._stream.write(f"\r{text}{over}")
        self._stream.flush()
        self._drawn = text

    def _clear(self) -> None:
        if self._drawn and self._redraws:
            self._put("")
            self._stream.write("\r")

    def end(self) -> None:
        """Take the line away; a conversion that was seen leaves one that tells of it."""
        self._ended.set()
        with self._lock:
            self._clear()
            if self._told and self._converted is not None:
                done = "Session converted to the present format in {seconds} s; {name} stays as it was."
                seconds = max(1, self._converted)
                said = say(done, seconds=seconds, name=self._path.name)
                self._stream.write(f"{said}\n")
            self._stream.flush()


def clock(seconds: int) -> str:
    """``seconds`` as minutes and seconds, such as 1:05."""
    return f"{seconds // 60}:{seconds % 60:02d}"


@contextmanager
def progress_line(path: Path, stream: TextIO | None = None) -> Iterator[ProgressLine]:
    """Show the steps of opening ``path`` in the block, should it take a while."""
    line = ProgressLine(path, stream or sys.stderr)
    thread = threading.Thread(target=line.run, name="resume-progress", daemon=True)
    thread.start()
    try:
        with progress_sink(line.report):
            yield line
    finally:
        line.end()
        thread.join()
