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
from kohakuterrarium.utils.progress import progress_sink

# An opening shorter than this shows nothing.
SHOWN_AFTER = 1.0
_REDRAW = 0.25
_STEPS = {
    "opening": "Opening session",
    "copying": "Copying session",
    "migrating": "Migrating session",
    "compacting": "Compacting session",
    "loading": "Restoring creatures",
}
_CONVERTING = ("copying", "migrating", "compacting")


class ProgressLine:
    """Draws the latest step over the one before, or below it when not in a terminal."""

    def __init__(self, path: Path, stream: TextIO) -> None:
        self._path = path
        self._stream = stream
        self._redraws = stream.isatty()
        self._lock = threading.Lock()
        self._began = time.monotonic()
        self._converting: float | None = None
        self._converted: float | None = None
        # a step of the conversion was drawn
        self._told = False
        self._phase = self._step = ""
        self._share = ""
        self._drawn = ""
        self._ended = threading.Event()

    def report(self, phase: str, done: int | None, total: int | None) -> None:
        """Take one step reported by the opening; called from any thread."""
        with self._lock:
            now = time.monotonic()
            if phase in _CONVERTING and self._converting is None:
                self._converting = now
            elif phase not in _CONVERTING and self._converting is not None:
                self._converted = self._converted or now - self._converting
            self._phase = phase
            self._step = say(_STEPS[phase]) if phase in _STEPS else ""
            self._share = f" {100 * done // total}%" if done and total else ""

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
        if not self._step or self._ended.is_set():
            return
        self._told |= self._phase in _CONVERTING
        if self._redraws:
            seconds = int(time.monotonic() - self._began)
            self._put(f"{self._step}{self._share} ({seconds} s)")
        elif self._step != self._drawn:
            self._stream.write(f"{self._step}\n")
            self._stream.flush()
            self._drawn = self._step

    def _put(self, text: str) -> None:
        over = " " * max(0, cells(self._drawn) - cells(text))
        self._stream.write(f"\r{text}{over}")
        self._stream.flush()
        self._drawn = text

    def end(self) -> None:
        """Take the line away; a conversion that was seen leaves one that tells of it."""
        self._ended.set()
        with self._lock:
            if self._drawn and self._redraws:
                self._put("")
                self._stream.write("\r")
            if self._told and self._converted is not None:
                seconds = max(1, round(self._converted))
                done = "Session converted to the present format in {seconds} s; {name} stays as it was."
                said = say(done, seconds=seconds, name=self._path.name)
                self._stream.write(f"{said}\n")
            self._stream.flush()


@contextmanager
def progress_line(path: Path, stream: TextIO | None = None) -> Iterator[None]:
    """Show the steps of opening ``path`` in the block, should it take a while."""
    line = ProgressLine(path, stream or sys.stderr)
    thread = threading.Thread(target=line.run, name="resume-progress", daemon=True)
    thread.start()
    try:
        with progress_sink(line.report):
            yield
    finally:
        line.end()
        thread.join()
