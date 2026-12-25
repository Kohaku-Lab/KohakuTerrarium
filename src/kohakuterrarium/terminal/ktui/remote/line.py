"""The line to the server of a session: whether it answers, and the one row above the input that
says what ktui waits for.
"""

import asyncio
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from kohakuterrarium.terminal.ktui.format import size_text
from kohakuterrarium.terminal.ktui.remote.outbox import Outbox
from kohakuterrarium.terminal.ktui.remote.own_node import OwnNode
from kohakuterrarium.terminal.ktui.words import say

LOOK_SECONDS = 0.5
# a server that said nothing for so long is asked for a sign of life
ASK_AFTER = 3.0
# ... is said to be silent, and is then given up: the terminal connects anew
SILENT_AFTER = 5.0
GIVE_UP_AFTER = 20.0
# how long one attempt to connect again, or to post something again, may take
TRY_SECONDS = 10.0
# waiting for an answer is said once it takes longer than an answer usually does
WAITS_AFTER = 1.5


class Transfer:
    """Something large on its way to the server."""

    def __init__(self, size: int) -> None:
        self.size, self.gone = size, 0

    def came(self, count: int) -> None:
        self.gone = count


class Line:
    def __init__(
        self, outbox: Outbox, node: OwnNode, tell: Callable[[str, str], None]
    ) -> None:
        """``tell(level, text)`` shows the row; without ``text`` there is nothing to say."""
        self._outbox, self._node, self._tell = outbox, node, tell
        # whether a socket is open
        self.up = False
        self.lost = False
        # why the server does not let this terminal in any more
        self.refused = ""
        self._heard = time.monotonic()
        self._doing: dict[object, tuple[str, float]] = {}
        self._transfers: list[Transfer] = []
        self._said = ""

    def heard(self) -> None:
        """The server gave a sign of life."""
        self._heard = time.monotonic()

    @property
    def silent(self) -> float:
        """For how many seconds the server said nothing."""
        return time.monotonic() - self._heard

    @contextmanager
    def doing(self, what: str = "") -> Iterator[None]:
        """Something is asked of the server that ktui waits for: ``what``, or an answer."""
        key = object()
        self._doing[key] = (what, time.monotonic())
        try:
            yield
        finally:
            del self._doing[key]

    @contextmanager
    def sending(self, size: int) -> Iterator[Transfer]:
        transfer = Transfer(size)
        self._transfers.append(transfer)
        try:
            yield transfer
        finally:
            self._transfers.remove(transfer)

    def _state(self) -> tuple[str, str] | None:
        """The level and the text of the row now."""
        if self.refused:
            why = say("the server asks who you are again ({why})", why=self.refused)
            return "error", f"{why} · {say('/exit, then attach again')}"
        if self.lost and self._node.restarts:
            # which is said by itself, and is why
            return None
        if self.lost:
            return "warning", say("connection lost · reconnecting…")
        if self.up and self.silent >= SILENT_AFTER:
            seconds = int(self.silent)
            said = say("no answer from the server for {seconds} s", seconds=seconds)
            return "warning", said
        now = time.monotonic()
        for one in self._transfers:
            size, part = size_text(one.size), one.gone * 100 // max(1, one.size)
            return "info", say("sending {size} · {part} %", size=size, part=part)
        waits = [(since, what) for what, since in self._doing.values()]
        if (oldest := self._outbox.oldest) is not None:
            waits.append((oldest, ""))
        since, what = min(waits, default=(now, ""))
        if now - since < WAITS_AFTER:
            return None
        if what:
            return "info", what
        said = say("waiting for the server · {seconds} s", seconds=int(now - since))
        return "info", said

    def look(self) -> None:
        """Shows what there is to say now, when it is something else than before."""
        level, text = self._state() or ("info", "")
        if text and level == "warning":
            if count := len(self._outbox):
                text += " · " + say("not sent yet: {count}", count=count)
            for what in dict.fromkeys(what for what, _ in self._doing.values() if what):
                text += f" · {what}"
        if text != self._said:
            self._said = text
            self._tell(level, text)

    def drop(self) -> None:
        """The connection is gone."""
        self.lost = True
        self.look()

    def back(self) -> None:
        """It is there again."""
        self.lost, self.refused = False, ""
        self.heard()
        self._said = ""
        self._tell("success", say("reconnected"))

    async def watch(self) -> None:
        while True:
            await asyncio.sleep(LOOK_SECONDS)
            self.look()
