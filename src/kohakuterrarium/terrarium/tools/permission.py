"""What a creature may do to the graph through the group tools.

Every group tool asks here. A creature acts on itself, the creatures it spawned
and the ones they spawned; a privileged creature acts on the whole graph. Each
``*_refusal`` returns the sentence the model reads, empty when it may go ahead.
"""

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

from kohakuterrarium.external.types import is_guest
from kohakuterrarium.terrarium.graph.ownership import (
    ancestors,
    channel_users,
    descendants,
)
from kohakuterrarium.terrarium.graph.topology import TopologyDelta, TopologyState
from kohakuterrarium.terrarium.session.precopy import plan_change
from kohakuterrarium.terrarium.tools.context import GroupContext

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature


def own_ids(gctx: GroupContext) -> set[str]:
    """The caller and every creature below it, or the whole graph if privileged."""
    if gctx.caller.is_privileged:
        return set(gctx.graph.creature_ids)
    caller_id = gctx.caller.creature_id
    return {caller_id, *descendants(gctx.graph, caller_id)}


def _outside_team(target: "Creature") -> str:
    return f"`{target.name}` is not in your team. Message it on a channel you share."


def lifecycle_refusal(gctx: GroupContext, target: "Creature", verb: str) -> str:
    """Why the caller may not remove, start, stop, pause, resume or kill ``target``."""
    if target.creature_id == gctx.caller.creature_id:
        return f"You cannot {verb} yourself. Finish your turn instead."
    if target.is_privileged:
        return f"`{target.name}` is privileged; only the user can {verb} it."
    if target.creature_id not in own_ids(gctx):
        return _outside_team(target)
    return ""


def bud_refusal(gctx: GroupContext, target: "Creature") -> str:
    """Why the caller may not make a bud of ``target``."""
    return "" if target.creature_id in own_ids(gctx) else _outside_team(target)


def message_refusal(gctx: GroupContext, target: "Creature") -> str:
    """Why the caller may not write to ``target`` with ``group_send``."""
    caller = gctx.caller
    creators = ancestors(gctx.graph, caller.creature_id)[:1]
    if (
        caller.is_privileged
        or target.is_privileged
        or is_guest(target)
        or target.creature_id in creators
        or target.creature_id in own_ids(gctx)
    ):
        return ""
    return (
        "non-privileged creatures can only group_send to privileged creatures, to "
        "the creature that spawned them and to creatures they spawned; "
        f"{target.name!r} is none of these. {_way_to(gctx, target)}"
    )


def _way_to(gctx: GroupContext, target: "Creature") -> str:
    """How the caller reaches a creature that it may not write to."""
    heard = gctx.graph.listen_edges.get(target.creature_id, set())
    if shared := sorted(sendable_channels(gctx) & heard):
        return f"It listens on `{shared[0]}`: use send_channel there."
    creators = ancestors(gctx.graph, gctx.caller.creature_id)[:1]
    if not creators:
        return "Ask the user, or a privileged creature, for a channel you both use."
    return "Ask your creator to pass it on, or for a channel you both use."


def holds_drive_below(gctx: GroupContext, holders: Iterable[str]) -> bool:
    """Whether a creature below the caller is one of a Drive's ``holders``.

    The holders are its owner and its assignee; the caller then sees the Drive
    and sets its status as its owner does.
    """
    below = descendants(gctx.graph, gctx.caller.creature_id)
    return not set(below).isdisjoint(holders)


def owns_channel(gctx: GroupContext, channel: str) -> bool:
    """Whether the caller or its team made ``channel``; privileged own them all."""
    if gctx.caller.is_privileged:
        return True
    return gctx.graph.channels[channel].creator in own_ids(gctx)


def outsiders_on(gctx: GroupContext, channel: str) -> list[str]:
    """The members of ``channel`` that are not the caller's to change."""
    return sorted(channel_users(gctx.graph, channel) - own_ids(gctx))


def change_channel_refusal(gctx: GroupContext, channel: str) -> str:
    """Why the caller may not delete, describe, close or open ``channel``."""
    if owns_channel(gctx, channel):
        return ""
    users = channel_users(gctx.graph, channel)
    if users and not outsiders_on(gctx, channel):
        return ""
    refusal = (
        f"Channel `{channel}` is not your team's to change: your team did not make it"
    )
    if not users:
        return f"{refusal}."
    return f"{refusal} and others use it. Leave it with action='unwire' instead."


def join_refusal(
    gctx: GroupContext, targets: "Iterable[Creature]", channel: str
) -> str:
    """Why the caller may not put ``targets`` on ``channel``."""
    mine = own_ids(gctx)
    for target in targets:
        if target.creature_id not in mine:
            return (
                f"`{target.name}` is not in your team; it has to join "
                f"`{channel}` itself. Tell it the channel's name."
            )
    info = gctx.graph.channels.get(channel)
    if info is None or not info.closed or owns_channel(gctx, channel):
        return ""
    creator = gctx.engine._creatures.get(info.creator or "")
    whom = f"`{creator.name}`" if creator is not None else "a privileged creature"
    return f"Channel `{channel}` is closed. Ask {whom} to add your creatures."


def leave_refusal(
    gctx: GroupContext, targets: "Iterable[Creature]", channel: str
) -> str:
    """Why the caller may not take ``targets`` off ``channel``."""
    mine = own_ids(gctx)
    strangers = [t for t in targets if t.creature_id not in mine]
    if not strangers or owns_channel(gctx, channel):
        return ""
    return (
        f"`{strangers[0].name}` is not in your team and your team did not make "
        f"`{channel}`, so you cannot take it off."
    )


def split_refusal(
    gctx: GroupContext, change: Callable[[TopologyState], TopologyDelta], what: str
) -> str:
    """Why the caller may not make a change that cuts the graph in two."""
    if gctx.caller.is_privileged:
        return ""
    delta = plan_change(gctx.engine, [gctx.graph.graph_id], change)
    if delta is None or delta.kind != "split":
        return ""
    return (
        f"{what} would cut the group in two. Only a privileged creature or the "
        "user can do that."
    )


def add_wire_refusal(gctx: GroupContext, source: "Creature", target: "Creature") -> str:
    """Why the caller may not wire ``source``'s output to ``target``."""
    mine = own_ids(gctx)
    if source.creature_id not in mine:
        return _outside_team(source)
    creators = ancestors(gctx.graph, gctx.caller.creature_id)[:1]
    if (
        target.creature_id in mine
        or target.is_privileged
        or target.creature_id in creators
    ):
        return ""
    return (
        f"Your team's output goes to your team, your creator or a privileged "
        f"creature; `{target.name}` is none of these."
    )


def remove_wire_refusal(gctx: GroupContext, source: "Creature", target_id: str) -> str:
    """Why the caller may not remove a wire from ``source`` to ``target_id``."""
    mine = own_ids(gctx)
    if source.creature_id in mine or target_id in mine:
        return ""
    return _outside_team(source)


def change_pearl_refusal(
    gctx: GroupContext, maker: "Creature | None", name: str
) -> str:
    """Why the caller may not change a pearl that ``name`` made.

    ``maker`` is ``None`` once that creature is not in the graph any more.
    """
    if gctx.caller.is_privileged:
        return ""
    if maker is None:
        return f"{name} made this pearl and has left; make one of your own"
    if maker.creature_id in own_ids(gctx):
        return ""
    return (
        f"{name} made this pearl and is not in your team; send it a message, or make "
        "one of your own"
    )


def read_refusal(gctx: GroupContext, channel: str) -> str:
    """Why the caller may not read the messages of ``channel``."""
    if channel in readable_channels(gctx):
        return ""
    return f"You are not on channel `{channel}`. Join it with action `wire` first."


def readable_channels(gctx: GroupContext) -> set[str]:
    """The channels whose messages the caller may read."""
    if gctx.caller.is_privileged:
        return set(gctx.graph.channels)
    caller_id = gctx.caller.creature_id
    return {
        *gctx.graph.listen_edges.get(caller_id, ()),
        *gctx.graph.send_edges.get(caller_id, ()),
    }


def sendable_channels(gctx: GroupContext) -> set[str]:
    """The channels the caller may send on, wired to them or not if privileged."""
    if gctx.caller.is_privileged:
        return set(gctx.graph.channels)
    return set(gctx.graph.send_edges.get(gctx.caller.creature_id, ()))
