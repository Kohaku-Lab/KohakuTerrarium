"""Describe a graph as plain data, the same on every machine."""

from typing import Any

from kohakuterrarium.external.types import is_guest
from kohakuterrarium.studio.manage.unattended import started_by
from kohakuterrarium.studio.persistence.session_index.exchange import recent_exchanges
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.terrarium.graph.identity import creature_name_aliases
from kohakuterrarium.terrarium.service.direct import question_of

EXCHANGE = 1500


def live_exchanges(
    creature: Any, count: int, limit: int = EXCHANGE
) -> list[dict[str, Any]]:
    """The last exchanges of a running creature, the current one included."""
    conversation = creature.agent.controller.conversation
    messages = conversation.snapshot_messages(preserve_pending_tail=True)
    return recent_exchanges(messages, count, limit)


def member_row(creature: Any, exchanges: int = 0, limit: int = EXCHANGE) -> dict:
    """One creature: who it is, what it does and what it waits for."""
    question = question_of(creature)
    return {
        "id": creature.creature_id,
        "name": creature.name,
        "graph_id": creature.graph_id,
        "aliases": sorted(creature_name_aliases(creature)),
        "former_ids": list(getattr(creature, "former_ids", ())),
        "privileged": bool(creature.is_privileged),
        "guest": is_guest(creature),
        "running": creature.is_running,
        "turn": creature.turn_status() or {},
        "question": question
        and {
            "id": question.id,
            "text": question.text,
            "tool": question.tool,
            "detail": question.detail,
            "choices": list(question.choices),
        },
        "exchanges": (
            live_exchanges(creature, exchanges, limit)
            if exchanges and creature.agent is not None
            else []
        ),
    }


def graph_row(
    engine: Any, graph_id: str, exchanges: int = 0, limit: int = EXCHANGE
) -> dict[str, Any]:
    """The part of a session that runs in ``engine``."""
    store = engine._session_stores.get(graph_id)
    return {
        "folder": session_pwd(engine, graph_id) or "",
        "channels": sorted(engine.get_graph(graph_id).channels),
        "started_by": started_by(store) if store is not None else {},
        "members": [
            member_row(creature, exchanges, limit)
            for creature in engine.list_creatures()
            if creature.graph_id == graph_id
        ],
    }


__all__ = ["EXCHANGE", "graph_row", "live_exchanges", "member_row"]
