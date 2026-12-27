"""Quoted-exchange builder: the last few prompts and replies of a session.

Backs the history-row accordion and the viewer overview. Reads the saved
conversation snapshot of one agent (the primary one by default).
"""

from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session import run_state
from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.lock import is_open_elsewhere
from kohakuterrarium.studio.persistence.session_index.exchange import (
    primary_agent,
    recent_exchanges,
    saved_summary,
)
from kohakuterrarium.terrarium.session.joined_name import title_in_meta

EXCHANGE_TEXT_LIMIT = 2000
MAX_EXCHANGES = 20


def with_times(
    store: SessionStore, agent: str, exchanges: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """``exchanges`` with ``at``, when its turn began, where the record says it."""
    if not exchanges:
        return exchanges
    _, tally = store.usage_events(agent)
    began = {turn: start for turn, _, _, start, _ in tally.rows()}
    return [{**one, "at": began.get(one["turn"])} for one in exchanges]


def build_exchanges_payload(
    store: SessionStore,
    session_name: str,
    *,
    agent: str | None = None,
    limit: int = 3,
) -> dict[str, Any]:
    """``{session_name, agent, title, summary, stop_reason, turn_count, exchanges}``."""
    meta = store.load_meta()
    agents = list(meta.get("agents") or [])
    if agent is not None and agent not in agents:
        raise NotFoundError(f"Agent not found in session: {agent}")
    agent = agent or primary_agent(meta)
    messages = said_with(store, agent) if agent else None
    every = recent_exchanges(messages, len(messages or []), EXCHANGE_TEXT_LIMIT)
    count = max(1, min(int(limit), MAX_EXCHANGES))
    summary = saved_summary(meta)
    ended = run_state.saved_stop_reason({**meta, "node_id": meta.get("on_node")})
    if ended == run_state.STOP_CRASH and is_open_elsewhere(store.path):
        ended = run_state.STOP_ELSEWHERE
    return {
        "session_name": session_name,
        "agent": agent,
        "agents": agents,
        "title": title_in_meta(meta),
        "summary": summary["text"],
        "summary_source": summary["source"],
        "stop_reason": ended,
        "turn_count": every[-1]["turn"] if every else 0,
        "exchanges": every[-count:],
    }
