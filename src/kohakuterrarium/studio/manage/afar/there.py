"""What a machine does for a manager that lives on another one."""

import asyncio
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.session.machines.taken_in import note_taken_in, was_taken_in
from kohakuterrarium.session.unread_mail import until_kept
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.afar.rows import (
    EXCHANGE,
    graph_row,
    pearls_of,
    timed,
)
from kohakuterrarium.studio.manage.changed.folders import changed_since
from kohakuterrarium.studio.manage.unattended import STARTED_BY, started_by, ungate
from kohakuterrarium.studio.manage.watch.ears import tell_ears
from kohakuterrarium.terrarium.multi_node.group.node import RemoteSender
from kohakuterrarium.terrarium.service.direct import (
    answer_approval,
    answer_question,
    close_question,
    open_questions_of,
    question_of,
    waits_with,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.tools.deliver import deliver_direct

_seen = SeenMessages()


@node_op("manage.graphs")
async def graphs(
    service: Any, *, graph_ids: list[str], exchanges: int = 0, limit: int = EXCHANGE
) -> dict[str, dict[str, Any]]:
    """Those of ``graph_ids`` that run here, with their creatures."""
    engine = service.engine
    here = {graph.graph_id for graph in engine.list_graphs()}
    rows = {
        graph_id: graph_row(engine, graph_id, exchanges, limit)
        for graph_id in graph_ids
        if graph_id in here
    }
    if exchanges:
        members = [one for row in rows.values() for one in row["members"]]
        for one in members:
            agent = engine.get_creature(one["id"]).agent
            one["pearls"] = await pearls_of(agent) if agent is not None else {}
            if agent is not None:
                one["exchanges"] = await timed(agent, one["exchanges"])
    return rows


@node_op("manage.changed")
async def changed(
    service: Any, *, folders: list[str], since: float
) -> list[dict[str, Any]]:
    """What was committed and written in folders of this machine after ``since``."""
    return await asyncio.to_thread(changed_since, folders, since)


@node_op("manage.write")
async def write(
    service: Any,
    *,
    creature_id: str,
    text: str,
    sender: str,
    kind: str,
    message_id: str,
) -> dict[str, Any]:
    """Words of a manager to a creature here, which is started if it is stopped.

    A message that is sent again counts once, also when an earlier process got it. The
    answer says what the creature did.
    """
    await service.engine.until_restored(creature_id)
    creature = service.engine.get_creature(creature_id)
    question = question_of(creature)
    busy = (creature.turn_status() or {}).get("state") == "running"
    key = (creature_id, message_id)
    store = getattr(creature.agent, "session_store", None)
    if not await was_taken_in(store, message_id) and key not in _seen:
        with _seen.taking(key):
            if not creature.is_running:
                await service.engine.start(creature_id)
            source = RemoteSender(sender)
            deliver_direct(source, creature, text, kind, other_machine=True)
        note_taken_in(store, message_id)
    await until_kept(creature.agent)
    asks = question is not None and not question.is_approval
    return {
        "busy": busy,
        "asks": waits_with(question) if asks else None,
    }


@node_op("manage.answer")
async def answer(
    service: Any,
    *,
    creature_id: str,
    question_id: str,
    user: str,
    text: str = "",
    allow: bool | None = None,
    close: bool = False,
) -> None:
    """Answer a question in words, decide an approval with ``allow``, or ``close`` it."""
    asked = open_questions_of(service.engine.get_creature(creature_id))
    question = next((one for one in asked if one.id == question_id), None)
    if question is None:
        if close:
            return
        raise NotFoundError("The question has been answered or closed already")
    if close:
        await close_question(question, user=user)
    elif allow is None:
        answer_question(question, text, user=user)
    else:
        answer_approval(question, allow, user=user)


@node_op("manage.ungate")
async def ungate_here(service: Any, *, graph_id: str, mark: dict[str, Any]) -> None:
    """Have nothing wait for an approval in this part of a session a manager started."""
    store = service.engine._session_stores.get(graph_id)
    if store is None:
        return
    if not started_by(store):
        await store.run(store.meta.__setitem__, STARTED_BY, {**mark, "seen": []})
    await ungate(service, graph_id)


@node_op("manage.heard")
async def heard(service: Any, *, paths: list[str] | None, began: bool = False) -> None:
    """Something happened on another machine in the sessions of these files, or in any."""
    tell_ears(service.engine, paths, began=began)


@node_op("manage.letter")
async def letter(
    service: Any, *, name: str, entry: dict[str, Any], message_id: str
) -> bool:
    """Hand on what a creature elsewhere wrote to a manager; whether there is one."""
    key = ("letter", message_id)
    if key in _seen:
        return True
    if not letters.hand_over(service.engine, name, entry):
        return False
    with _seen.taking(key):
        return True


__all__ = ["answer", "graphs", "heard", "letter", "ungate_here", "write"]
