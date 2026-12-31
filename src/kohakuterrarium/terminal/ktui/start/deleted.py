"""The deleted sessions that can still come back: bring one back, or end one or all for
good. The launcher of ``kt`` and ``/deleted`` ask for them, each in its own dialogs."""

import asyncio
import time
from typing import Any

from kohakutui.ui import Card, Confirm, Picker

from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.persistence.recently_deleted.days import days_kept
from kohakuterrarium.studio.persistence.recently_deleted.putting import (
    deleted_in,
    find,
    row_of,
)
from kohakuterrarium.studio.sessions.deletion.recently_deleted import (
    bring_back,
    end_for_good,
)
from kohakuterrarium.terminal.ktui.format import age, literal, one_line, size_text
from kohakuterrarium.terminal.ktui.remote.servers import client_of, refusal
from kohakuterrarium.terminal.ktui.start.saved_actions import Asking
from kohakuterrarium.terminal.ktui.start.sessions import session_dir
from kohakuterrarium.terminal.ktui.words import many, reason_of, say
from kohakuterrarium.utils.deferred import deferred_module

httpx = deferred_module("httpx")

TITLE = "Recently deleted"
ALL = "all"
_AT = "/api/sessions/deleted"
_DAY = 24 * 3600

Row = dict[str, Any]


class Deleted:
    """Those of this computer, or with a ``url`` those of the server there."""

    def __init__(self, url: str = "") -> None:
        self._url = url

    async def rows(self) -> list[Row]:
        """The last one first; none from a server that keeps none."""
        if self._url:
            try:
                return (await self._ask("GET", f"{_AT}?limit=10000"))["items"]
            except (KTError, KeyError, TypeError):
                return []
        return await asyncio.to_thread(self._here)

    def _here(self) -> list[Row]:
        days = days_kept()
        return [row_of(one, days) for one in reversed(deleted_in(session_dir()))]

    async def restore(self, row: Row) -> str:
        """Bring it back, and return its name now; raises ``KTError`` or ``OSError`` when
        that does not work."""
        one = row["id"]
        if self._url:
            done = await self._ask("POST", f"{_AT}/restore", {"ids": [one]})
            if done["failed"]:
                raise KTError(done["failed"][0]["error"])
            return next((back["name"] for back in done["restored"]), row["name"])
        (entry,) = await asyncio.to_thread(find, [session_dir()], [one])
        return (await bring_back(None, entry)).get(row["name"], row["name"])

    async def end(self, ids: list[str]) -> list[str]:
        """Delete them for good; the titles of those that are in use and stay."""
        if self._url:
            return (await self._ask("POST", f"{_AT}/delete", {"ids": ids}))["failed"]
        found = await asyncio.to_thread(find, [session_dir()], ids)
        return list((await end_for_good(None, found, session_dir())).held)

    async def _ask(self, method: str, path: str, body: Any = None) -> Any:
        try:
            async with client_of(self._url) as http:
                response = await http.request(method, path, json=body, timeout=120)
        except httpx.HTTPError as exc:
            raise KTError(str(exc) or type(exc).__name__) from exc
        if response.is_error:
            raise KTError(refusal(response))
        return response.json()


def called(row: Row) -> str:
    return one_line(row["title"] or row["config"] or row["name"], 60)


def about(row: Row) -> str:
    """When it was deleted, how long it stays and what it takes."""
    now = time.time()
    left = max(0, int((row["until"] - now + _DAY - 1) // _DAY))
    said = [
        say("deleted {ago}", ago=age(max(0.0, now - row["deleted_at"]))),
        many(left, "1 day left", "{n} days left"),
        size_text(row["bytes"]),
    ]
    return " · ".join(said)


async def show_deleted(ui: Asking, url: str = "") -> None:
    """The list of them, until it is closed or empty."""
    deleted = Deleted(url)
    rows = await deleted.rows()
    if not rows:
        ui.notify(say("Nothing was deleted lately"), "info")
    while rows:
        items = [
            {"label": called(row), "detail": about(row), "value": row["id"]}
            for row in rows
        ]
        items.append(
            {"label": say("Delete all for good"), "value": ALL, "tone": "error"}
        )
        picked = await ui.ask(Picker(items=items, title=say(TITLE), max_visible=12))
        if not picked:
            return
        try:
            if picked == ALL:
                await _end(ui, deleted, rows)
            elif row := next((one for one in rows if one["id"] == picked), None):
                await _act(ui, deleted, row)
        except (OSError, KTError) as exc:
            why = one_line(reason_of(exc), 90)
            ui.notify(say("not done: {why}", why=why), "error")
        rows = await deleted.rows()


async def _act(ui: Asking, deleted: Deleted, row: Row) -> None:
    actions = [
        {"id": "back", "label": say("Bring back")},
        {"id": "end", "label": say("Delete for good")},
        {"id": "leave", "label": say("Back")},
    ]
    card = Card(
        title=literal(called(row)), body=about(row), actions=actions, default="back"
    )
    match await ui.ask(card):
        case "back":
            now = await deleted.restore(row)
            told = say("{name} is back", name=called(row))
            if now != row["name"]:
                told += "; " + say(
                    "another session has its old name, so it is {name} now", name=now
                )
            ui.notify(told, "success")
        case "end":
            await _end(ui, deleted, [row])


async def _end(ui: Asking, deleted: Deleted, rows: list[Row]) -> None:
    question = many(
        len(rows),
        "Delete it for good? Then it cannot be brought back.",
        "Delete these {n} sessions for good? Then they cannot be brought back.",
    )
    if not await ui.ask(Confirm(question=question)):
        return
    if held := await deleted.end([row["id"] for row in rows]):
        ui.notify(say("in use, stays: {names}", names=", ".join(held)), "warning")
    else:
        ui.notify(say("deleted for good"), "success")


__all__ = ["TITLE", "Deleted", "show_deleted"]
