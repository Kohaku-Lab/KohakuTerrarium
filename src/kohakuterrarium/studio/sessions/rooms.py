"""The rooms of the running sessions, each team as one whatever machines it is on."""

import time
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.terrarium.multi_node.cluster import cluster_groups
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import machines_of

FOUND_LIMIT = 50
# A message that was on its way when its reader was stopped wakes it once more.
_STOPS = 10
# Longer than a turn takes to end.
_STOP_SECONDS = 15.0


async def rooms_of(service: Any) -> dict[str, dict[str, dict[str, Any]]]:
    """Per running session and room its last message and what is new and decided there."""
    answers = await service.node_call_each("rooms.states", soon=True)
    team = {
        member: lead
        for lead, members in cluster_groups(service).items()
        for member in members
    }
    rooms: dict[str, dict[str, dict[str, Any]]] = {}
    for answer in answers.values():
        for graph_id, found in answer.items():
            session = rooms.setdefault(team.get(graph_id, graph_id), {})
            for name, state in found.items():
                session[name] = _fuller(session.get(name), state)
    messages = getattr(service, "messages", None)
    for one in messages.waiting() if messages is not None else ():
        if one.kind != "channel" or not one.waited:
            continue
        graph_id, name = one.target
        if state := rooms.get(team.get(graph_id, graph_id), {}).get(name):
            held = {one.body["message_id"]: [messages.home_of(one)]}
            state["waits_for"] = _together(state.get("waits_for") or {}, held)
    return rooms


def _together(
    one: dict[str, list[str]], other: dict[str, list[str]]
) -> dict[str, list[str]]:
    """The machines that each message waits for, as two sides know it."""
    return {
        message_id: sorted({*one.get(message_id, ()), *other.get(message_id, ())})
        for message_id in {**one, **other}
    }


def _fuller(one: dict[str, Any] | None, other: dict[str, Any]) -> dict[str, Any]:
    """The state of the machine that heard more; of two alike, where more was read."""
    if one is None:
        return other
    if held := _together(one.get("waits_for") or {}, other.get("waits_for") or {}):
        one, other = ({**state, "waits_for": held} for state in (one, other))
    one_at, other_at = ((s["last"] or {}).get("ts", 0.0) for s in (one, other))
    if one_at == other_at:
        return min(one, other, key=lambda state: state["new"])
    return one if one_at > other_at else other


async def _ask(
    service: Any,
    session_id: str,
    name: str,
    *,
    timeout: float = 5.0,
    soon: bool = False,
    **args: Any,
) -> list[Any]:
    """Ask the machines of a team; ``soon``, for what is only read, is as for
    ``node_call_each``."""
    graphs = sorted(record_of(service).team_of(service, session_id))
    homes = machines_of(service, graphs)
    answers = await service.node_call_each(
        name,
        {"graphs": graphs, **args},
        nodes=set(homes.values()) if len(homes) == len(graphs) else None,
        timeout=timeout,
        soon=soon,
    )
    return list(answers.values())


def _newest(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every message once, newest first."""
    by_id = {row["message_id"]: row for row in rows}
    return sorted(by_id.values(), key=lambda row: row["ts"], reverse=True)


async def read_up_to(
    service: Any, session_id: str, room: str, message_id: str = ""
) -> bool:
    """The user has read a room up to a message, or all of it."""
    return any(
        await _ask(service, session_id, "rooms.read", room=room, message_id=message_id)
    )


async def stop_team(service: Any, session_id: str, room: str) -> bool:
    """Stop the members of a room until nobody of them works; whether anybody did.

    They keep what they told each other, and go on with the next message of the user
    or whatever else wakes them.
    """
    for stops in range(_STOPS):
        args = {"room": room, "again": stops > 0}
        if not any(
            await _ask(service, session_id, "rooms.stop", timeout=_STOP_SECONDS, **args)
        ):
            return stops > 0
    return True


async def read_now(
    service: Any, session_id: str, room: str, creatures: list[str] | None = None
) -> list[str]:
    """Have the members of a room, all or those ``creatures``, read now what they would
    read there later; the names of those who had something to read."""
    args = {"room": room, "creatures": creatures}
    answers = await _ask(service, session_id, "rooms.read_now", **args)
    return sorted(name for names in answers for name in names)


async def decisions_in(
    service: Any, session_id: str, room: str
) -> list[dict[str, Any]]:
    """The messages of a room that settled something, newest first."""
    answers = await _ask(service, session_id, "rooms.decisions", soon=True, room=room)
    return _newest(row for rows in answers for row in rows)


async def decide(
    service: Any, session_id: str, room: str, message_id: str, decided: bool
) -> None:
    """Mark a message as a decision, or take the mark away."""
    known = await _ask(
        service,
        session_id,
        "rooms.decide",
        room=room,
        message_id=message_id,
        decided=decided,
        at=time.time(),
    )
    if not any(known):
        raise NotFoundError(f"no message {message_id!r} in channel {room!r}")


async def find_in(
    service: Any, session_id: str, room: str, words: str, limit: int = FOUND_LIMIT
) -> dict[str, Any]:
    """The newest messages with all ``words``, and whether there are ``more``."""
    answers = await _ask(
        service,
        session_id,
        "rooms.find",
        soon=True,
        room=room,
        words=words,
        limit=limit,
    )
    rows = _newest(row for answer in answers for row in answer["messages"])
    more = any(answer["more"] for answer in answers) or len(rows) > limit
    return {"messages": rows[:limit], "more": more}


__all__ = [
    "decide",
    "decisions_in",
    "find_in",
    "read_now",
    "read_up_to",
    "rooms_of",
    "stop_team",
]
