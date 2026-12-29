"""The user calls a manager into a channel of any session, and what becomes of that.

A manager is no member of the room. A message of the user that names it with ``@``, or
answers one of its own, reaches it as a letter with what was said there before; it answers
with ``kt_send``. The operations are those of :class:`~.hosts.Hosts` for every kind.
"""

import asyncio
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.core.channel import (
    is_message,
    plain_text,
    quote_of,
    short_id,
)
from kohakuterrarium.errors import KTError
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.studio.manage.letters import LETTER_CHARS
from kohakuterrarium.studio.manage.look import cut, saved_channel
from kohakuterrarium.studio.manage.record.calls import HELD
from kohakuterrarium.studio.manage.views import SessionView, sessions
from kohakuterrarium.terrarium.attention.named import names_in
from kohakuterrarium.terrarium.attention.outside import outside_id
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How a line of a place with others in it marks the words of the user.
YOUR_USER = "your user"
# So much of what was said before is given with a call.
BEFORE = 10
BEFORE_CHARS = 300
# So far back the message that the user answers is looked for in a saved copy.
LOOK_BACK = 200


def manager_id(kind: str, ident: str) -> str:
    """The ``sender_id`` of a manager; ``kind`` as :class:`~.caller.Caller` has it, or
    that of its host."""
    return outside_id(kind.removesuffix("s"), ident)


def _ids(host: Any) -> dict[str, Any]:
    return {manager_id(host.kind, one.id): one for one in host.everyone()}


async def callable_now(host: Any) -> list[dict[str, str]]:
    """Whom the user can call into a room, with the look of each."""
    return [
        {"id": manager_id(host.kind, one.id), "name": one.name, "look": one.look}
        for one in host.living()
    ]


async def _view(host: Any, session_id: str) -> SessionView | None:
    views = await sessions(host.service, only=[session_id])
    return next((one for one in views if session_id in one.graphs), None)


async def named(host: Any, *, session_id: str, text: str) -> dict[str, str]:
    """The managers that ``text`` calls, name by id; a member of that name is meant itself."""
    there = _ids(host)
    if not there or (view := await _view(host, session_id)) is None:
        return {}
    members = {name for one in view.members for name in (one.name, *one.aliases)}
    names = [one.name for one in there.values()]
    called, _others = names_in(text, [*members, *names])
    taken = {name.casefold() for name in members}
    return {
        ident: one.name
        for ident, one in there.items()
        if one.name in called and one.name.casefold() not in taken
    }


async def call(
    host: Any,
    *,
    session_id: str,
    channel: str,
    message: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]] | None,
    ids: Collection[str],
) -> list[str]:
    """Hand ``message`` of the user to those of ``ids`` and to whom it answers.

    ``rows`` is what was said in the channel up to it, ``None`` where only a copy of the
    session can tell. Returns the ids of those who have it.
    """
    there = _ids(host)
    if not there or (view := await _view(host, session_id)) is None:
        return []
    message = dict(message)
    if rows is None:
        rows = await asyncio.to_thread(_from_copy, view.path, channel)
    if message.get("reply_to") and not message.get("quote"):
        wanted = message["reply_to"]
        answered = (row for row in rows if is_message(row.get("message_id"), wanted))
        if (row := next(answered, None)) is not None:
            message["quote"] = quote_of(dict(row))
    wanted_ids = {*ids, (message.get("quote") or {}).get("sender_id")}
    reached = [ident for ident in there if ident in wanted_ids]
    for ident in reached:
        there[ident].hear(_letter(view, channel, message, rows, ident))
    return reached


def _from_copy(path: str, channel: str) -> list[dict[str, Any]]:
    try:
        return saved_channel(Path(path), channel, LOOK_BACK) if path else []
    except (KTError, OSError) as exc:
        logger.warning("What was said in a room is not known", error=str(exc))
        return []


def _letter(
    view: SessionView,
    channel: str,
    message: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    reader: str,
) -> dict[str, Any]:
    """The news of a call, with what was said since the last words of ``reader`` there."""
    room = f"{view.word}/#{channel}"
    ids = [row.get("message_id") for row in rows]
    at = ids.index(message["message_id"]) if message["message_id"] in ids else len(ids)
    before = list(rows[:at])
    own = [n for n, row in enumerate(before, 1) if row.get("sender_id") == reader]
    since = before[own[-1] if own else 0 :]
    lines = [f"  {_line(row, BEFORE_CHARS)}" for row in since[-BEFORE:]]
    if len(since) > BEFORE:
        lines.insert(0, f'  (more before: kt_look(at="{room}"))')
    asked = _line(message, LETTER_CHARS, to_reader=True)
    return {
        "kind": "message",
        "wake": True,
        "by_user": True,
        "room": True,
        "place": room,
        "session": room,
        "title": "",
        "path": view.path,
        "channel": channel,
        "message": message["message_id"],
        "creature": message.get("sender") or "",
        "text": "\n".join([*lines, asked]),
        "asked_by": [message.get("sender") or ""],
        "asked": asked,
    }


def _line(row: Mapping[str, Any], chars: int, *, to_reader: bool = False) -> str:
    """A message as one line; round brackets after a name are only of KT."""
    who = str(row.get("sender") or "").translate(str.maketrans("()", "[]"))
    marks = [] if row.get("sender_id") else [YOUR_USER]
    marks += ["to you"] if to_reader else []
    head = f"{who} ({', '.join(marks)})" if marks else who
    head += f", id {short_id(str(row.get('message_id') or ''))}"
    if quote := row.get("quote"):
        head += f', answers {quote["sender"]} "{cut(quote["text"], 60)}"'
    text = plain_text(row.get("content"))
    return f"{head}: {text[:chars] if to_reader else cut(text, chars)}"


async def calls(host: Any) -> list[dict[str, Any]]:
    """What became of the calls whose room says something of it.

    Each has the ids of the graphs of its session, its ``channel`` and ``message``, the
    manager as ``id`` and ``name``, and what :meth:`Reader.calls` tells.
    """
    found = [
        {**told, "id": ident, "name": one.name}
        for ident, one in _ids(host).items()
        for told in one.calls()
    ]
    if not found:
        return []
    paths = {one["path"] for one in found}
    views = {
        lasting_path(one.path): one for one in await sessions(host.service, only=paths)
    }
    shown = []
    for one in found:
        view = views.get(lasting_path(one.pop("path")))
        if view is None:
            continue
        if one["state"] == HELD:
            # Those that are back have the answer.
            away = {member.machine for member in view.members if member.away}
            one["machines"] = [name for name in one["machines"] if name in away]
            if not one["machines"]:
                continue
        shown.append({**one, "graphs": sorted(view.graphs)})
    return shown


__all__ = ["YOUR_USER", "call", "callable_now", "calls", "manager_id", "named"]
