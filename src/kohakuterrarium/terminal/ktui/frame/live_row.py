"""The row above the input that says what happens now. In full screen its place is kept while
nothing does, so neither the start nor the end of a turn moves the conversation.
"""

from typing import Any

from kohakutui import App
from kohakutui.ui import Node, Status, Text

WORKING = "kohakUwUing"


class LiveRow:
    """One for the terminal: the creature on screen says what it does in it."""

    def __init__(self, app: App):
        self.app = app
        self._status: Node | None = None
        # what is in its place while nothing is said
        self._rest: Node | None = None
        self._label = ""
        # said in place of the rest, while it waits and does nothing
        self._instead = ""
        # what else runs in the session
        self._others = ""
        self._kept = self._hidden = False

    def start(self) -> None:
        """The creature on screen works."""
        if self._status is not None:
            return
        self._label = WORKING
        with self.app.batch():
            spec = Status(label=self._text(), **self._look())
            self._status = self.app.live.add(spec, index=0)
            self._status.update(hidden=self._hidden)
            self._draw_rest()

    def say(self, doing: str = "") -> None:
        """What it does, more closely (empty: just that it works)."""
        self._label = f"{WORKING} · {doing}" if doing else WORKING
        if self._status is not None:
            self._status.update(label=self._text())

    def instead(self, line: str = "") -> None:
        """Say ``line`` alone and stand still; empty: what it does again."""
        self._instead = line
        if self._status is not None:
            self._status.update(label=self._text(), **self._look())

    def stop(self) -> None:
        if self._status is None:
            return
        with self.app.batch():
            self._status.remove()
            self._status = None
            self._draw_rest()

    def keep(self, kept: bool, others: str = "") -> None:
        """``kept``: the row stays while nothing is said; ``others``: what else runs."""
        if (kept, others) == (self._kept, self._others):
            return
        self._kept, self._others = kept, others
        with self.app.batch():
            if self._status is not None:
                self._status.update(label=self._text())
            self._draw_rest()

    def show(self, shown: bool) -> None:
        """Off while a page is in the conversation's place."""
        if shown != self._hidden:
            return
        self._hidden = not shown
        with self.app.batch():
            if self._status is not None:
                self._status.update(hidden=self._hidden)
            self._draw_rest()

    def _text(self) -> str:
        said = self._instead or self._label
        return " · ".join(p for p in (said, self._others) if p)

    def _look(self) -> dict[str, Any]:
        still = bool(self._instead)
        return {"spinner": not still, "tone": "attention" if still else "running"}

    def _draw_rest(self) -> None:
        here = self._kept and self._status is None and not self._hidden
        if self._rest is None and here:
            self._rest = self.app.live.add(Text(" ", tone="muted"), index=0)
        if self._rest is not None:
            self._rest.update(value=self._others or " ", hidden=not here)
