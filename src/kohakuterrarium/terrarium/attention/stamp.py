"""Marking a channel message with who reads it at once when it is sent."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import ChannelMessage, plain_text
from kohakuterrarium.terrarium.attention.hearers import Listener, listeners_of
from kohakuterrarium.terrarium.attention.named import EVERYBODY, meant_by, names_in
from kohakuterrarium.terrarium.attention.rule import ALL
from kohakuterrarium.terrarium.creature.naming import record_key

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
    to that one. The sender is known to have written.
    """
    sender = engine._creatures.get(message.sender_id or "")
    if message.attention is None or message.attention.get(OPEN):
        message.attention = _attention(engine, graph_id, channel, message)
    desk = getattr(sender.agent, "reads_later", None) if sender is not None else None
    if desk is not None:
        desk.wrote_in(channel)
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
    named, others = _named(listeners, message)
    if named:
        return {"named": named, "now": []}
    if others and any(one.is_unknown for one in listeners):
        return {"named": [], "now": [], OPEN: True}
    if message.sender_id is None:
        active = [one.id for one in listeners if one.active]
        if not active and len(listeners) == 1:
            return {"named": [], "now": _only_one(listeners)}
        return {"named": [], "now": active or ALL}
    return {"named": [], "now": _only_one(listeners)}


def _only_one(listeners: list[Listener]) -> list[str] | str:
    """The one listener there is, not counting one that only follows the team."""
    counted = [one for one in listeners if not one.follows] or listeners
    if len(counted) != 1:
        return []
    return ALL if counted[0].is_unknown else [counted[0].id]


def _named(
    listeners: list[Listener], message: ChannelMessage
) -> tuple[list[str] | str, list[str]]:
    """The listeners a message is for by an ``@`` or as an answer to theirs, and
    whom it means that is not among them."""
    ids = {one.id for one in listeners}
    meant = meant_by({one.id: (one.name, one.names) for one in listeners})
    called, others = names_in(plain_text(message.content), meant)
    if EVERYBODY in called and EVERYBODY not in meant:
        return ALL, others
    found = {meant[name] for name in called}
    answered = (message.quote or {}).get("sender_id")
    if answered and answered != message.sender_id:
        who = meant.get(answered, answered)
        found |= {who} & ids
        others += {who} - ids
    return sorted(found), others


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
    called, others = names_in(plain_text(content), {**everybody, **hearing})
    deaf = sorted(called - hearing.keys() - {EVERYBODY})
    lines = [f"{name} does not listen to this channel." for name in deaf]
    if others and not any(one.is_unknown for one in listeners):
        names = ", ".join(sorted(one.name for one in listeners)) or "nobody"
        unknown = ", ".join(f"@{name}" for name in dict.fromkeys(others))
        lines.append(
            f"Nobody here is called {unknown}. Listeners: {names}. "
            "Who joins under that name reads it then."
        )
    return " ".join(lines)


__all__ = ["misnamed", "stamp"]
