"""``alt+g`` and a row of the Settings: getting what opens sounds and videos, on the machine
where the creature runs.
"""

import asyncio
import re
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm

from kohakuterrarium.core.given.part import given_rules
from kohakuterrarium.core.given.played.converter.here import (
    CAN_SET_UP,
    CONVERTER,
    FETCHED,
    INSTALLED,
    NOT_HERE,
    READY,
    SETTING_UP,
)
from kohakuterrarium.terminal.ktui.notices import UNTIL_REPLACED, tell_about
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.settings.kept import MEDIA
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.fetching.errors import FetchError

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

ABOUT = "converter"
ROUTE = "/api/settings/media"
ONLY_PLAIN = "WAV and MP3 are played, and everything where ffmpeg is on the PATH."
_LOOK_SECONDS = 1.0
_AMOUNT = re.compile(r"(\d+) of (\d+) MB")


def used_words(state: dict[str, Any]) -> str:
    """What opens sounds and videos now, for a settings row."""
    if state["status"] == SETTING_UP:
        return say("being downloaded")
    match state["uses"]:
        case "" if state["status"] == CAN_SET_UP:
            return say("not here yet · {size} MB", size=state["size_mb"])
        case "":
            return say(ONLY_PLAIN)
        case kind if kind == FETCHED:
            return say("downloaded")
        case kind if kind == INSTALLED:
            return say("PyAV of this installation")
    return state["program"]


class ConverterOffer:
    """``KtuiShell.converter``."""

    def __init__(self, shell: "KtuiShell") -> None:
        self._shell = shell
        self._running = False

    def is_wanted(self, entry: "Entry") -> bool:
        """Whether a file of this conversation was not played, and that can be changed."""
        usage = entry.view.usage
        if self._running or usage.given.get("converts", True):
            return False
        return usage.lacks_converter and usage.given.get("converter_mb", 0) > 0

    async def for_shown(self) -> None:
        """``alt+g``: download it where the creature on screen runs."""
        entry, server = self._shell.focused, self._server
        given = entry.view.usage.given
        if given.get("converts", True):
            self._say(say("Sounds and videos are opened already."))
        elif not given.get("converter_mb"):
            self._say(say(ONLY_PLAIN))
        else:
            node = server.home_of(entry.creature.creature_id) if server else ""
            await self.fetch(node)

    async def settle(self) -> None:
        """The row of the Settings: get it, or delete what was downloaded."""
        state = self._shell.kept.now(MEDIA)
        if state["status"] == NOT_HERE:
            self._say(say(ONLY_PLAIN))
        elif state["status"] == READY and not state["has_fetched"]:
            self._say(say("Sounds and videos are opened already."))
        elif state["status"] == READY:
            question = say("Delete what opens sounds and videos?")
            if await self._shell.panel(Confirm(question=question)):
                await self._remove()
        else:
            await self.fetch()
        await self._shell.kept.load()

    async def fetch(self, node: str = "") -> None:
        """Download it on ``node``, or where the session runs."""
        if self._running:
            return
        server, name = self._server, self._shell.focused.view.name
        self._running = True
        try:
            self._tell_stage("")
            fault = await (self._ask(server, node) if server else self._load())
        finally:
            self._running = False
        if fault:
            line = say("Not downloaded: {why} What has arrived is kept.", why=fault)
            self._say(line, "error")
            return
        self._say(
            say(
                "Sounds and videos are opened now. {name} gets what you gave it with your "
                "next message; /regen has the last one answered again.",
                name=name,
            ),
            "success",
        )

    @property
    def _server(self) -> Any:
        engine = self._shell.engine
        return engine.session if getattr(engine, "keeps_running", False) else None

    async def _load(self) -> str:
        """Download it on this computer; what went wrong."""
        try:
            await CONVERTER.set_up(self._tell_stage)
        except FetchError as exc:
            return f"{str(exc).rstrip('.')}."
        self._take_rules()
        return ""

    async def _ask(self, server: Any, node: str) -> str:
        """Have the server download it on ``node``; what went wrong."""
        where = {"node": node} if node else {}
        try:
            state = await server.post(f"{ROUTE}/set-up", params=where)
            while state["status"] == SETTING_UP:
                self._tell_stage(state["stage"])
                await asyncio.sleep(_LOOK_SECONDS)
                state = await server.get(ROUTE, **where)
        except RemoteError as exc:
            return f"{exc}"
        return f"{state['fault']}." if state["fault"] else ""

    async def _remove(self) -> None:
        if self._server is None:
            await CONVERTER.remove()
            self._take_rules()
            return
        try:
            await self._server.delete(f"{ROUTE}/converter")
        except RemoteError as exc:
            self._say(str(exc), "error")

    def _take_rules(self) -> None:
        """What the creatures of this process get of files from now on."""
        for entry in self._shell.entries.values():
            entry.view.usage.given = given_rules(entry.agent)
        self._shell.keys.refresh()

    def _tell_stage(self, stage: str) -> None:
        line = say("Downloading what opens sounds and videos")
        if amount := _AMOUNT.search(stage):
            line = f"{line}: {amount[1]} / {amount[2]} MB"
        tell_about(self._shell.app, ABOUT, line, ttl=UNTIL_REPLACED)

    def _say(self, line: str, level: str = "info") -> None:
        tell_about(self._shell.app, ABOUT, line, level, ttl=12.0)


__all__ = ["ConverterOffer", "used_words"]
