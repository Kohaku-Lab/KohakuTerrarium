"""Whether a creature has answered the one that spawned it, and when that one is told.

The creator of a creature waits for its answer to the first task. What it hears without
the creature writing to it: that the first task ended without an answer, once for
each run of failures that a turn failed or reached a limit, and that a restart of KT cut
the first task off (``spawn/cut_off.py``).

A creature that asked others on a channel ends its turn to wait for them. Its creator
hears of that once none of them is at work any more and it still has no answer.
"""

from collections.abc import AsyncIterator
from typing import Any

from kohakuterrarium.terrarium.graph.ownership import descendants, kin_elsewhere
from kohakuterrarium.terrarium.spawn.elsewhere import at_work_below, may_write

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
    creator = getattr(target, "parent_creature_id", None)
    if not creator or not hasattr(target, "duty"):
        return
    if kind != SPAWN_KIND and getattr(source, "creature_id", None) != creator:
        return
    if target.duty.owes is None:
        _note(target, owes=True)
    _is_written_to(target)


def note_answer(engine: Any, creature: Any, reached: str) -> bool:
    """``creature`` wrote to the one ``reached``, by id, or by name to another machine.

    Returns whether that is the answer its creator waited for.
    """
    if not _is_creator(engine, creature, {reached}):
        return False
    owed = bool(creature.duty.owes)
    _hold(creature, None)
    note_answered(creature)
    return owed


def note_said(engine: Any, creature: Any, listeners: set[str]) -> None:
    """``creature`` wrote on a channel that ``listeners`` hear."""
    if _is_creator(engine, creature, listeners):
        creature.duty.speaks = True
    for one in map(engine._creatures.get, listeners):
        if getattr(one, "parent_creature_id", None) == creature.creature_id:
            _is_written_to(one)


def _is_written_to(creature: Any) -> None:
    """Its creator wrote to ``creature``: what it does from here on is not told yet."""
    duty = creature.duty
    heard, duty.speaks = duty.heard or duty.speaks, False
    _note(creature, heard=heard)


def _is_creator(engine: Any, creature: Any, reached: set[str]) -> bool:
    creator = getattr(creature, "parent_creature_id", None)
    elsewhere = kin_elsewhere(engine, creature.creature_id).get("creator")
    return bool(creator and {creator, elsewhere} & reached)


def note_answered(creature: Any) -> None:
    """The creator of ``creature`` waits no more for its answer to the first task."""
    _note(creature, owes=False)


def note_told(creature: Any, told: bool) -> None:
    """The creator of ``creature`` was told that it got stuck, or it goes well again."""
    _note(creature, told=told)


def _note(
    creature: Any,
    *,
    owes: bool | None = None,
    told: bool | None = None,
    heard: bool | None = None,
) -> None:
    """Change what ``creature`` owes its creator, here and in the session."""
    duty = creature.duty
    before = duty.kept()
    if owes is not None:
        duty.owes = owes
    if told is not None:
        duty.failure_told = told
    if heard is not None:
        duty.heard = heard
    after = duty.kept()
    keep = getattr(creature.agent, "keep_first_task", None)
    if after != before and keep is not None:
        keep(after)


def _hold(creature: Any, turn: dict[str, Any] | None, elsewhere: bool = False) -> None:
    creature.duty.held, creature.duty.held_for_elsewhere = turn, elsewhere


async def is_told_now(
    engine: Any, creature: Any, turn: dict[str, Any], problem: str, worked: bool
) -> bool:
    """Whether the creator would learn of the end of this ``turn`` in no other way.

    ``problem`` says that the turn was cut short, ``worked`` that it called tools. A
    turn after which others may still write to the creature is kept for :func:`settled`.
    """
    duty, told_before = creature.duty, creature.duty.failure_told
    heard = duty.speaks or (duty.heard and not worked)
    duty.speaks = False
    _hold(creature, None)
    _note(creature, told=bool(problem), heard=heard)
    if problem:
        due = not told_before
    else:
        due = await _is_silent(engine, creature)
    if due and not problem:
        here = _may_be_written_to(engine, creature)
        elsewhere = not here and await may_write(
            engine, creature, _hears(engine, creature)
        )
        due = bool(duty.owes) and not _has_more_to_do(creature)
        if due and (here or elsewhere):
            due = False
            _hold(creature, turn, elsewhere)
    if due:
        note_answered(creature)
    return due


async def settled(engine: Any) -> AsyncIterator[dict[str, Any]]:
    """The kept turns of those to whom nobody will write any more."""
    for cid, creature in list(engine._creatures.items()):
        duty = getattr(creature, "duty", None)
        turn = getattr(duty, "held", None)
        if turn is None or _is_still_held(engine, creature):
            continue
        elsewhere = await may_write(engine, creature, _hears(engine, creature))
        silent = not elsewhere and await _is_silent(engine, creature)
        if duty.held is not turn or engine._creatures.get(cid) is not creature:
            continue
        if elsewhere or _is_still_held(engine, creature):
            duty.held_for_elsewhere = elsewhere
            continue
        _hold(creature, None)
        if silent:
            note_answered(creature)
            yield turn


def _is_still_held(engine: Any, creature: Any) -> bool:
    return is_working(creature) or _may_be_written_to(engine, creature)


async def _is_silent(engine: Any, creature: Any) -> bool:
    """Whether a creature that owes an answer has nothing left that it waits for itself.

    One with more to read, with a question open to the user, or with creatures below it
    that work or are waited for themselves, is not done.
    """
    if not creature.duty.owes or creature.duty.heard:
        return False
    if any(await at_work_below(engine, creature)):
        return False
    if not creature.duty.owes or _has_more_to_do(creature):
        return False
    return not _team_works(engine, creature)


async def stands_still(engine: Any, creature: Any) -> bool:
    """Whether nobody goes on with the first task that ``creature`` owes an answer to.

    False once its creator was told of that, and while a creature of its team on another
    machine cannot be asked.
    """
    duty = creature.duty
    if not duty.owes or duty.failure_told or creature.status != "idle":
        return False
    if creature.goes_on or _has_more_to_do(creature):
        return False
    if (creature.turn_status() or {}).get("cut_off"):
        return True
    if _team_works(engine, creature):
        return False
    has_team = kin_elsewhere(engine, creature.creature_id).get("has_team")
    elsewhere = await at_work_below(engine, creature)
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


def _hears(engine: Any, creature: Any) -> set[str]:
    """The channels ``creature`` listens to."""
    graph = engine._topology.graphs.get(creature.graph_id)
    edges = graph.listen_edges if graph is not None else {}
    return set(edges.get(creature.creature_id, ()))


def _may_be_written_to(engine: Any, creature: Any) -> bool:
    """Whether another member here of a channel that ``creature`` hears is at work.

    Its creator does not count.
    """
    graph = engine._topology.graphs.get(creature.graph_id)
    if graph is None:
        return False
    hears = _hears(engine, creature)
    itself = (creature.creature_id, creature.parent_creature_id)
    others = (
        engine._creatures.get(cid)
        for cid, on in graph.send_edges.items()
        if cid not in itself and hears & set(on)
    )
    return any(one is not None and is_working(one) for one in others)


def is_working(creature: Any) -> bool:
    """Whether a creature is in a turn that is not over, or has something to read."""
    agent = creature.agent
    return creature.is_running and (
        not agent.turn_over or agent.has_pending_mid_turn_inputs
    )


def _is_at_work(creature: Any) -> bool:
    """Whether a creature works, or its creator still has to hear of its work."""
    if creature.status == "busy" or is_working(creature):
        return True
    return creature.is_running and is_expected(creature)


def is_expected(creature: Any) -> bool:
    """Whether its creator may count on a word: it owes one, and is not stuck."""
    duty = creature.duty
    return bool(duty.owes and not duty.failure_told and not duty.heard)


__all__ = [
    "HAS_RESULT",
    "SPAWN_KIND",
    "UNANSWERED",
    "UNANSWERED_SILENT",
    "is_expected",
    "is_told_now",
    "is_working",
    "note_answer",
    "note_answered",
    "note_said",
    "note_task",
    "note_told",
    "settled",
    "stands_still",
]
