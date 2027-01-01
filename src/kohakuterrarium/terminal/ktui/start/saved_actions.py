"""What can be done with one saved session of a list: go on with it, rename, pin, archive or
delete it. The launcher of ``kt`` and ``/sessions`` ask for it, each in its own dialogs.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakutui.ui import Card, Component, Picker, Prompt

from kohakuterrarium.computer.desks import delete_desks_of
from kohakuterrarium.errors import KTError
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.repair.words import UNREADABLE
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import close_owned, open_owned_store
from kohakuterrarium.studio.persistence.deletion import (
    delete_row,
    describe_row,
    session_ids,
)
from kohakuterrarium.studio.persistence.listed.rows import row_in
from kohakuterrarium.studio.persistence.projects import (
    forget_marks,
    mark_sessions,
    session_marks,
)
from kohakuterrarium.studio.persistence.store import session_targets_of
from kohakuterrarium.studio.sessions.deleting import count_desks
from kohakuterrarium.studio.sessions.summary.edit import reindex, set_title
from kohakuterrarium.terminal.ktui.format import (
    literal,
    one_line,
    reason_line,
    size_text,
)
from kohakuterrarium.terminal.ktui.remote import saved as saved_there
from kohakuterrarium.terminal.ktui.remote.server_login import WHY_SECONDS
from kohakuterrarium.terminal.ktui.remote.servers import (
    delete_session,
    mark_session,
    rename_session,
)
from kohakuterrarium.terminal.ktui.start.sessions import (
    damage_in,
    damaged_line,
    session_dir,
    why_not_here,
)
from kohakuterrarium.terminal.ktui.words import reason_of, say

SEP = "|"
# How many of the conversations that go along are named.
NAMED = 4
# The answers to the question that delete, see :func:`_sure_to_delete`.
DELETES = ("keep", "all", "end")


@dataclass(frozen=True)
class Asking:
    """Where the questions are asked and what came of them is told."""

    ask: Callable[[Component], Awaitable[Any]]
    notify: Callable[..., Any]


async def act_on_saved(
    ui: Asking, path: str, called: str, running: list[dict], more: bool
) -> tuple[str, str] | None:
    """Resume, or with ``more`` rename / pin / archive / delete, for one saved session;
    None goes back to the list. A damaged one shows what its file allows. The server
    that runs it, among ``running``, goes on with it, renames and deletes it.
    """
    name = normalize_session_stem(Path(path))
    row = await asyncio.to_thread(row_in, session_dir(), Path(path))
    names = row.names if row else (name,)
    url = there = ""
    for one in running:
        # A copy of a worker's session is named by the id, a file made here by its own name.
        for known in {one["saved_name"], one["session_id"]} & {*names}:
            name, url = known, one["url"]
            there = f"{url}{SEP}{one['session_id']}"
    damage = await asyncio.to_thread(damage_in, path)
    if not (damage or more):
        return await _resumed(ui, path, there)
    marks = await asyncio.to_thread(session_marks, strict=False)
    pinned = not marks.pinned.isdisjoint(names)
    hidden = not marks.hidden.isdisjoint(names)
    items = _what_else(pinned, hidden)
    title = say("Session {name}", name=called)
    if damage:
        title = damaged_line(path, damage)
        items.pop(1)
    if damage == UNREADABLE:
        items.pop(0)
    choice = await ui.ask(Picker(items=items, title=title))
    match choice:
        case "resume":
            return await _resumed(ui, path, there)
        case "rename":
            if title := await _new_title(ui, called):
                await _rename(ui, path, name, title, url)
        case "pinned" | "hidden":
            on = not (pinned if choice == "pinned" else hidden)
            await _mark(ui, names, {choice: on})
        case "delete":
            await delete_asked(ui, name, names, url)
    return None


async def _mark(
    ui: Asking, names: tuple[str, ...], changes: dict[str, bool], url: str = ""
) -> None:
    """Pin the session ``names``, one team, or put it away: for every KT of this computer,
    or for the user whom the server at ``url`` knows."""
    why = None
    try:
        if url:
            why = await mark_session(url, names, changes)
        else:
            await asyncio.to_thread(mark_sessions, names, changes)
    except (OSError, KTError) as exc:
        why = reason_of(exc)
    if why:
        ui.notify(say("not saved: {why}", why=one_line(why, 90)), "error")


def _what_else(pinned: bool, hidden: bool) -> list[dict]:
    return [
        {"label": say("resume"), "value": "resume"},
        {"label": say("rename"), "value": "rename"},
        {"label": say("unpin" if pinned else "pin"), "value": "pinned"},
        {
            "label": say("take out of the archive" if hidden else "archive"),
            "value": "hidden",
        },
        {"label": say("delete"), "value": "delete", "tone": "error"},
        {"label": say("‹ back"), "value": "back"},
    ]


async def _new_title(ui: Asking, called: str) -> str:
    question = say("New title for {name}", name=called)
    return str(await ui.ask(Prompt(question=question)) or "").strip()


async def act_on_listed(
    ui: Asking, url: str, row: saved_there.Row, more: bool
) -> tuple[str, str] | None:
    """:func:`act_on_saved` for a session that the server at ``url`` lists, which does it all."""
    name, called = str(row["name"]), saved_there.called(row)
    choice = "resume"
    if more:
        title = say("Session {name}", name=called)
        items = _what_else(row["pinned"], row["hidden"])
        choice = await ui.ask(Picker(items=items, title=title))
    match choice:
        case "resume":
            session, why = await saved_there.resume(url, row, ui.notify)
            if session:
                return ("attach", f"{url}{SEP}{session}")
            said = say("not started: {why}", why=reason_line(why))
            ui.notify(said, "warning", ttl=WHY_SECONDS)
        case "rename":
            if title := await _new_title(ui, called):
                await _rename(ui, "", name, title, url)
        case "pinned" | "hidden":
            await _mark(ui, saved_there.names_of(row), {choice: not row[choice]}, url)
        case "delete":
            about = await saved_there.deletion_of(url, name)
            desks = int((about or {}).get("desks") or 0)
            chosen = await _sure_to_delete(ui, called, about, desks)
            if chosen not in DELETES:
                return None
            error, _ = await _delete_now(name, (name,), url, chosen)
            if error:
                ui.notify(say("not deleted: {why}", why=one_line(error, 90)), "error")
            else:
                ui.notify("; ".join(_deleted(called, about, chosen)), "success")
    return None


async def _resumed(ui: Asking, path: str, there: str = "") -> tuple[str, str] | None:
    """The answer that goes on with ``path``, in the server that runs it (``there``) or
    here; None when another terminal has it open."""
    if there:
        return ("attach", there)
    if why := await asyncio.to_thread(why_not_here, path):
        ui.notify(why, "warning", ttl=WHY_SECONDS)
        return None
    return ("resume", path)


async def _rename(ui: Asking, path: str, name: str, title: str, url: str) -> None:
    if url:
        if error := await rename_session(url, name, title):
            ui.notify(say("not saved: {why}", why=one_line(error, 90)), "error")
            return
    else:
        store = await open_owned_store(SessionStore, path)
        try:
            await set_title(store, title)
            await reindex(store)
        finally:
            await close_owned(store)
    ui.notify(say("renamed: {title}", title=title), "success")


def _describe(names: tuple[str, ...]) -> tuple[dict | None, set[str]]:
    """What deleting the sessions ``names``, one team, concerns, and their ids (blocking)."""
    about = describe_row(names)
    going = about["names"] if about else names
    return about, {
        one for name in going for one in session_ids(session_targets_of(name))
    }


async def delete_asked(
    ui: Asking, name: str, names: tuple[str, ...] = (), url: str = ""
) -> None:
    """Delete a session once confirmed; its pictures and other files only when chosen.

    ``names`` are the sessions of its team, ``url`` the server that runs it.
    """
    names = names or (name,)
    about, sessions = await asyncio.to_thread(_describe, names)
    desks = await count_desks(sessions) if about else 0
    choice = await _sure_to_delete(ui, name, about, desks)
    if choice in DELETES:
        error, stay = await _delete_now(name, names, url, choice)
        if error:
            ui.notify(say("not deleted: {why}", why=one_line(error, 90)), "error")
            return
        told = _deleted(name, about, choice)
        if stay:
            told.append(say("its files stay"))
        if choice in ("all", "end") and await delete_desks_of(sessions):
            told.append(say("a desktop could not be deleted"))
        ui.notify("; ".join(told), "success")


def _deleted(name: str, about: dict | None, how: str) -> list[str]:
    """What is said once it is deleted, and where it can be brought back."""
    told = [say("deleted {name}", name=name)]
    if (about or {}).get("days") and how != "end":
        told.append(say("it is in “Recently deleted”"))
    return told


async def _sure_to_delete(
    ui: Asking, name: str, about: dict | None, desks: int
) -> str | None:
    """``keep`` or ``all`` when the session is to be deleted, without or with its other
    files and its ``desks``, and ``end`` for good though it could stay a while."""
    if about is None:
        ui.notify(say("{name} is not there any more", name=name), "warning")
        return None
    days = about.get("days") or 0
    lines = [
        (
            say("It can be brought back for {days} days.", days=days)
            if days
            else say("This cannot be undone.")
        )
    ]
    if joined := about.get("joined"):
        lines.append(
            say("What was joined into it goes too: {names}.", names=_some(joined))
        )
    actions = [
        {"id": "keep", "label": say("Delete")},
        {"id": "back", "label": say("Back")},
    ]
    if about["files"] and about["shown_elsewhere"]:
        lines.append(
            say("Another session may show its pictures and other files: they stay.")
        )
    elif about["files"] and days:
        size = size_text(about["bytes"])
        lines.append(
            say(
                "Its pictures, videos and other files go along: {files} ({size}).",
                files=about["files"],
                size=size,
            )
        )
    elif about["files"]:
        size = size_text(about["bytes"])
        lines.append(
            say(
                "Its pictures, videos and other files: {files} ({size}).",
                files=about["files"],
                size=size,
            )
        )
    elif about["node"] and not (days or about["shown_elsewhere"]):
        lines.append(
            say(
                "{node} may have pictures, videos and other files of it.",
                node=literal(about["node"]),
            )
        )
    if desks:
        lines.append(
            say("Its creatures' desktops go with it then: {desks}.", desks=desks)
            if days
            else say("Its creatures' desktops: {desks}.", desks=desks)
        )
    files = (about["files"] or about["node"]) and not about["shown_elsewhere"]
    if (desks or files) and not days:
        actions[0]["label"] = say("Delete, keep these")
        actions.insert(1, {"id": "all", "label": say("Delete with these")})
    if about["pearls"] and not days:
        lines.append(say("Its pearls go with the session; a fork keeps its own."))
    if about["node"] and not days:
        lines.append(
            say(
                "The copy on {node} is deleted when it next connects.",
                node=literal(about["node"]),
            )
        )
    if frees := about.get("frees"):
        lines.append(
            say(
                "The disk is nearly full. Deleting it for good frees {size} at once.",
                size=size_text(frees),
            )
        )
        actions.insert(1, {"id": "end", "label": say("Delete for good")})
    title, body = say("Delete {name}?", name=name), "\n\n".join(lines)
    return await ui.ask(Card(title=title, body=body, actions=actions, default="back"))


def _some(titles: list[str]) -> str:
    """The first few of ``titles``, and how many more there are."""
    more = [f"+{len(titles) - NAMED}"] if len(titles) > NAMED else []
    return ", ".join([*(literal(one_line(one, 40)) for one in titles[:NAMED]), *more])


async def _delete_now(
    name: str, names: tuple[str, ...], url: str, how: str
) -> tuple[str, bool]:
    """Why the session was not deleted, "" when it was, and whether files of it stay;
    ``how`` is one of ``DELETES``."""
    chosen = {"artifacts": how in ("all", "end"), "for_good": how == "end"}
    if url:
        return await delete_session(url, name, **chosen) or "", False
    try:
        done = await asyncio.to_thread(delete_row, names, **chosen)
    except (OSError, KTError) as exc:
        return reason_of(exc), False
    if not any(one.aside for one in done):
        gone = {normalize_session_stem(path) for one in done for path in one.files}
        await asyncio.to_thread(forget_marks, {*names, *gone})
    return "", any(one.artifacts == "kept" for one in done)


__all__ = ["SEP", "Asking", "act_on_listed", "act_on_saved", "delete_asked"]
