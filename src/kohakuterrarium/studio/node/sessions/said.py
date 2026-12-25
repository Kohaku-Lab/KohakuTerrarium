"""What a creature said last."""

from typing import Any

from kohakuterrarium.studio.persistence.session_index.exchange import recent_exchanges
from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("sessions.last_said")
async def last_said(service: Any, *, name: str, creature: str, limit: int) -> str:
    """The beginning of the last answer of a creature; empty when it does not run here."""
    for member in graph_members(service.engine, name):
        if member.name != creature or member.agent is None:
            continue
        conversation = member.agent.controller.conversation
        messages = conversation.snapshot_messages(preserve_pending_tail=True)
        for exchange in recent_exchanges(messages, 1, limit):
            return exchange["reply"]
    return ""


__all__ = ["last_said"]
