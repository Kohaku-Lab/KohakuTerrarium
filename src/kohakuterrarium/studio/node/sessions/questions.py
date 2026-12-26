"""The open questions of running sessions."""

from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.sessions.questions import since_asked_in
from kohakuterrarium.terrarium.service.direct import (
    decline_question,
    open_questions_of,
)
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("sessions.questions_since")
async def questions_since(service: Any, *, name: str) -> dict[str, dict[str, str]]:
    """What became of the work that the open proposals of a session hand in."""
    _, store = require_open_store(service.engine, name)
    return await since_asked_in(store)


@node_op("sessions.decline_question")
async def decline(service: Any, *, name: str, question: str) -> None:
    """The user's "no, or not now" to a question of any creature of a session."""
    for creature in _creatures_of(service, name):
        for one in open_questions_of(creature):
            if one.id == question:
                decline_question(one)
                return
    raise NotFoundError("The question has been answered or closed already")


@node_op("sessions.answer_question")
async def answer(
    service: Any,
    *,
    name: str,
    question: str,
    action: str,
    values: dict[str, Any],
    ts: float,
) -> bool:
    """Whether the user's answer to a question of any creature of a session counts: one
    that came first does, also when it is sent once more."""
    reply = UIReply(question, action, values, timestamp=ts)
    for creature in _creatures_of(service, name):
        router = creature.agent.output_router
        is_open = any(one.id == question for one in open_questions_of(creature))
        if is_open or question in router.widgets.closed_interactions:
            return router.submit_reply_with_status(reply)[0]
    return False


def _creatures_of(service: Any, name: str) -> list[Any]:
    graph_id, _ = require_open_store(service.engine, name)
    creatures = service.engine.list_creatures()
    return [creature for creature in creatures if creature.graph_id == graph_id]
