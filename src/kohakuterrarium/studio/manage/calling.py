"""What the server does with a room: the user calls managers there and sees what came of it.

``managers`` are those of every kind that the account has, asked by the operations of
:mod:`~kohakuterrarium.studio.manage.rooms`.
"""

import asyncio
from collections.abc import Sequence
from typing import Any, Protocol

from kohakuterrarium.core.channel import generate_message_id, plain_text
from kohakuterrarium.studio.manage.record.calls import BEFORE_CHARS, LOOK_BACK
from kohakuterrarium.studio.node.sessions.news import tell_asked
from kohakuterrarium.studio.sessions import topology
from kohakuterrarium.studio.sessions.rooms import rooms_of
from kohakuterrarium.terrarium.service.dto import SentToChannel
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

USER = "human"
_UNKNOWN = {
    "last": None,
    "new": 0,
    "first_new": "",
    "to_you": 0,
    "decisions": 0,
    "decided_last": "",
}


class Managers(Protocol):
    """The managers of one kind of an account."""

    async def ask(self, name: str, /, **args: Any) -> Any:
        """Run an operation of theirs."""


async def send(
    service: Any,
    managers: Sequence[Managers],
    session_id: str,
    channel: str,
    content: str | list[dict[str, Any]],
    sender: str = USER,
    *,
    message_id: str = "",
    reply_to: str | None = None,
) -> SentToChannel:
    """Send words of the user to a channel, and hand them to the managers they call.

    The same ``message_id`` again calls nobody twice.
    """
    managers = managers if sender == USER else ()
    message_id, text = message_id or generate_message_id(), plain_text(content)
    called: dict[str, str] = {}
    if "@" in text:
        for some in managers:
            called |= await some.ask("named", session_id=session_id, text=text)
    sent = await topology.send_to_channel(
        service,
        session_id,
        channel,
        content,
        sender,
        message_id=message_id,
        reply_to=reply_to,
        outside=called,
    )
    if not managers or not (called or reply_to):
        return sent
    message = {
        "message_id": sent.message_id,
        "sender": sender,
        "content": text,
        "reply_to": reply_to,
    }
    try:
        rows = await service.channel_history(
            session_id, channel, limit=LOOK_BACK, recorded=True
        )
    except Exception as exc:  # noqa: BLE001 - its machine is away: a copy tells it
        logger.debug("A room is read from its copy", error=str(exc))
        rows = None
    itself = next((r for r in rows or () if r["message_id"] == sent.message_id), {})
    message["quote"] = itself.get("quote")
    brief = None if rows is None else [_brief(row) for row in rows]
    reached: list[str] = []
    for some in managers:
        reached += await some.ask(
            "call",
            session_id=session_id,
            channel=channel,
            message=message,
            rows=brief,
            ids=list(called),
        )
    if reached:
        tell_asked(service)
    return sent


def _brief(row: dict[str, Any]) -> dict[str, Any]:
    """What a letter tells of an earlier message, without its pictures and files."""
    kept = {key: row.get(key) for key in ("message_id", "sender", "sender_id", "quote")}
    return {**kept, "content": plain_text(row.get("content"))[: BEFORE_CHARS + 1]}


async def rooms(
    service: Any, managers: Sequence[Managers]
) -> dict[str, dict[str, dict[str, Any]]]:
    """:func:`rooms_of`, each room with whom the user can call into it as ``callable``,
    and as ``called`` what became of the calls there that it says something of."""
    found, *answers = await asyncio.gather(
        rooms_of(service),
        *(some.ask(name) for name in ("callable", "calls") for some in managers),
        return_exceptions=True,
    )
    if isinstance(found, BaseException):
        raise found
    told = []
    for answer in answers:
        if isinstance(answer, BaseException):
            logger.warning("Managers not asked about rooms", error=str(answer))
        told.append([] if isinstance(answer, BaseException) else answer)
    there = [one for some in told[: len(managers)] for one in some]
    calls = [one for some in told[len(managers) :] for one in some]
    for state in (state for session in found.values() for state in session.values()):
        state["callable"], state["called"] = there, []
    for one in calls:
        graphs, room = one.pop("graphs"), one["channel"]
        known = [graph for graph in graphs if room in found.get(graph, {})]
        for graph in known[:1] or graphs:
            rooms_there = found.setdefault(graph, {})
            # Of a room whose machine is away nothing else is known.
            state = rooms_there.setdefault(room, _UNKNOWN | {"callable": there})
            state["called"] = [*state.get("called", ()), one]
    return found


__all__ = ["Managers", "rooms", "send"]
