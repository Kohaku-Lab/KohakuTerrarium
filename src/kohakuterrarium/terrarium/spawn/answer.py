"""Whether a creature has answered the one that spawned it, and when that one is told.

The creator of a creature waits for its answer to the first task. What it hears without
the creature writing to it: that the first task ended without an answer, and once for
each run of failures that a turn failed or reached a limit.

A creature that asked others on a channel ends its turn to wait for them. Its creator
hears of that once none of them is at work any more and it still has no answer.
"""

from collections.abc import Iterator
from typing import Any

from kohakuterrarium.terrarium.graph.ownership import descendants, kin_elsewhere

# The kind of the first task of a creature.
SPAWN_KIND = "group_add_node"

# Follows the last text of work that ended without a word to its creator.
UNANSWERED = (
    "[Note: this creature of yours has ended its work and did not write to you about "
    "the last part of it. Above is the last text of its own chat.]"
)
UNANSWERED_SILENT = (
    "[Note: this creature of yours has ended its work and did not write to you about "
    "the last part of it. Its own chat has no text either.]"
)
# In the answer to a message that its creator waited for.
HAS_RESULT = (
    "{creator} has your result. Do not repeat it: end your turn with one short line."
)


def note_task(source: Any, target: Any, kind: str) -> None:
    """``target`` got a message of ``source``; the first of its creator is its task."""
    duty = getattr(target, "duty", None)
    if duty is None or duty.owes is not None:
        return
    creator = getattr(target, "parent_creature_id", None)
    if creator and (
        kind == SPAWN_KIND or getattr(source, "creature_id", None) == creator
    ):
        duty.owes = True


def note_answer(engine: Any, creature: Any, reached: str) -> bool:
    """``creature`` wrote to the one ``reached``, by id, or by name to another machine.

    Returns whether that is the answer its creator waited for.
    """
    if not _is_creator(engine, creature, {reached}):
        return False
    owed, creature.duty.owes = creature.duty.owes, False
    creature.duty.held = None
    return bool(owed)


def note_said(engine: Any, creature: Any, listeners: set[str]) -> None:
    """``creature`` wrote on a channel that ``listeners`` hear."""
    if _is_creator(engine, creature, listeners):
        creature.duty.speaks = True


def _is_creator(engine: Any, creature: Any, reached: set[str]) -> bool:
    creator = getattr(creature, "parent_creature_id", None)
    elsewhere = kin_elsewhere(engine, creature.creature_id).get("creator")
    return bool(creator and {creator, elsewhere} & reached)


def is_told_now(
    engine: Any, creature: Any, turn: dict[str, Any], problem: str, worked: bool
) -> bool:
    """Whether the creator would learn of the end of this ``turn`` in no other way.

    ``problem`` says that the turn was cut short, ``worked`` that it called tools. A
    turn after which others may still write to the creature is kept for :func:`settled`.
    """
    duty = creature.duty
    told_before, duty.failure_told = duty.failure_told, bool(problem)
    duty.heard = duty.speaks or (duty.heard and not worked)
    duty.speaks, duty.held = False, None
    if problem:
        due = not told_before
    else:
        due = _is_silent(engine, creature)
        if due and _may_be_written_to(engine, creature, but=creature.creature_id):
            due, duty.held = False, turn
    if due:
        duty.owes = False
    return due


def settled(engine: Any, source: str) -> Iterator[dict[str, Any]]:
    """The turns that were kept and whose creators are told now that ``source`` rests."""
    for creature in list(engine._creatures.values()):
        duty = getattr(creature, "duty", None)
        if duty is None or duty.held is None or creature.status == "busy":
            continue
        if _may_be_written_to(engine, creature, but=source):
            continue
        turn, duty.held = duty.held, None
        if _is_silent(engine, creature):
            duty.owes = False
            yield turn


def _is_silent(engine: Any, creature: Any) -> bool:
    """Whether a creature that owes an answer has nothing left that it waits for itself.

    One with more to read, with a question open to the user, or with creatures below it
    that work or are waited for themselves, is not done.
    """
    agent, duty = creature.agent, creature.duty
    if not duty.owes or duty.heard or agent.has_pending_mid_turn_inputs:
        return False
    if agent.output_router.widgets.questions.listed:
        return False
    graph = engine._topology.graphs.get(creature.graph_id)
    below = descendants(graph, creature.creature_id) if graph is not None else ()
    others = (engine._creatures.get(cid) for cid in below)
    return not any(one is not None and _is_at_work(one) for one in others)


def _may_be_written_to(engine: Any, creature: Any, *, but: str) -> bool:
    """Whether another member of a channel that ``creature`` hears is at work.

    Its creator does not count, nor does the one whose turn ends now, ``but``.
    """
    graph = engine._topology.graphs.get(creature.graph_id)
    if graph is None:
        return False
    hears = set(graph.listen_edges.get(creature.creature_id, ()))
    for cid, on in graph.send_edges.items():
        if cid in (creature.creature_id, creature.parent_creature_id):
            continue
        other = engine._creatures.get(cid) if hears & set(on) else None
        if other is None:
            continue
        if cid == but:
            if other.agent.has_pending_mid_turn_inputs:
                return True
        elif other.status == "busy":
            return True
    return False


def _is_at_work(creature: Any) -> bool:
    """Whether a creature works, or its creator still has to hear of its work."""
    duty = creature.duty
    if creature.status == "busy":
        return True
    return bool(duty.owes and not duty.heard and creature.is_running)


__all__ = [
    "HAS_RESULT",
    "SPAWN_KIND",
    "UNANSWERED",
    "UNANSWERED_SILENT",
    "is_told_now",
    "note_answer",
    "note_said",
    "note_task",
    "settled",
]
