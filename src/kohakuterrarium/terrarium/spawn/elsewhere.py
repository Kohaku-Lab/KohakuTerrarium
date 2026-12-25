"""Who works on other machines for a creature here that waits for an answer.

No machine tells another that a creature came to rest. While a turn is held for one
elsewhere, this machine asks again, less often the longer it takes.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.terrarium.graph.ownership import descendants, kin_elsewhere
from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Seconds until the first question, and the most between two.
ASK_FIRST = 1.0
ASK_AT_MOST = 10.0

_asking: "WeakKeyDictionary[Any, asyncio.Task]" = WeakKeyDictionary()


async def at_work_below(engine: Any, creature: Any) -> list[bool]:
    """Whether each creature below this one on another machine is at work.

    One on a machine that is away or does not answer is left out.
    """
    return [
        _works(one) or (one["status"] == "idle" and one["owes_answer"])
        for one in await team_elsewhere(engine, creature) or ()
    ]


async def team_elsewhere(engine: Any, creature: Any) -> list[dict[str, Any]] | None:
    """Each creature below this one that runs on another machine, as told by the host.

    None when there are some and the host cannot be asked. The status of one whose
    machine is away is ``unknown``.
    """
    graph = engine._topology.graphs.get(creature.graph_id)
    here = descendants(graph, creature.creature_id) if graph is not None else []
    family = (creature.creature_id, *here)
    if not any(kin_elsewhere(engine, cid).get("has_team") for cid in family):
        return []
    link = getattr(engine, "_group_link", None)
    parts = await link.parts(creature.creature_id) if link is not None else None
    if parts is None:
        return None
    known = {one["creature_id"]: one for part in parts for one in part["creatures"]}
    links = {cid: one["parent_id"] for cid, one in known.items()}
    if graph is not None:
        links |= graph.parent_links
    team = GraphTopology(
        creature.graph_id,
        creature_ids={*known, *(graph.creature_ids if graph is not None else ())},
        parent_links=links,
    )
    below = descendants(team, creature.creature_id)
    return [known[cid] for cid in below if cid in known and cid not in here]


async def may_write(engine: Any, creature: Any, hears: set[str]) -> bool | None:
    """Whether one on another machine may still write on a channel of ``hears``.

    The creator of ``creature`` does not count. None: a machine that knows it cannot be
    asked now.
    """
    link = getattr(engine, "_group_link", None)
    adapter = getattr(engine, "_broadcast_adapter", None)
    links = adapter.links_of(creature.graph_id) if adapter is not None else {}
    shared = any(hears & set(channels) for channels in links.values())
    before = creature.duty.held_for_elsewhere
    if link is None or not (shared or before):
        return False
    parts = await link.parts(creature.creature_id)
    if parts is None:
        return None
    itself = (creature.creature_id, creature.parent_creature_id)
    others = [part for part in parts if part["graph_id"] != creature.graph_id]
    unsure = before and not others
    for part in others:
        writers = [
            one
            for one in part["creatures"]
            if one["creature_id"] not in itself and hears & set(one["send_channels"])
        ]
        if any(one.get("may_go_on") or _works(one) for one in writers):
            return True
        silent = "away_since" in part or part.get("silent")
        unsure = unsure or bool(silent and writers)
    return None if unsure else False


def _works(member: dict[str, Any]) -> bool:
    return member["status"] == "busy" or bool(member.get("works"))


def ask_again(engine: Any, ask: Callable[[], Awaitable[None]]) -> None:
    """Call ``ask`` now and then for as long as a turn is held for one elsewhere."""
    if engine._shutting_down or not _is_held(engine):
        return
    running = _asking.get(engine)
    if running is None or running.done():
        _asking[engine] = asyncio.create_task(_ask(engine, ask))


def stop_asking(engine: Any) -> None:
    if (running := _asking.pop(engine, None)) is not None:
        running.cancel()


async def _ask(engine: Any, ask: Callable[[], Awaitable[None]]) -> None:
    wait = ASK_FIRST
    while _is_held(engine):
        await asyncio.sleep(wait)
        wait = min(wait * 1.5, ASK_AT_MOST)
        try:
            await ask()
        except Exception as exc:  # noqa: BLE001 - asked again
            logger.warning("Waiting creatures were not looked after", error=str(exc))


def _is_held(engine: Any) -> bool:
    duties = (getattr(one, "duty", None) for one in engine._creatures.values())
    return any(
        duty is not None and duty.held_for_elsewhere and not duty.asleep
        for duty in duties
    )


__all__ = ["ask_again", "at_work_below", "may_write", "stop_asking", "team_elsewhere"]
