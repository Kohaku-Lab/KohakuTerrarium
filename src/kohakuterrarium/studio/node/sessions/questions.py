"""The open questions of running sessions."""

from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.terrarium.service.direct import (
    decline_question,
    open_questions_of,
)
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("sessions.decline_question")
async def decline(service: Any, *, name: str, question: str) -> None:
    """The user's "no, or not now" to a question of any creature of a session."""
    graph_id, _ = require_open_store(service.engine, name)
    for creature in service.engine.list_creatures():
        if creature.graph_id != graph_id:
            continue
        for one in open_questions_of(creature):
            if one.id == question:
                decline_question(one)
                return
    raise NotFoundError("The question has been answered or closed already")
