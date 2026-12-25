"""Write lines on a thread of their own."""

import threading
from collections.abc import Callable
from queue import Empty, SimpleQueue


class LineWriter:
    """Hands lines to ``write`` in their order, those that came meanwhile together.

    ``write`` takes the text of one or more lines and does not raise. It runs on a
    thread that starts with the first line, and on the caller's after :meth:`end`.
    Call ``put`` and ``end`` one at a time.
    """

    def __init__(self, write: Callable[[str], None]) -> None:
        self._write = write
        self._lines: SimpleQueue[str | threading.Event | None] = SimpleQueue()
        self._thread: threading.Thread | None = None
        self._ended = False

    def put(self, line: str) -> None:
        """Have ``line`` written soon."""
        if self._ended or not self._runs():
            self._write(line)
        else:
            self._lines.put(line)

    def flush(self, seconds: float = 5.0) -> None:
        """Wait until everything put so far is written, for ``seconds`` at most."""
        if not self._ended and self._thread is not None and self._thread.is_alive():
            written = threading.Event()
            self._lines.put(written)
            written.wait(seconds)

    def end(self, seconds: float = 5.0) -> None:
        """Write what waits, for ``seconds`` at most; later lines are written as they are put."""
        if self._ended:
            return
        self._ended = True
        if self._thread is not None:
            self._lines.put(None)
            self._thread.join(seconds)

    def _runs(self) -> bool:
        if self._thread is None:
            thread = threading.Thread(target=self._work, name="kt-log", daemon=True)
            try:
                thread.start()
            except RuntimeError:  # the interpreter is ending
                self._ended = True
                return False
            self._thread = thread
        return True

    def _work(self) -> None:
        while True:
            waiting = [self._lines.get()]
            try:
                while True:
                    waiting.append(self._lines.get_nowait())
            except Empty:
                pass
            if text := "".join(line for line in waiting if isinstance(line, str)):
                self._write(text)
            for one in waiting:
                if isinstance(one, threading.Event):
                    one.set()
            if None in waiting:
                return
