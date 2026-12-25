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
from kohakuterrarium.terrarium.graph.topology import GraphTopology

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
    if not creator or not hasattr(target, "owes_answer"):
        return
    if kind != SPAWN_KIND and getattr(source, "creature_id", None) != creator:
        return
    if target.owes_answer is None:
        _note(target, owes=True)
    _is_written_to(target)


def note_answer(engine: Any, creature: Any, reached: str) -> bool:
    """``creature`` wrote to the one ``reached``, by id, or by name to another machine.

    Returns whether that is the answer its creator waited for.
    """
    if not _is_creator(engine, creature, {reached}):
        return False
    owed = bool(creature.owes_answer)
    creature.duty.held, creature.duty.word = None, True
    note_answered(creature)
    return owed


def note_said(
    engine: Any, creature: Any, listeners: set[str], at_once: set[str]
) -> None:
    """``creature`` writes on a channel that ``listeners`` hear, and ``at_once`` read now.

    What its creator reads only later is no word to it.
    """
    if _is_creator(engine, creature, at_once):
        creature.duty.speaks = creature.duty.word = True
    for one in map(engine._creatures.get, listeners):
        if getattr(one, "parent_creature_id", None) == creature.creature_id:
            _is_written_to(one)


def _is_written_to(creature: Any) -> None:
    """Its creator wrote to ``creature``: what it does from here on is not told yet."""
    duty = creature.duty
    heard, duty.speaks = duty.heard or duty.speaks, False
    duty.word = False
    _note(creature, heard=heard)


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
    before = _known(creature)
    if owes is not None:
        creature.owes_answer = owes
    if told is not None:
        creature.failure_told = told
    if heard is not None:
        creature.duty.heard = heard
    after = _known(creature)
    keep = getattr(creature.agent, "keep_first_task", None)
    if after != before and keep is not None:
        keep(after)


def _known(creature: Any) -> dict[str, bool | None]:
    return {
        "owes_answer": creature.owes_answer,
        "failure_told": creature.failure_told,
        "answer_heard": creature.duty.heard,
    }


async def is_told_now(
    engine: Any, creature: Any, turn: dict[str, Any], problem: str, worked: bool
) -> bool:
    """Whether the creator would learn of the end of this ``turn`` in no other way.

    ``problem`` says that the turn was cut short, ``worked`` that it called tools. A
    turn after which others may still write to the creature is kept for :func:`settled`.
    """
    duty, told_before = creature.duty, creature.failure_told
    heard = duty.speaks or (duty.heard and not worked)
    duty.speaks, duty.held = False, None
    _note(creature, told=bool(problem), heard=heard)
    if problem:
        due = not told_before
    else:
        due = await _is_silent(engine, creature)
        if due and _may_be_written_to(engine, creature):
            due, duty.held = False, turn
    if due:
        duty.word = True
        note_answered(creature)
    return due


async def settled(engine: Any) -> AsyncIterator[dict[str, Any]]:
    """The kept turns of those to whom nobody will write any more."""
    for cid, creature in list(engine._creatures.items()):
        duty = getattr(creature, "duty", None)
        turn = getattr(duty, "held", None)
        if turn is None or works(creature) or _may_be_written_to(engine, creature):
            continue
        if creature.agent.reads_later.will_read:
            continue
        silent = await _is_silent(engine, creature)
        if duty.held is not turn or engine._creatures.get(cid) is not creature:
            continue
        duty.held = None
        if silent:
            duty.word = True
            note_answered(creature)
            yield turn


async def _is_silent(engine: Any, creature: Any) -> bool:
    """Whether a creature that owes an answer has nothing left that it waits for itself.

    One with more to read, with a question open to the user, or with creatures below it
    that work or are waited for themselves, is not done.
    """
    if not creature.owes_answer or creature.duty.heard:
        return False
    if any(await _at_work_elsewhere(engine, creature)):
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
    waits = agent.has_pending_mid_turn_inputs or agent.reads_later.will_read
    return waits or waits_for_user(creature)


def waits_for_user(creature: Any) -> bool:
    """Whether the user has a question of the creature to answer."""
    return bool(creature.agent.output_router.widgets.questions.listed)


def _team_works(engine: Any, creature: Any) -> bool:
    """Whether a creature below this one on this machine is at work."""
    graph = engine._topology.graphs.get(creature.graph_id)
    below = descendants(graph, creature.creature_id) if graph is not None else ()
    others = (engine._creatures.get(cid) for cid in below)
    return any(one is not None and is_at_work(one) for one in others)


def _may_be_written_to(engine: Any, creature: Any) -> bool:
    """Whether another member of a channel that ``creature`` hears is at work.

    Its creator does not count.
    """
    graph = engine._topology.graphs.get(creature.graph_id)
    if graph is None:
        return False
    hears = set(graph.listen_edges.get(creature.creature_id, ()))
    itself = (creature.creature_id, creature.parent_creature_id)
    others = (
        engine._creatures.get(cid)
        for cid, on in graph.send_edges.items()
        if cid not in itself and hears & set(on)
    )
    return any(one is not None and works(one) for one in others)


async def _at_work_elsewhere(engine: Any, creature: Any) -> list[bool]:
    """Whether each creature below this one on another machine is at work.

    One on a machine that is away or does not answer is left out.
    """
    return [
        one["status"] == "busy" or (one["status"] == "idle" and one["owes_answer"])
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


def works(creature: Any) -> bool:
    """Whether a creature is in a turn that is not over, or one opens now.

    Channel messages that it reads later do not count.
    """
    agent = creature.agent
    return creature.is_running and (
        not agent.turn_over or agent.has_pending_mid_turn_inputs
    )


def is_at_work(creature: Any) -> bool:
    """Whether a creature works, or its creator still has to hear of its work."""
    if creature.status == "busy" or works(creature):
        return True
    return creature.is_running and is_expected(creature)


def is_expected(creature: Any) -> bool:
    """Whether its creator may count on a word: it owes one, and is not stuck."""
    if not getattr(creature, "owes_answer", False) or creature.failure_told:
        return False
    return not creature.duty.heard


__all__ = [
    "HAS_RESULT",
    "SPAWN_KIND",
    "UNANSWERED",
    "UNANSWERED_SILENT",
    "creator_ids",
    "is_at_work",
    "is_expected",
    "is_told_now",
    "note_answer",
    "note_answered",
    "note_said",
    "note_task",
    "note_told",
    "settled",
    "stands_still",
    "team_elsewhere",
    "waits_for_user",
    "works",
]
