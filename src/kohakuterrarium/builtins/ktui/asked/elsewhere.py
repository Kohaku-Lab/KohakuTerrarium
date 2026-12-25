"""What waits for the user in the other sessions of the server that ktui is attached to.

It is counted with what waits here, and choosing one goes on in its session, with that very
question open; one of a session whose machine is away is asked here, and so is one of a creature
that is made in Studio. The server's list of open sessions is its one source, as for the web page.
"""

import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, NamedTuple
from urllib.parse import quote

from kohakuterrarium.builtins.ktui.asked.from_here import FarDesk, ask_here
from kohakuterrarium.builtins.ktui.commands import run_command
from kohakuterrarium.builtins.ktui.format import (
    generation_line,
    generation_time,
    one_line,
    waited,
)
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
STUDIO, GEMS = "studio", "gem"
DRIVE = "drive:"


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
    """One creature of another session that waits, one question it left open, or a drive
    of it that stopped. ``away_at`` is its machine while that is away."""

    id: str
    creature: str
    text: str
    waits: bool
    asked_at: float | None
    row: dict[str, Any]
    away_at: str = ""

    @property
    def session(self) -> str:
        return _called(self.row)

    @property
    def is_made(self) -> bool:
        """Whether its session is one in which Studio makes a creature."""
        return _kept_by(self.row) == STUDIO

    @property
    def is_asked_here(self) -> bool:
        """Whether the answer is given without going to its session."""
        if self.is_made:
            return not self.id.startswith(DRIVE)
        return bool(self.away_at) and not self.row.get("is_live")

    @property
    def who(self) -> str:
        """The creature as the user knows it: the keeper speaks for the one it makes."""
        return (self.row.get("called") or {}).get(self.creature) or self.creature

    @property
    def side(self) -> str:
        """Which of two generations asks that are compared, else empty."""
        one = self.row.get("generation")
        return generation_line(one) if one else ""

    @property
    def speaker(self) -> str:
        return " · ".join(filter(None, (self.who, self.side)))

    @property
    def then(self) -> str:
        """What there is besides the answer, for one that is made."""
        return say("the rest of the making is on the page") if self.is_made else ""

    def entry(self) -> Entry:
        since = time.time() - self.asked_at if self.asked_at else None
        # a session is often called as the one creature in it
        who = "" if self.who == self.session else self.who
        speaks = " · ".join(filter(None, (who, self.side)))
        about = one_line(": ".join(filter(None, (speaks, self.text))), 120)
        later = self.then
        if machine := self.away_at:
            later = say("{machine} gets the answer once it is back", machine=machine)
        about = " · ".join(filter(None, (about, later)))
        # A long name is cut at its end, and two generations have the same.
        compared = self.row.get("generation")
        when = generation_time(compared) if compared else ""
        return Entry(
            name=" · ".join(filter(None, (when, self.session))),
            about=about,
            kind="" if since is None else waited(max(0.0, since)),
            action=f"far:{self.id}",
            icon="!" if self.waits else "?",
            tone="attention" if self.waits else "accent",
        )


def _called(row: dict[str, Any]) -> str:
    return one_line(str(row.get("title") or row.get("config_name") or row["id"]))


def _kept_by(row: dict[str, Any]) -> str:
    return (row.get("kept_by") or {}).get("kind") or ""


def _asked(row: dict[str, Any]) -> Iterator[Asked]:
    asks = {ask["creature"]: ask for ask in row.get("asks") or ()}
    held = row.get("waiting") or ()
    for name in held:
        ask = asks.get(name) or {}
        item_id = str(ask.get("id") or f"{row['id']}/{name}")
        yield Asked(item_id, name, str(ask.get("text") or ""), True, None, row)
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
        item_id, title = f"{DRIVE}{drive['drive_id']}", str(drive.get("title") or "")
        yield Asked(item_id, str(drive["creature"]), title, False, at, row)


class Elsewhere:
    """``KtuiShell.elsewhere``; empty where ktui runs the session itself."""

    def __init__(self, shell: "KtuiShell") -> None:
        self.shell = shell
        self.items: list[Asked] = []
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
            and _kept_by(row) != GEMS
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
        changed = (items, stopped) != (self.items, self._stopped_here)
        self._stopped_here = stopped
        self.items = items
        self.count = sum(row["to_decide"] for row in rows) - len(held)
        fresh = [one for one in items if one.id not in (self._told or ())]
        if self._told is not None:
            for one in fresh:
                said = (one.session, one.side, one.text)
                self.shell.attention.asked(" · ".join(filter(None, said)))
        self._told = held | {one.id for one in items}
        if changed:
            self.shell.refresh()

    def _asked_here(self, listed: set[str]) -> set[str]:
        """Those of other sessions that stand in the queue here or were answered from it
        just now; one that is not ``listed`` any more has its answer."""
        queue = self.shell.interactions
        held = {p.id for p in queue.items if isinstance(p.router, FarDesk)}
        for over in held - listed:
            queue.supersede(over)
        return {one for one in listed if one in held or queue.sent(one)}

    def stopped(self) -> list[str]:
        """The drives of the session on screen that stopped and need the user."""
        entries = self.shell.entries.values()
        kept = (getattr(entry.creature, "stopped_drives", None) for entry in entries)
        own = [str(row["drive_id"]) for rows in kept for row in rows or ()]
        return own or self._stopped_here

    def find(self, item_id: str) -> Asked | None:
        return next((one for one in self.items if one.id == item_id), None)

    def label(self) -> str:
        return many(self.count, "{n} in another session", "{n} in other sessions")

    async def choose(self) -> None:
        """Go to one of them; the only one at once. A drive that stopped here comes first."""
        if stopped := self.stopped():
            await self.show_drive(stopped[0])
            return
        chosen = self.items[0] if len(self.items) == 1 else None
        if chosen is None:
            listed = [one.entry() for one in self.items]
            hint = say("waiting for you in other sessions")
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
        """Go on in its session, or ask it here; a session that sleeps is resumed by the
        server."""
        shell, row = self.shell, chosen.row
        there = str(row["runtime_id"]) if row.get("is_live") else ""
        saved = str(row.get("saved_name") or row["id"])
        if not (there or chosen.away_at):
            path = f"/api/sessions/{quote(saved, safe='')}/resume"
            there = await shell.starting.session_of(path)
            if not there:
                return
        if chosen.is_asked_here:
            asked = await ask_here(shell, chosen, there or saved)
            self._take(shell.engine.session.ids)
            if asked:
                return
        if there:
            shell.leave_for(Next(there, chosen.creature, "", chosen.id))
        else:
            said = say("{machine} is away", machine=chosen.away_at)
            shell.app.notify(said, "warning")
