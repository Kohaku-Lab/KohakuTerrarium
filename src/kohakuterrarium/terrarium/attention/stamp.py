"""Marking a channel message with who reads it at once when it is sent."""

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import UNREAD, ChannelMessage, plain_text
from kohakuterrarium.core.config.attention import EVERYONE, NAMED
from kohakuterrarium.terrarium.attention.hearers import Listener, listeners_of
from kohakuterrarium.terrarium.attention.named import EVERYBODY, meant_by, names_in
from kohakuterrarium.terrarium.attention.outside import (
    OUTSIDE,
    is_outside,
    outside_of,
)
from kohakuterrarium.terrarium.attention.rule import ALL, reads_at_once
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.spawn.answer import (
    creator_ids,
    note_heard,
    note_said,
)
from kohakuterrarium.terrarium.tools.hooks import outside_names

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

# In ``ChannelMessage.attention``: whom it names is to be seen by who receives it.
OPEN = "open"


def stamp(
    engine: "Terrarium", graph_id: str, channel: str, message: ChannelMessage
) -> None:
    """Note on ``message`` whom it names and who else reads it at once.

    It says so for a channel that is read in the usual way; how each listener reads the
    channel is applied where it listens. A name that only another machine may know is left
    to that one. The sender is known to have written, to its creator too when that one
    reads it at once, and to those of its own creatures that hear it here.
    """
    sender = engine._creatures.get(message.sender_id or "")
    unread = (message.attention or {}).get(UNREAD)
    if message.attention is None or message.attention.get(OPEN):
        before = (message.attention or {}).get("now")
        message.attention = _attention(engine, graph_id, channel, message)
        if (
            before
            and before != ALL
            and not (message.attention["named"] or OUTSIDE in message.attention)
        ):
            # Whoever sent it knows best who waits for it.
            message.attention["now"] = before
    desk = getattr(sender.agent, "reads_later", None) if sender is not None else None
    if desk is not None:
        unread = sorted(desk.unread_from(channel))
    if unread:
        message.attention[UNREAD] = unread
    if message.sender_id:
        graph = engine._topology.graphs.get(graph_id)
        edges = graph.listen_edges if graph is not None else {}
        hears = {cid for cid, on in edges.items() if channel in on}
        note_heard(engine, message.sender_id, hears)
    if desk is not None:
        desk.wrote_in(channel)
        readers = who_reads_at_once(engine, graph_id, channel, message)
        at_once = {one.id for one in readers}
        note_said(engine, sender, at_once)
        link = getattr(engine, "_broadcast_adapter", None)
        if link is not None:
            link.listeners_changed()


def _attention(
    engine: "Terrarium", graph_id: str, channel: str, message: ChannelMessage
) -> dict[str, Any]:
    listeners = [
        one
        for one in listeners_of(engine, graph_id, channel)
        if one.id != message.sender_id
    ]
    outside = outside_of(message)
    named, others = _named(listeners, message, outside.values())
    if outside:
        # Nobody of the graph is called by it alone.
        marks = {"named": named, "now": [], OUTSIDE: outside}
        return marks | ({OPEN: True} if others and not named else {})
    if named:
        return {"named": named, "now": []}
    if others and any(one.is_unknown for one in listeners):
        return {"named": [], "now": [], OPEN: True}
    if not listeners:
        # Whoever gets it all the same was just coming.
        return {"named": [], "now": [] if others else ALL, OPEN: True}
    if message.sender_id is not None:
        now = _only_one(listeners) or _who_waits(engine, message, listeners)
    elif len(listeners) == 1:
        now = _only_one(listeners)
    else:
        now = [one.id for one in listeners if one.active] or ALL
    # Another machine may have a new listener of that name.
    return {"named": [], "now": now} | ({OPEN: True} if others else {})


def _who_waits(
    engine: "Terrarium", message: ChannelMessage, listeners: list[Listener]
) -> list[str]:
    """The creator of the sender while that one still owes it an answer."""
    sender = engine._creatures.get(message.sender_id)
    if sender is None or not sender.duty.owes:
        return []
    creator = creator_ids(engine, sender)
    return [one.id for one in listeners if one.id in creator]


def who_reads_at_once(
    engine: "Terrarium", graph_id: str, channel: str, message: ChannelMessage
) -> list[Listener]:
    """Those who read a stamped ``message`` at once, without its sender."""
    found = []
    for one in listeners_of(engine, graph_id, channel):
        here = engine._creatures.get(one.id)
        if one.id == message.sender_id or one.is_unknown:
            continue
        if (
            reads_at_once(engine, here, channel, message)
            if here is not None
            else _reads_elsewhere(one, message.attention or {})
        ):
            found.append(one)
    return found


def _reads_elsewhere(one: Listener, marks: dict[str, Any]) -> bool:
    """:func:`reads_at_once` for a listener on another machine."""
    named, now = marks.get("named") or (), marks.get("now") or ()
    if named == ALL or one.id in named or one.mode == EVERYONE:
        return True
    return one.mode != NAMED and (now == ALL or one.id in now)


def also_read_by(
    engine: "Terrarium", creature: Any, channel: str, message: ChannelMessage
) -> list[str]:
    """The names of the others who read a ``message`` that names nobody at once."""
    if (message.attention or {}).get("named"):
        return []
    readers = who_reads_at_once(engine, creature.graph_id, channel, message)
    return sorted(one.name for one in readers if one.id != creature.creature_id)


def _only_one(listeners: list[Listener]) -> list[str] | str:
    """The one listener there is, not counting one that only follows the team.

    While a machine did not say yet who listens there, everyone in place of one.
    """
    counted = [one for one in listeners if not one.follows] or listeners
    known = [one.id for one in counted if not one.is_unknown]
    if len(known) > 1:
        return []
    return known if len(known) == len(counted) else ALL


def _named(
    listeners: list[Listener], message: ChannelMessage, outside: Iterable[str]
) -> tuple[list[str] | str, list[str]]:
    """The listeners a message is for by an ``@`` or as an answer to theirs, and
    whom it means that is neither among them nor ``outside``."""
    ids = {one.id for one in listeners}
    meant = meant_by({one.id: (one.name, one.names) for one in listeners})
    called, others = names_in(plain_text(message.content), [*meant, *outside])
    called -= {*outside} - meant.keys()
    if EVERYBODY in called and EVERYBODY not in meant:
        return ALL, others
    found = {meant[name] for name in called}
    answered = (message.quote or {}).get("sender_id")
    if answered and answered != message.sender_id and not is_outside(answered):
        who = meant.get(answered, answered)
        found |= {who} & ids
        others += {who} - ids
    return sorted(found), others


def not_heard_outside(name: str) -> str:
    """What a creature is told that writes to a manager in a channel."""
    return (
        f"{name} is no member here and reads a channel only when the user calls it. "
        f'To reach it: group_send(to="{name}").'
    )


def misnamed(engine: "Terrarium", graph_id: str, channel: str, content: Any) -> str:
    """What to tell the sender of ``content`` about an ``@`` that reaches nobody, or ""."""
    listeners = listeners_of(engine, graph_id, channel)
    hearing = meant_by({one.id: (one.name, one.names) for one in listeners})
    graph = engine._topology.graphs[graph_id]
    members = filter(None, map(engine._creatures.get, sorted(graph.creature_ids)))
    everybody = meant_by(
        {
            one.creature_id: (one.name, (record_key(one), *one.former_names))
            for one in members
        }
    )
    managers = [one for one in outside_names(engine) if one not in everybody]
    known = {**dict.fromkeys(managers), **everybody, **hearing}
    called, others = names_in(plain_text(content), known)
    called_outside = sorted(called.intersection(managers))
    called -= {*managers}
    deaf = sorted(called - hearing.keys() - {EVERYBODY})
    lines = [f"{name} does not listen to this channel." for name in deaf]
    lines += map(not_heard_outside, called_outside)
    if others and not any(one.is_unknown for one in listeners):
        names = ", ".join(sorted(one.name for one in listeners)) or "nobody"
        unknown = ", ".join(f"@{name}" for name in dict.fromkeys(others))
        lines.append(
            f"Nobody here is called {unknown}. Listeners: {names}. "
            "Who joins under that name reads it then."
        )
    return " ".join(lines)


__all__ = [
    "also_read_by",
    "misnamed",
    "not_heard_outside",
    "stamp",
    "who_reads_at_once",
]
