"""What waits for the user in the other sessions of the server that ktui is attached to.

It is counted with what waits here, and choosing one goes on in its session, with that very
question open; one of a session whose machine is away is asked here. What a restart of KT cut
off, in the session on screen too, goes on from here. The server's list of open sessions is its
one source, as for the web page.
"""

import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, NamedTuple
from urllib.parse import quote

from kohakuterrarium.builtins.ktui.asked.while_away import LaterDesk, ask_here
from kohakuterrarium.builtins.ktui.commands import run_command
from kohakuterrarium.builtins.ktui.format import one_line, reason_line, waited
from kohakuterrarium.builtins.ktui.interactions import away_at
from kohakuterrarium.builtins.ktui.palette.entry import Entry
from kohakuterrarium.builtins.ktui.remote_errors import RemoteError
from kohakuterrarium.builtins.ktui.words import many, say
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.remote import RemoteSession
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

OPEN = "/api/sessions/open"


class CameFrom(NamedTuple):
    """The session that ktui showed before, what it is called and the creature on screen."""

    session_id: str
    called: str
    creature: str


class Next(NamedTuple):
    """Where an attached ktui goes on: the creature to show, what stands in the input box
    there and the question to open."""

    session_id: str
    creature: str = ""
    draft: str = ""
    question: str = ""
    came_from: "CameFrom | None" = None


@dataclass(frozen=True)
class Asked:
    """One creature of another session that waits, one question it left open, a drive of it
    that stopped, or the creatures of a session that a restart cut off, with the id of that
    as ``cut_off``. ``away_at`` is its machine while that is away."""

    id: str
    creature: str
    text: str
    waits: bool
    asked_at: float | None
    row: dict[str, Any]
    away_at: str = ""
    cut_off: str = ""

    @property
    def session(self) -> str:
        return _called(self.row)

    @property
    def news(self) -> str:
        """What the user is told of once: a restart is one thing for all sessions."""
        return self.cut_off or self.id

    def entry(self) -> Entry:
        since = time.time() - self.asked_at if self.asked_at else None
        # a session is often called as the one creature in it
        who = "" if self.creature == self.session else f"{self.creature}: "
        about = one_line(f"{who}{self.text}".rstrip(": "), 120)
        if machine := self.away_at:
            later = say("{machine} gets the answer once it is back", machine=machine)
            about = f"{about} · {later}"
        return Entry(
            name=self.session,
            about=about,
            kind="" if since is None else waited(max(0.0, since)),
            action=f"far:{self.id}",
            icon="!" if self.waits else "?",
            tone="attention" if self.waits else "accent",
        )


def _called(row: dict[str, Any]) -> str:
    return one_line(str(row.get("title") or row.get("config_name") or row["id"]))


def _asked(row: dict[str, Any]) -> Iterator[Asked]:
    asks = {ask["creature"]: ask for ask in row.get("asks") or ()}
    held = row.get("waiting") or ()
    for name in held:
        ask = asks.get(name) or {}
        item_id = str(ask.get("id") or f"{row['id']}/{name}")
        yield Asked(item_id, name, str(ask.get("text") or ""), True, None, row)
    yield from _cut_off(row)
    for one in row.get("questions") or ():
        name = str(one.get("creature") or "")
        if one.get("wait") and name in held:
            continue
        text, at = str(one.get("text") or ""), one.get("asked_at")
        machine = str(one.get("away_at") or "")
        # Others go on without it, or their session sleeps.
        waits = bool(machine and one.get("wait"))
        yield Asked(str(one["id"]), name, text, waits, at, row, machine)
    for drive in row.get("stopped_drives") or ():
        at = datetime.fromisoformat(drive["at"]).timestamp()
        item_id, title = f"drive:{drive['drive_id']}", str(drive.get("title") or "")
        yield Asked(item_id, str(drive["creature"]), title, False, at, row)


def _cut_off(row: dict[str, Any]) -> Iterator[Asked]:
    """What each restart cut off in the session of ``row``."""
    called = row.get("called") or {}
    for one in row.get("cut_off") or ():
        names = ", ".join(called.get(name) or name for name in one["creatures"])
        text = say("cut off when KT restarted. Continue?")
        item_id = f"{one['id']}@{row['id']}"
        yield Asked(item_id, names, text, True, one.get("at"), row, cut_off=one["id"])


def _told_of(news: list[Asked]) -> str:
    """The one line for all of ``news``: a thing, or what one restart did in each session."""
    if len(news) > 1:
        return say("{n} sessions were cut off when KT restarted", n=len(news))
    return f"{news[0].session} · {news[0].text}"


class Elsewhere:
    """``KtuiShell.elsewhere``; empty where ktui runs the session itself."""

    def __init__(self, shell: "KtuiShell") -> None:
        self.shell = shell
        self.items: list[Asked] = []
        # what a restart cut off in the session on screen
        self.cut_off: list[Asked] = []
        self.count = 0
        # what the session on screen is called there
        self.called = ""
        # the drives of the session on screen that stopped, by the server
        self._stopped_here: list[str] = []
        self._rows: dict[str, dict[str, Any]] = {}
        # stands for the list of the server that the rows are
        self._mark = ""
        # what was there already when ktui came is no news
        self._told: set[str] | None = None

    async def look(self, session: "RemoteSession") -> None:
        """Take in what changed in the server's list."""
        try:
            news = await session.get(OPEN, since=self._mark)
        except RemoteError as exc:
            logger.debug("other sessions not read", error=str(exc))
            return
        kept = {} if news["whole"] else self._rows
        gone = set(news["gone"])
        kept = {key: row for key, row in kept.items() if key not in gone}
        self._rows = {**kept, **{row["id"]: row for row in news["rows"]}}
        self._mark = news["mark"]
        self._take(session.ids)
        await self._look_here(session)

    async def _look_here(self, session: "RemoteSession") -> None:
        """Take those of machines that are away out of the queue which were answered on
        another device: the server holds the answer."""
        rows = [r for r in self._rows.values() if r["runtime_id"] in session.ids]
        listed = {one["id"] for row in rows for one in row.get("questions") or ()}
        for entry in tuple(self.shell.entries.values()):
            waiting = [p for p in self.shell.interactions.items if p.view is entry.view]
            if all(not away_at(p) or p.id in listed for p in waiting):
                continue
            try:
                answered = await session.answers_held(entry.creature)
            except RemoteError as exc:
                logger.debug("answers not read", error=str(exc))
                continue
            self.shell.interactions.answered_already(entry.view, answered)

    def _take(self, here: set[str]) -> None:
        # the questions of a Gems stand in the queue of ktui itself
        rows = [
            row
            for row in self._rows.values()
            if row.get("to_decide")
            and not row.get("kept_by")
            and row.get("runtime_id") not in here
        ]
        items = [one for row in rows for one in _asked(row)]
        held = self._asked_here({one.id for one in items})
        items = [one for one in items if one.id not in held]
        items.sort(key=lambda one: not one.waits)
        own = [row for row in self._rows.values() if row.get("runtime_id") in here]
        self.called = next(map(_called, own), "")
        stopped = [
            str(drive["drive_id"])
            for row in own
            for drive in row.get("stopped_drives") or ()
        ]
        cut_off = [one for row in own for one in _cut_off(row)]
        before = (self.items, self._stopped_here, self.cut_off)
        changed = (items, stopped, cut_off) != before
        self.items, self._stopped_here, self.cut_off = items, stopped, cut_off
        self.count = sum(row["to_decide"] for row in rows) - len(held)
        news: dict[str, list[Asked]] = {}
        for one in (*cut_off, *items):
            news.setdefault(one.news, []).append(one)
        if self._told is not None:
            for key in news.keys() - self._told:
                self.shell.attention.asked(_told_of(news[key]))
        self._told = held | news.keys()
        if changed:
            self.shell.refresh()

    def _asked_here(self, listed: set[str]) -> set[str]:
        """Those of other sessions that stand in the queue here; one that is not ``listed``
        any more has its answer."""
        queue = self.shell.interactions
        held = {p.id for p in queue.items if isinstance(p.router, LaterDesk)}
        for over in held - listed:
            queue.supersede(over)
        return held & listed

    def stopped(self) -> list[str]:
        """The drives of the session on screen that stopped and need the user."""
        entries = self.shell.entries.values()
        kept = (getattr(entry.creature, "stopped_drives", None) for entry in entries)
        own = [str(row["drive_id"]) for rows in kept for row in rows or ()]
        return own or self._stopped_here

    @property
    def here(self) -> int:
        """How many things of the session on screen wait beside its questions."""
        return len(self.stopped()) + len(self.cut_off)

    def find(self, item_id: str) -> Asked | None:
        listed = (*self.cut_off, *self.items)
        return next((one for one in listed if one.id == item_id), None)

    def label(self) -> str:
        return many(self.count, "{n} in another session", "{n} in other sessions")

    async def choose(self) -> None:
        """Go to one of them, the only one at once; what was cut off is always listed first.
        A drive that stopped here comes before all."""
        if stopped := self.stopped():
            await self.show_drive(stopped[0])
            return
        found = [*self.cut_off, *self.items]
        chosen = found[0] if len(found) == 1 and not found[0].cut_off else None
        if chosen is None:
            listed = [one.entry() for one in found]
            hint = "needs you" if self.cut_off else "waiting for you in other sessions"
            hint = say(hint)
            action = await self.shell.palette.pick(hint, hint, lambda: listed)
            chosen = self.find((action or "").partition(":")[2])
        if chosen is not None:
            await self.go(chosen)

    async def show_drive(self, drive_id: str) -> None:
        """Where the user decides about it: the Work page, inline the list of drives."""
        shell = self.shell
        await shell.mounted.wait()
        if shell.mode == "fullscreen":
            await shell.chrome.drives.fresh()
            shell.chrome.choose(f"drive:{drive_id}")
        else:
            await run_command(shell, "/drives")

    async def go(self, chosen: Asked) -> None:
        """Go on in its session; one that sleeps is resumed by the server. Creatures that
        were cut off go on where they are, and ktui stays here."""
        shell, row = self.shell, chosen.row
        if chosen.cut_off:
            await self._continue(chosen)
            return
        if row.get("is_live"):
            there = Next(str(row["runtime_id"]), chosen.creature, "", chosen.id)
            shell.leave_for(there)
            return
        if chosen.away_at:
            await ask_here(shell, chosen)
            self._take(shell.engine.session.ids)
            return
        await shell.starting.in_server(
            _resume(row), creature=chosen.creature, question=chosen.id
        )

    async def _continue(self, chosen: Asked) -> None:
        shell, row = self.shell, chosen.row
        session = shell.engine.session
        there = str(row.get("runtime_id") or "") if row.get("is_live") else ""
        there = there or await shell.starting.opened(_resume(row))
        if not there:
            return
        try:
            await session.post(f"/api/sessions/{there}/go-on", {"id": chosen.cut_off})
        except RemoteError as exc:
            shell.app.notify(reason_line(exc.detail), "error")
        else:
            shell.app.notify(say("goes on: {names}", names=chosen.creature), "info")
        await self.look(session)


def _resume(row: dict[str, Any]) -> str:
    name = quote(str(row.get("saved_name") or row["id"]), safe="")
    return f"/api/sessions/{name}/resume"
