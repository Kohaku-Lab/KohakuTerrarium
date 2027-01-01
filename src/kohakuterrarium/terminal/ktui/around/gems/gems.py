"""The Gems of this KT (``/gems``, ctrl+k): the list, and what can be done with one."""

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm, Picker

from kohakuterrarium.terminal.ktui.around.gems import setup
from kohakuterrarium.terminal.ktui.around.gems import work
from kohakuterrarium.terminal.ktui.around.gems.chat import Chat, bots_text
from kohakuterrarium.terminal.ktui.around.gems.telling import (
    ELSEWHERE,
    diary_text,
    sessions_of,
    standing,
    used_text,
)
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.view.signs import ASKS
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

GEMS = "/api/gems"
NEW = "new"
WAKES = 30
# what stands in the place of an entry of the menu once it was done
OPPOSITE = {"rest": "end", "end": "rest"}
ABOUT = (
    "your assistant: there when you write, remembers what matters, and looks in by "
    "itself"
)


class Gems:
    """``KtuiShell.gems``."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.chat = Chat(shell)

    async def open(self, name: str = "") -> None:
        """The one called ``name``, else the list of all and a way to a new one."""
        try:
            chosen = await self._named(name) if name else await self._choose()
            if chosen == NEW:
                chosen = await setup.new(self.shell)
            if chosen:
                await self._look_after(chosen)
        except RemoteError as exc:
            self.shell.kt.refused(exc)

    async def new(self) -> None:
        """Set one up, then what can be done with it."""
        try:
            if made := await setup.new(self.shell):
                await self._look_after(made)
        except RemoteError as exc:
            self.shell.kt.refused(exc)

    async def _named(self, name: str) -> str:
        gems = await self.shell.kt.get(GEMS)
        for gem in gems:
            if name.casefold() in (gem["id"].casefold(), gem["name"].casefold()):
                return gem["id"]
        return await self._choose()

    async def _choose(self) -> str:
        async def listed() -> list[Entry]:
            gems = await self.shell.kt.get(GEMS)
            return [
                *map(_entry, gems),
                Entry(say("Set up a Gems"), say(ABOUT), action=NEW, icon="+"),
            ]

        hint, reading = say("Gems · which one?"), say("reading…")
        return await self.shell.palette.pick(hint, reading, listed) or ""

    async def _look_after(self, gem_id: str) -> None:
        """What can be done with one, again and again until the menu is closed."""
        shell, kt = self.shell, self.shell.kt
        at = f"{GEMS}/{named(gem_id)}"
        last, month = "", None
        while True:
            gem = await kt.get(at)
            if gem["state"] == ELSEWHERE:
                there = "This Gems lives in another KT that runs on this computer. Look there."
                shell.app.notify(say(there), "info")
                return
            chat = await kt.get(f"{at}/chat")
            rows = _menu(gem, bots_text(chat))
            for row in rows:
                row["current"] = row["value"] == last
            if month is None:
                month = await setup.month_of(shell, gem)
            title = " · ".join(filter(None, (gem["name"], standing(gem), month)))
            picked = await shell.panel(Picker(items=rows, title=title, max_visible=12))
            if not picked or not await self._do(str(picked), gem, at):
                return
            last = OPPOSITE.get(str(picked), str(picked))
            if picked == "settings":
                month = None

    async def _do(self, what: str, gem: dict[str, Any], at: str) -> bool:
        """Does it; whether the menu comes back."""
        shell, kt, name = self.shell, self.shell.kt, gem["name"]
        steps: dict[str, Callable[[], Awaitable[Any]]] = {
            "list": lambda: work.keep(shell, name, f"{at}/work"),
            "chat": lambda: self.chat.open(name, f"{at}/chat"),
            "settings": lambda: setup.change(shell, gem, at),
        }
        match what:
            case "talk":
                opened = await kt.post(f"{at}/open")
                await kt.attach(opened["session_id"])
                return False
            case "diary":
                return await self._diary(gem, at)
            case "wake":
                await kt.post(f"{at}/wake")
                shell.app.notify(say("{name} is waking up now.", name=name), "success")
            case "rest" | "end":
                now = await kt.post(f"{at}/rest", {"end": what == "end"})
                shell.app.notify(f"{name} · {standing(now)}", "success")
            case "remove":
                return not await self._remove(name, at)
            case _:
                await steps[what]()
        return True

    async def _diary(self, gem: dict[str, Any], at: str) -> bool:
        """What it did and told; the results in it count as seen. False when a session was
        opened from it."""
        kt = self.shell.kt
        results = await kt.get(f"{at}/results")
        unopened = {one["id"] for one in results if not one["opened"]}
        used = await kt.get(f"{at}/used")
        limit = WAKES
        while True:
            page = await kt.get(f"{at}/diary", limit=limit)
            entries = page["entries"]
            text = diary_text(entries, unopened) or say(_no_entries(gem))
            sessions = sessions_of(entries)
            keys = {"s": "its sessions"} if sessions else {}
            if page["more"]:
                keys["o"] = "older"
            title = say("Diary of {name}", name=gem["name"])
            opened = read(self.shell, title, f"{used_text(used)}\n\n{text}", keys)
            for result in unopened:
                await kt.post(f"{at}/results/{named(result)}/opened")
            match await opened:
                case "o":
                    limit = min(limit * 4, 500)
                case "s":
                    if await self._session(sessions):
                        return False
                case _:
                    return True

    async def _session(self, sessions: dict[str, str]) -> bool:
        """One of the sessions it started, to look at."""
        items = [{"label": title, "value": sid} for sid, title in sessions.items()]
        title = say("Sessions it started")
        picked = await self.shell.panel(Picker(items=items, title=title))
        if picked:
            await self.shell.kt.open_saved(str(picked))
        return bool(picked)

    async def _remove(self, name: str, at: str) -> bool:
        question = say("Remove {name}?", name=name)
        stays = say("Its diary and list go. Every session stays.")
        if not await self.shell.panel(Confirm(question=f"{question} {stays}")):
            return False
        await self.shell.kt.delete(at)
        self.shell.app.notify(say("Removed: {name}", name=name), "success")
        return True


def _no_entries(gem: dict[str, Any]) -> str:
    if gem["state"] == "working":
        return "It is awake for the first time and will say hello."
    return "Nothing yet."


def _entry(gem: dict[str, Any]) -> Entry:
    news = gem.get("unopened_results") or 0
    return Entry(
        name=gem["name"],
        about=standing(gem),
        kind=say("{n} new", n=news) if news else "Gems",
        action=gem["id"],
        icon=ASKS if gem["questions"] else "◆",
        tone="attention" if gem["questions"] else None,
        words=gem.get("purpose") or "",
    )


def _menu(gem: dict[str, Any], bots: str) -> list[dict[str, Any]]:
    news, resting = gem["unopened_results"], bool(gem["rest_until"])
    open_ones = gem["open_entries"]
    rows = [
        ("talk", "Talk", say("in its own session")),
        ("diary", "Diary", say("{n} new", n=news) if news else say(_DIARY)),
        ("list", "List", say("{n} open", n=open_ones) if open_ones else say(_LIST)),
        ("wake", "Wake now", ""),
        ("end", "End the rest", "") if resting else ("rest", "Rest today", say(_REST)),
        ("chat", "Chat apps", bots or "Discord, Telegram, QQ"),
        ("settings", "Settings", say(_SETTINGS)),
        ("remove", "Let it go", say("Its diary and list go. Every session stays.")),
    ]
    return [
        {"value": value, "label": say(label), "detail": detail or None}
        for value, label, detail in rows
    ]


_DIARY = "what it did and told you"
_LIST = "give it something to do"
_REST = "until tomorrow morning"
_SETTINGS = "name, what it helps with, model, rhythm, times, browser"

__all__ = ["ABOUT", "Gems"]
