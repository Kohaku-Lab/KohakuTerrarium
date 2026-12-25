"""Describe a graph as plain data, the same on every machine."""

from typing import Any

from kohakuterrarium.session.conversation.continuation import selected_branch_view
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.session.pearls.book import pearl_book
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.studio.manage.unattended import asks_first, started_by
from kohakuterrarium.terrarium.creature.times import agent_times
from kohakuterrarium.studio.persistence.session_index.exchange import recent_exchanges
from kohakuterrarium.studio.persistence.viewer.exchanges import with_times
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.terrarium.creature.screens import screens_of
from kohakuterrarium.terrarium.graph.identity import creature_name_aliases
from kohakuterrarium.terrarium.service.direct import Question, open_questions_of

EXCHANGE = 1500
MADE = 5


def live_exchanges(
    creature: Any, count: int, limit: int = EXCHANGE
) -> list[dict[str, Any]]:
    """The last exchanges of a running creature, the current one included."""
    conversation = creature.agent.controller.conversation
    messages = conversation.snapshot_messages(preserve_pending_tail=True)
    return recent_exchanges(messages, count, limit)


def model_of(agent: Any) -> str:
    """The model of a creature as ``provider/name``, empty for one without a name."""
    name = getattr(agent, "llm_identifier", None)
    return (name() or "") if callable(name) else ""


def newest_pearls(store: Any, name: str, view: dict | None = None) -> dict[str, Any]:
    """How many Pearls a creature made, and the last ones; empty without any."""
    pearls = list_pearls(store, name, view)
    if not pearls:
        return {}
    last = [{"title": one["title"], "kind": one["kind"]} for one in pearls[-MADE:]]
    return {"count": len(pearls), "last": last}


async def timed(agent: Any, exchanges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The last exchanges of a running creature with the time each began."""
    book = pearl_book(agent)
    if book.store is None or not exchanges:
        return exchanges
    return await book.store.run(with_times, book.store, book.creature, exchanges)


async def pearls_of(agent: Any) -> dict[str, Any]:
    """The Pearls of a running creature, as :func:`newest_pearls` tells them."""
    book = pearl_book(agent)
    if book.store is None:
        return {}
    view = selected_branch_view(agent)
    return await book.store.run(newest_pearls, book.store, book.creature, view)


def _question_row(question: Question) -> dict[str, Any]:
    return {
        "id": question.id,
        "text": question.text,
        "tool": question.tool,
        "detail": question.detail,
        "choices": list(question.choices),
    }


def member_row(creature: Any, exchanges: int = 0, limit: int = EXCHANGE) -> dict:
    """One creature: who it is, what it does and what it waits for."""
    questions = open_questions_of(creature)
    waiting = next((one for one in questions if one.waits), None)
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
        "problem": creature.turn_problem,
        "screens": screens_of(creature.agent),
        "times": agent_times(creature.agent),
        "model": model_of(creature.agent),
        "asks": asks_first(creature),
        # A host that does not know ``questions`` reads the one that waits.
        "question": waiting and _question_row(waiting),
        "questions": [
            {
                **_question_row(one),
                "own_words": one.own_words,
                "waits": one.waits,
                "for_user": one.for_user,
            }
            for one in questions
        ],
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


__all__ = [
    "EXCHANGE",
    "graph_row",
    "live_exchanges",
    "member_row",
    "model_of",
    "newest_pearls",
    "pearls_of",
    "timed",
]
