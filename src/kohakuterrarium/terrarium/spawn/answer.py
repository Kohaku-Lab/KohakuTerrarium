"""Whether a creature has answered the one that spawned it, and when that one is told.

The creator of a creature waits for its answer to the first task. What it hears without
the creature writing to it: that the first task ended without an answer, once for
each run of failures that a turn failed or reached a limit, and that a restart of KT cut
the first task off (``spawn/cut_off.py``).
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
        _note(target, owes=True)


def note_answer(engine: Any, creature: Any, *reached: str) -> None:
    """``creature`` wrote to those ``reached``, by id, or by name to another machine."""
    creator = getattr(creature, "parent_creature_id", None)
    elsewhere = kin_elsewhere(engine, creature.creature_id).get("creator")
    if creator and {creator, elsewhere} & set(reached):
        note_answered(creature)


def note_answered(creature: Any) -> None:
    """The creator of ``creature`` waits no more for its answer to the first task."""
    _note(creature, owes=False)


def note_told(creature: Any, told: bool) -> None:
    """The creator of ``creature`` was told that it got stuck, or it goes well again."""
    _note(creature, told=told)


def _note(creature: Any, *, owes: bool | None = None, told: bool | None = None) -> None:
    """Change what ``creature`` owes its creator, here and in the session."""
    before = creature.owes_answer, creature.failure_told
    if owes is not None:
        creature.owes_answer = owes
    if told is not None:
        creature.failure_told = told
    after = creature.owes_answer, creature.failure_told
    keep = getattr(creature.agent, "keep_first_task", None)
    if after != before and keep is not None:
        keep(*after)


async def is_waited_for(engine: Any, creature: Any) -> bool:
    """Whether the creator would learn of the end of this turn in no other way.

    A creature with more to read, with a question open to the user, or with creatures
    below it that work or are waited for themselves, is not done.
    """
    if not creature.owes_answer or any(await _at_work_elsewhere(engine, creature)):
        return False
    if not creature.owes_answer or _has_more_to_do(creature):
        return False
    return not _team_works(engine, creature)


async def stands_still(engine: Any, creature: Any) -> bool:
    """Whether nobody goes on with the first task that ``creature`` owes an answer to.

    False once its creator was told of that, and while a creature of its team on another
    machine cannot be asked.
    """
    if not creature.owes_answer or creature.failure_told or creature.status != "idle":
        return False
    if creature.goes_on or _has_more_to_do(creature):
        return False
    if (creature.turn_status() or {}).get("cut_off"):
        return True
    if _team_works(engine, creature):
        return False
    has_team = kin_elsewhere(engine, creature.creature_id).get("has_team")
    elsewhere = await _at_work_elsewhere(engine, creature)
    return not any(elsewhere) and bool(elsewhere or not has_team)


def _has_more_to_do(creature: Any) -> bool:
    """Whether something waits for its turn, or it for the answer of the user."""
    agent = creature.agent
    asks = agent.output_router.widgets.questions.listed
    return bool(agent.has_pending_mid_turn_inputs or asks)


def _team_works(engine: Any, creature: Any) -> bool:
    """Whether a creature below this one on this machine is at work."""
    graph = engine._topology.graphs.get(creature.graph_id)
    below = descendants(graph, creature.creature_id) if graph is not None else ()
    others = (engine._creatures.get(cid) for cid in below)
    return any(one is not None and _is_at_work(one) for one in others)


async def _at_work_elsewhere(engine: Any, creature: Any) -> list[bool]:
    """Whether each creature below this one on another machine is at work.

    One on a machine that is away or does not answer is left out.
    """
    link = getattr(engine, "_group_link", None)
    kin = kin_elsewhere(engine, creature.creature_id)
    if link is None or not kin.get("has_team"):
        return []
    parts = await link.parts(creature.creature_id) or ()
    known = {one["creature_id"]: one for part in parts for one in part["creatures"]}
    team = GraphTopology(
        creature.graph_id,
        creature_ids=set(known),
        parent_links={cid: one["parent_id"] for cid, one in known.items()},
    )
    below = (known[cid] for cid in descendants(team, creature.creature_id))
    return [
        one["status"] == "busy" or (one["status"] == "idle" and one["owes_answer"])
        for one in below
    ]


def _is_at_work(creature: Any) -> bool:
    return creature.status == "busy" or (creature.is_running and is_expected(creature))


def is_expected(creature: Any) -> bool:
    """Whether its creator may count on an answer: it owes one and is not stuck."""
    owes = getattr(creature, "owes_answer", False)
    return bool(owes and not getattr(creature, "failure_told", False))


__all__ = [
    "SPAWN_KIND",
    "UNANSWERED",
    "UNANSWERED_SILENT",
    "is_expected",
    "is_waited_for",
    "note_answer",
    "note_answered",
    "note_task",
    "note_told",
    "stands_still",
]
