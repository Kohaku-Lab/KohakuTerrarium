"""The key table on a screen: what the last line says and what a key does, as things stand."""

import threading
import time

from kohakutui import App, Command
from kohakutui.ui import Composer, Hints, Picker, Tree

from kohakuterrarium.terminal.ktui.keys.state import KeyState
from kohakuterrarium.terminal.ktui.keys.table import RIGHT, STAYS, commands, flags

END = Command("end", keys="f24", when="dialog or not dialog")


class Screen:
    def __init__(self, inline: bool = False):
        mode = "inline" if inline else "fullscreen"
        self.app = App(backend="test", size=(200, 14), mode=mode, interrupt="event")
        self.app.commands.help = self.app.commands.palette = False
        self._events: list = []
        self._dialog: threading.Thread | None = None

    def __enter__(self) -> "Screen":
        self.app.start()
        self.app.on("action")(self._events.append)
        self.app.bottom.add(Hints(right=RIGHT, keep=STAYS, look="plain"))
        self.list = self.app.transcript.add(Tree(items=[{"label": "a row"}]))
        self.box = self.app.bottom.add(Composer(), index=0)
        return self

    def __exit__(self, *_) -> None:
        self.app.stop()

    def stands(self, state: KeyState) -> None:
        """Things stand like this now."""
        self.app.flags.update(flags(state))
        self.app.commands.set(*commands(state), END)
        if state.dialog and self._dialog is None:
            asked = (Picker(items=["one", "two"], title="Which one?"),)
            self._dialog = threading.Thread(target=self.app.run_dialog, args=asked)
            self._dialog.start()
            self.until(lambda: "Which one?" in self.text(), "the dialog")
        elif self._dialog is not None and not state.dialog:
            self.app.inject({"key": "esc"})
            self._dialog.join(30)
            self._dialog = None
        lists = state.paging or state.inside
        (self.list if lists else self.box).focus()
        self.app.sync()

    def text(self) -> str:
        return "\n".join(self.app.screen())

    def until(self, test, what: str) -> None:
        deadline = time.monotonic() + 5
        while not test():
            assert time.monotonic() < deadline, (what, self.text())
            time.sleep(0.01)

    def line(self, state: KeyState, width: int = 400) -> tuple[str, str]:
        """The two ends of the last line."""
        self.app.inject({"resize": (width, 14)})
        self.stands(state)
        row = next(row for row in reversed(self.app.screen()) if row.strip())
        ends = {
            f"{command.label} {word}"
            for command in commands(state)
            if command.name in RIGHT
            for _, word in command.words
        }
        entries = [entry.strip() for entry in row.split("   ") if entry.strip()]
        right = [entry for entry in entries if entry in ends]
        left = [entry for entry in entries if entry not in ends]
        assert entries == left + right
        return "   ".join(left), "   ".join(right)

    def after(self, *keys: str) -> list[str]:
        """The actions that ``keys`` do."""
        self._events.clear()
        self.app.inject(*({"key": key} for key in keys), {"key": "f24"})
        self.until(lambda: "end" in self._done(), "the last key")
        done = self._done()
        return done[: done.index("end")]

    def _done(self) -> list[str]:
        return [ev.data["name"] for ev in self._events]
