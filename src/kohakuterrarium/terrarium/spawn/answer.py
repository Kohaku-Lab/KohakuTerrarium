"""Whether a creature has answered the one that spawned it, and when that one is told.

The creator of a creature waits for its answer to the first task. What it hears without
the creature writing to it: that the first task ended without an answer, once for
each run of failures that a turn failed or reached a limit, and that a restart of KT cut
the first task off (``spawn/cut_off.py``).

A creature that asked others on a channel, or whose own creatures still work, ends its
turn to wait for them. Its creator hears of that once none of them may write or works any
more and it still has no answer, also when KT was restarted meanwhile.
"""

import time
from collections.abc import AsyncIterator
from typing import Any

from kohakuterrarium.terrarium.graph.ownership import descendants, kin_elsewhere
from kohakuterrarium.terrarium.spawn.elsewhere import at_work_below, may_write

# The kind of the first task of a creature.
SPAWN_KIND = "group_add_node"
# How long one on a machine that cannot be asked still counts as at work.
UNSURE_SECONDS = 60.0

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
        _change(target, owes=True)
    _is_written_to(target)


def note_answer(engine: Any, creature: Any, reached: str) -> bool:
    """``creature`` wrote to the one ``reached``, by id, or by name to another machine.

    Returns whether that is the answer its creator waited for.
    """
    if not _is_creator(engine, creature, {reached}):
        return False
    owed = bool(creature.duty.owes)
    _hold(creature, None)
    creature.duty.word = True
    note_answered(creature)
    return owed


def note_said(engine: Any, creature: Any, at_once: set[str]) -> None:
    """``creature`` writes on a channel, and ``at_once`` read it now.

    What its creator reads only later is no word to it.
    """
    if _is_creator(engine, creature, at_once):
        creature.duty.speaks = creature.duty.word = True


def note_heard(engine: Any, sender_id: str, listeners: set[str]) -> None:
    """``sender_id``, here or on another machine, writes on a channel of ``listeners``."""
    for one in map(engine._creatures.get, listeners):
        if hasattr(one, "duty") and _is_creator(engine, one, {sender_id}):
            _is_written_to(one)


def _is_written_to(creature: Any) -> None:
    """Its creator wrote to ``creature``: what it does from here on is not told yet."""
    duty = creature.duty
    heard, duty.speaks = duty.heard or duty.speaks, False
    duty.word = False
    _change(creature, heard=heard)


def creator_ids(engine: Any, creature: Any) -> set[str]:
    """What the creator of ``creature`` is called, here and on another machine."""
    creator = getattr(creature, "parent_creature_id", None)
    if not creator:
        return set()
    elsewhere = kin_elsewhere(engine, creature.creature_id).get("creator")
    return {creator, elsewhere} - {None}


def _is_creator(engine: Any, creature: Any, reached: set[str]) -> bool:
    return not creator_ids(engine, creature).isdisjoint(reached)


def note_answered(creature: Any) -> None:
    """The creator of ``creature`` waits no more for its answer to the first task."""
    _change(creature, owes=False)


def note_told(creature: Any, told: bool) -> None:
    """The creator of ``creature`` was told that it got stuck, or it goes well again."""
    _change(creature, failure_told=told)


def _change(creature: Any, **known: Any) -> None:
    """Change fields of the duty of ``creature``, here and in the session."""
    duty = creature.duty
    before = duty.kept()
    for name, value in known.items():
        setattr(duty, name, value)
    after = duty.kept()
    keep = getattr(creature.agent, "keep_first_task", None)
    if after != before and keep is not None:
        keep(after)


def _hold(creature: Any, turn: dict[str, Any] | None, elsewhere: bool = False) -> None:
    if turn is None:
        creature.duty.asleep = creature.duty.recalled = False
        creature.duty.unsure_since = None
    _change(creature, held=turn, held_for_elsewhere=elsewhere)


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
    _change(creature, failure_told=bool(problem), heard=heard)
    due = not told_before if problem else _is_silent(creature)
    if due and not problem:
        here = _waits_for_one_here(engine, creature)
        elsewhere = not here and await _waits_for_elsewhere(engine, creature)
        due = _is_silent(creature)
        if due and (elsewhere or _waits_for_one_here(engine, creature)):
            due = False
            _hold(creature, turn, elsewhere)
    if due:
        duty.word = True
        note_answered(creature)
    return due


async def settled(
    engine: Any, graph_id: str = ""
) -> AsyncIterator[tuple[Any, dict[str, Any]]]:
    """Those to whom nobody will write any more, in one graph or all, and the kept turns."""
    looks = True
    while looks:
        # Whoever is let go here may be the one that its creator waited for.
        looks = False
        async for creature, turn in _let_go(engine, graph_id):
            looks = True
            if turn is not None:
                yield creature, turn


async def _let_go(
    engine: Any, graph_id: str
) -> AsyncIterator[tuple[Any, dict[str, Any] | None]]:
    """Each creature that waits no more; with its turn when its creator is to hear of it."""
    for cid, creature in list(engine._creatures.items()):
        duty = getattr(creature, "duty", None)
        turn = getattr(duty, "held", None)
        if graph_id not in ("", creature.graph_id):
            continue
        if turn is None or _is_still_held(engine, creature):
            continue
        elsewhere = await _waits_for_elsewhere(engine, creature)
        if duty.held is not turn or engine._creatures.get(cid) is not creature:
            continue
        if elsewhere or _is_still_held(engine, creature):
            _hold(creature, turn, elsewhere)
            continue
        silent = _is_silent(creature)
        _hold(creature, None)
        if silent:
            duty.word = True
            note_answered(creature)
        yield creature, turn if silent else None


def _is_still_held(engine: Any, creature: Any) -> bool:
    if creature.duty.asleep or _may_go_on(creature):
        return True
    if creature.is_running and creature.agent.reads_later.will_read:
        return True
    return _waits_for_one_here(engine, creature)


def _waits_for_one_here(engine: Any, creature: Any, stuck: bool = True) -> bool:
    """Whether one on this machine may still write to ``creature``, or works below it.

    Without ``stuck`` one that a restart cut off does not count; nor does one below it
    of which it could read in a turn since.
    """
    unread = stuck and creature.duty.recalled
    return _may_be_written_to(engine, creature, stuck) or _team_works(
        engine, creature, unread
    )


async def _waits_for_elsewhere(engine: Any, creature: Any) -> bool:
    """Whether one on another machine may still write to ``creature``, or works below it."""
    duty = creature.duty
    if any(await at_work_below(engine, creature)):
        duty.unsure_since = None
        return True
    found = await may_write(engine, creature, _hears(engine, creature))
    if found is not None:
        duty.unsure_since = None
        return found
    if duty.unsure_since is None:
        duty.unsure_since = time.monotonic()
    return time.monotonic() - duty.unsure_since < UNSURE_SECONDS


def _is_silent(creature: Any) -> bool:
    """Whether a creature owes an answer, and will have no turn by itself to give it.

    One with more to read or with a question open to the user will.
    """
    duty = creature.duty
    return bool(duty.owes) and not duty.heard and not _has_more_to_do(creature)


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
    return creature.agent.reads_later.will_read or _will_have_a_turn(creature)


def _will_have_a_turn(creature: Any) -> bool:
    """Like :func:`_has_more_to_do`, without the channel messages it reads later."""
    agent = creature.agent
    return bool(agent.has_pending_mid_turn_inputs) or waits_for_user(creature)


def waits_for_user(creature: Any) -> bool:
    """Whether the user has a question of the creature to answer."""
    return bool(creature.agent.output_router.widgets.questions.listed)


def _team_works(engine: Any, creature: Any, stuck: bool = False) -> bool:
    """Whether a creature below this one on this machine is at work.

    With ``stuck`` one that a restart cut off counts too: it may be made to go on.
    """
    graph = engine._topology.graphs.get(creature.graph_id)
    below = descendants(graph, creature.creature_id) if graph is not None else ()
    others = (engine._creatures.get(cid) for cid in below)
    return any(
        one is not None
        and (is_at_work(engine, one) or (stuck and one.is_running and _is_cut_off(one)))
        for one in others
    )


def _hears(engine: Any, creature: Any) -> set[str]:
    """The channels ``creature`` listens to."""
    graph = engine._topology.graphs.get(creature.graph_id)
    edges = graph.listen_edges if graph is not None else {}
    return set(edges.get(creature.creature_id, ()))


def _may_be_written_to(engine: Any, creature: Any, stuck: bool = True) -> bool:
    """Whether another member here of a channel that ``creature`` hears may write on it.

    Its creator does not count, nor without ``stuck`` one that a restart cut off.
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
    return any(
        one is not None and _may_go_on(one) and (stuck or not _is_cut_off(one))
        for one in others
    )


def _may_go_on(creature: Any) -> bool:
    """Whether ``creature`` works or will: when the user answers it or has it go on."""
    if is_working(creature):
        return True
    waits = _is_cut_off(creature) or creature.begins_to_go_on
    return creature.is_running and (waits or _will_have_a_turn(creature))


def _is_cut_off(creature: Any) -> bool:
    """Whether a restart ended the last turn of ``creature`` and it did none since."""
    creature.turn_status()
    return creature.cut_off is not None


def is_working(creature: Any) -> bool:
    """Whether a creature is in a turn that is not over, or one opens now.

    Channel messages that it reads later do not count.
    """
    agent = creature.agent
    return creature.is_running and (
        not agent.turn_over or agent.has_pending_mid_turn_inputs
    )


def is_at_work(engine: Any, creature: Any) -> bool:
    """Whether a creature works, or its creator still has to hear of its work."""
    if creature.status == "busy" or is_working(creature):
        return True
    duty = creature.duty
    if duty.held is not None and not duty.held_for_elsewhere:
        if _waits_for_one_here(engine, creature, stuck=False):
            return True
        # One that waits for nobody any more is about to be told of.
        return not (duty.asleep or _waits_for_one_here(engine, creature))
    return creature.is_running and is_expected(creature)


def may_go_on(creature: Any) -> bool:
    """Whether those who wait for a word of ``creature`` may still get one."""
    return hasattr(creature, "duty") and _may_go_on(creature)


def is_expected(creature: Any) -> bool:
    """Whether its creator may count on a word: it owes one, and is not stuck."""
    duty = creature.duty
    return bool(duty.owes and not duty.failure_told and not duty.heard)


__all__ = [
    "HAS_RESULT",
    "SPAWN_KIND",
    "UNANSWERED",
    "UNANSWERED_SILENT",
    "creator_ids",
    "is_at_work",
    "is_expected",
    "is_told_now",
    "is_working",
    "may_go_on",
    "note_answer",
    "note_answered",
    "note_heard",
    "note_said",
    "note_task",
    "note_told",
    "settled",
    "stands_still",
    "waits_for_user",
]
