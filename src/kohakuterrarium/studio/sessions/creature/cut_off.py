"""Going on with what a restart of KT cut off, for all creatures of a session at once."""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.terrarium.multi_node.channels.reading import cluster_members_for
from kohakuterrarium.terrarium.multi_node.routing import creatures_in
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Begins the id of what one restart cut off, among all that waits for the user.
CUT_OFF = "cut_off:"


def cut_off_id(restart: str) -> str:
    """The id of what the restart cut off; the same for each session."""
    return f"{CUT_OFF}{restart}"


def lowest_first(creatures: Iterable[CreatureInfo]) -> list[CreatureInfo]:
    """Each creature before the one that spawned it."""
    known = {one.creature_id: one for one in creatures}

    def depth(one: CreatureInfo) -> int:
        above, seen = one.parent_creature_id, {one.creature_id}
        while above in known and above not in seen:
            seen.add(above)
            above = known[above].parent_creature_id
        return len(seen)

    return sorted(known.values(), key=depth, reverse=True)


async def go_on_with(service: Any, session_id: str, cut_off: str) -> list[str]:
    """Have the creatures of a session go on that a restart cut off; their names.

    ``cut_off`` is the id of it. Who was spawned goes on before who waits for it. One that
    cannot be reached goes on waiting for the user; ``KeyError`` when nobody could be.
    """
    parts = {session_id}
    if callable(getattr(service, "service_for", None)):
        parts |= {graph for _node, graph in cluster_members_for(service, session_id)}
    there = await creatures_in(service, parts, now=True)
    stand = [one for one in there if _restart_of(one) == cut_off]
    going, problem = [], None
    for one in lowest_first(stand):
        asked = {"creature_id": one.creature_id}
        try:
            if await service.node_call(
                "creatures.go_on", asked, creature=one.creature_id
            ):
                going.append(one.name)
        except Exception as exc:  # noqa: BLE001 - the others go on
            logger.warning(
                "A creature does not go on", creature=one.name, error=str(exc)
            )
            problem = exc
    if problem is not None and not going:
        raise problem
    return going


def _restart_of(creature: CreatureInfo) -> str:
    restart = (creature.turn or {}).get("restart")
    return cut_off_id(restart["id"]) if restart else ""


__all__ = ["CUT_OFF", "cut_off_id", "go_on_with", "lowest_first"]
