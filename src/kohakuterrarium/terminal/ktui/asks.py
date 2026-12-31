"""Whether a creature asks before it changes something: what holds, whose choice that is, and
changing it, on a local engine and on a session in a server alike.
"""

from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.builtins.plugins.permgate.asking import MINE
from kohakuterrarium.studio.sessions.creature.asking import (
    ask_as_before,
    asking_of,
    choose_asking,
)
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell
    from kohakuterrarium.terminal.ktui.view.view import CreatureView

logger = get_logger(__name__)

ASK, FREE, SETTINGS = "ask", "free", "settings"
# in the list of the choices: take back "never ask again", and go to the setting
BACK, OPEN = "back", "open"
_WHOSE = {
    "here": "chosen in this conversation",
    "settings": "as in Settings",
    "start": "since it began; Settings say otherwise",
}

_UNKNOWN = {"asks": None, "whose": "", "settings": False, "ended": None}


class Asks:
    def __init__(self, shell: "KtuiShell"):
        self._shell = shell
        # what was read, by creature
        self._told: dict[str, dict[str, Any]] = {}
        self._loading: set[str] = set()

    def forget(self) -> None:
        """The setting for all creatures changed."""
        self._told.clear()

    def now(self, entry: "Entry") -> dict[str, Any] | None:
        """``asks``, ``whose`` and ``settings``; None until it is read."""
        return self._told.get(entry.creature.creature_id)

    def words(self, entry: "Entry") -> str:
        """What holds and whose choice it is; empty for a creature that cannot ask."""
        told = self.now(entry)
        if told is None or told["asks"] is None:
            return ""
        return f"{self.short(entry)} · {say(_WHOSE[told['whose']])}"

    def short(self, entry: "Entry") -> str:
        told = self.now(entry)
        if told is None or told["asks"] is None:
            return ""
        return say("asks you first") if told["asks"] else say("goes ahead")

    def choices(self, entry: "Entry") -> list[dict[str, Any]]:
        """The three answers as list items, with the one that holds marked; before them the
        way back from "never ask again", after them the way to the setting."""
        told = self.now(entry)
        if told is None or told["asks"] is None:
            return []
        chosen = SETTINGS if told["whose"] == "settings" else ""
        if told["whose"] == "here":
            chosen = ASK if told["asks"] else FREE
        in_settings = (
            "Settings: ask first" if told["settings"] else "Settings: never ask"
        )
        rows = (
            (ASK, "Ask me first", "before it runs a command or changes something"),
            (FREE, "Go ahead", "what waits for your answer now goes on too"),
            (SETTINGS, "As in Settings", ""),
            (OPEN, in_settings, "Settings"),
        )
        if ended := told.get("ended"):
            rows = ((BACK, "Ask as before", _whom(ended["reach"])), *rows)
        return [
            {
                "label": say(label),
                "detail": say(about) if about else "",
                "value": value,
                "current": value == chosen,
            }
            for value, label, about in rows
        ]

    async def load(self, entry: "Entry") -> None:
        cid, server = entry.creature.creature_id, self._server
        try:
            if server is None:
                self._told[cid] = await asking_of(self._service, cid)
            else:
                self._told[cid] = await server.asking(cid)
        except Exception as exc:
            logger.debug("asking not read", error=str(exc))
            self._told[cid] = _UNKNOWN

    def look(self, entry: "Entry") -> None:
        """Reads it in the background, once at a time."""
        cid = entry.creature.creature_id
        if cid not in self._loading:
            self._loading.add(cid)
            self._shell.spawn(self._look(entry))

    async def _look(self, entry: "Entry") -> None:
        await self.load(entry)
        self._loading.discard(entry.creature.creature_id)
        self._shell.refresh()

    async def open(self, entry: "Entry") -> None:
        """The choice, in a list."""
        notify, name = self._shell.app.notify, entry.view.name
        await self.load(entry)
        items = self.choices(entry)
        if not items:
            notify(say("{name} cannot ask before it changes something", name=name))
            return
        title = (
            f"{say('Before {name} changes something', name=name)} · {self.words(entry)}"
        )
        title = one_line(title, self._shell.size[0] - 4)
        picked = await self._shell.panel(Picker(items=items, title=title))
        if picked:
            await self.choose(entry, str(picked))

    def ended(self, view: "CreatureView", question: str, reach: str) -> None:
        """The user answered ``question`` with "never ask again": says once whose creatures
        that is about, and how to take it back."""
        self.forget()
        for entry in self._shell.entries.values():
            if entry.view is view:
                self._told[entry.creature.creature_id] = {
                    "asks": False,
                    "whose": SETTINGS,
                    "settings": False,
                    "ended": {"question": question, "reach": reach},
                }
        text = f"{_whom(reach)} · ctrl+k: {say('Ask as before')}"
        view.render("notice", text, "muted", None)

    async def choose(self, entry: "Entry", choice: str) -> None:
        if choice == OPEN:
            self._shell.settings.show_asking()
            return
        cid, server = entry.creature.creature_id, self._server
        notify = self._shell.app.notify
        try:
            if choice == BACK:
                await self._go_back(cid)
            elif server is None:
                self._told[cid] = await choose_asking(self._service, cid, choice)
            else:
                self._told[cid] = await server.choose_asking(cid, choice)
        except Exception as exc:
            logger.warning("asking not changed", error=str(exc))
            notify(one_line(reason_of(exc), 300), "error")
            return
        said = f"{entry.view.name}: {self.words(entry)}"
        notify(say("asks again, as before") if choice == BACK else said, "success")
        self._shell.chrome.pages.settings.reload()
        self._shell.refresh()

    async def _go_back(self, cid: str) -> None:
        question, server = self._told[cid]["ended"]["question"], self._server
        self.forget()
        if server is None:
            self._told[cid] = await ask_as_before(self._service, cid, question)
        else:
            self._told[cid] = await server.ask_as_before(cid, question)

    @property
    def _server(self) -> Any:
        return getattr(self._shell.engine, "remote_service", None)

    @property
    def _service(self) -> LocalTerrariumService:
        return LocalTerrariumService(self._shell.engine)


def _whom(reach: str) -> str:
    """Whose creatures no longer ask."""
    return say(
        "Your creatures no longer ask" if reach == MINE else "All of KT no longer asks"
    )
