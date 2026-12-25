"""Whether a creature has answered the one that spawned it, and when that one is told.

The creator of a creature waits for its answer to the first task. What it hears without
the creature writing to it: that the first task ended without an answer, and once for
each run of failures that a turn failed or reached a limit.
"""

from typing import Any

from kohakuterrarium.terrarium.graph.ownership import descendants, kin_elsewhere
from kohakuterrarium.terrarium.graph.topology import GraphTopology

# The kind of the first task of a creature.
SPAWN_KIND = "group_add_node"

# Follows the last text of a first task that ended without an answer.
UNANSWERED = (
    "[Note: this creature of yours ended its first task without writing to you. "
    "Above is the last text of its own chat.]"
)
UNANSWERED_SILENT = (
    "[Note: this creature of yours ended its first task without writing to you, and "
    "without a text in its own chat.]"
)


def note_task(source: Any, target: Any, kind: str) -> None:
    """``target`` got a message of ``source``; the first of its creator is its task."""
    if getattr(target, "owes_answer", False) is not None:
        return
    creator = getattr(target, "parent_creature_id", None)
    if creator and (
        kind == SPAWN_KIND or getattr(source, "creature_id", None) == creator
    ):
        target.owes_answer = True


def note_answer(engine: Any, creature: Any, *reached: str) -> None:
    """``creature`` wrote to those ``reached``, by id, or by name to another machine."""
    creator = getattr(creature, "parent_creature_id", None)
    elsewhere = kin_elsewhere(engine, creature.creature_id).get("creator")
    if creator and {creator, elsewhere} & set(reached):
        creature.owes_answer = False


async def is_waited_for(engine: Any, creature: Any) -> bool:
    """Whether the creator would learn of the end of this turn in no other way.

    A creature with more to read, with a question open to the user, or with creatures
    below it that work or are waited for themselves, is not done.
    """
    if not creature.owes_answer or await _works_elsewhere(engine, creature):
        return False
    agent = creature.agent
    if not creature.owes_answer or agent.has_pending_mid_turn_inputs:
        return False
    if agent.output_router.widgets.questions.listed:
        return False
    graph = engine._topology.graphs.get(creature.graph_id)
    below = descendants(graph, creature.creature_id) if graph is not None else ()
    others = (engine._creatures.get(cid) for cid in below)
    return not any(one is not None and _is_at_work(one) for one in others)


async def _works_elsewhere(engine: Any, creature: Any) -> bool:
    """Whether a creature below this one on another machine is at work.

    One on a machine that is away or does not answer counts as not at work.
    """
    link = getattr(engine, "_group_link", None)
    kin = kin_elsewhere(engine, creature.creature_id)
    if link is None or not kin.get("has_team"):
        return False
    parts = await link.parts(creature.creature_id) or ()
    known = {one["creature_id"]: one for part in parts for one in part["creatures"]}
    team = GraphTopology(
        creature.graph_id,
        creature_ids=set(known),
        parent_links={cid: one["parent_id"] for cid, one in known.items()},
    )
    below = (known[cid] for cid in descendants(team, creature.creature_id))
    return any(
        one["status"] == "busy" or (one["status"] == "idle" and one["owes_answer"])
        for one in below
    )


def _is_at_work(creature: Any) -> bool:
    return creature.status == "busy" or bool(
        creature.owes_answer and creature.is_running
    )


__all__ = [
    "SPAWN_KIND",
    "UNANSWERED",
    "UNANSWERED_SILENT",
    "is_waited_for",
    "note_answer",
    "note_task",
]
