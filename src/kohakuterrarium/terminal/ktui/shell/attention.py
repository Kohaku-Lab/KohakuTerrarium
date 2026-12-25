"""Attention: the terminal title with what waits, a bell for a question, and a notification
when a turn ends or something is asked while the terminal is in the background."""

import time
from typing import TYPE_CHECKING

from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.view.signs import ASKS
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# questions that come together ring once
RINGS_ONCE_SECONDS = 1.0


class Attention:
    """The terminal title says how much waits for the user, in this session and the others of
    the server, else what is going on. A question rings; one that comes while the window is in
    the background, and a turn that ends then, raise a notification (OSC 9 / 777).
    """

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.away = False
        self._title = ""
        self._rang = float("-inf")

    def focus(self, gained: bool) -> None:
        self.away = not gained

    def _on(self, key: str) -> bool:
        return bool(self.shell.config.attention.get(key, True))

    def update(self, force: bool = False) -> None:
        shell = self.shell
        if not shell.entries:
            return
        if not self._on("title"):
            if self._title or force:
                self._title = ""
                shell.app.set_title("")
            return
        if force:
            self._title = ""
        busy = any(shell.is_busy(e) for e in shell.entries.values())
        elsewhere = shell.elsewhere
        waiting = shell.interactions.count + elsewhere.here
        waiting += elsewhere.count
        name = shell.focused.view.name
        mark = f"{ASKS} {waiting} " if waiting else ("⟳ " if busy else "")
        title = f"{mark}{name} · kt"
        if title != self._title:
            self._title = title
            shell.app.set_title(title)

    def turn_done(self, name: str) -> None:
        if self.away and self._on("notify_done"):
            self.shell.app.alert(say("{name} finished", name=name), "KohakuTerrarium")
            if self._on("bell"):
                self.shell.app.bell()

    def asked(self, text: str) -> None:
        """Something waits that did not a moment ago, here or in another session."""
        if not self._on("notify_waiting"):
            return
        if self.away:
            told = say("waiting for you · {text}", text=one_line(text, 80))
            self.shell.app.alert(told, "KohakuTerrarium")
        now = time.monotonic()
        if self._on("bell") and now - self._rang > RINGS_ONCE_SECONDS:
            self._rang = now
            self.shell.app.bell()

    def close(self) -> None:
        self.shell.app.set_title("")
