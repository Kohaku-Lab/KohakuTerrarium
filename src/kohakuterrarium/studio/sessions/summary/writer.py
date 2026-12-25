"""Decide whether a session's summary is due and write it.

``summarize`` runs one refresh against a store: it counts the turn, checks the
refresh rule (first turn, every N turns, every compaction, manual), composes
text from the configured source with fallbacks, and stores it. Store calls go
through ``store.run`` so they land on the store's affinity thread.
"""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.studio.identity.session_summary import (
    COMPACTION,
    HEURISTIC,
    LLM,
    OFF,
    SummarySettings,
)
from kohakuterrarium.studio.persistence.session_index.exchange import primary_agent
from kohakuterrarium.studio.persistence.session_index.first_said import first_said_in
from kohakuterrarium.studio.sessions.live.tracking import kept_by
from kohakuterrarium.studio.sessions.summary.record import (
    USER,
    read_summary,
    should_replace,
    tried_at,
    write_summary,
)
from kohakuterrarium.studio.sessions.summary.sources import (
    compaction_text,
    heuristic_text,
    llm_text,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

refusal_of = deferred("kohakuterrarium.llm.recovery.refusal:refusal_of")
logger = get_logger(__name__)

TURN = "turn"
COMPACTED = "compaction"
MANUAL = "manual"
TURNS_KEY = "summary:turns"


def is_due(current: dict, turns: int, every: int, reason: str) -> bool:
    if reason != TURN:
        return True
    if not current:
        return turns >= 1
    return turns - int(current.get("at_turn") or 0) >= every


def count_turns(store: Any, add: int = 0) -> int:
    """The primary agent's finished-turn counter, after adding ``add`` (requires blocking).

    It only grows, so compaction shrinking the conversation never resets it.
    """
    try:
        turns = int(store.state.get(TURNS_KEY) or 0)
    except (KeyError, TypeError, ValueError):
        turns = 0
    if add:
        turns += add
        store.state[TURNS_KEY] = turns
    return turns


def _soon(store: Any, write: Callable[..., Any], *args: Any) -> Any:
    """``write`` committed with what the session writes next, 0.1 seconds later at most."""
    with store.soon():
        return write(*args)


async def compose(
    configured: str,
    messages: list | None,
    compaction: str,
    llm_factory: Callable[[], Any],
    first: str = "",
    failed: Callable[[str], None] | None = None,
    count: Callable[[Any], None] | None = None,
) -> tuple[str, str]:
    """``(text, source)`` from the configured source, falling back toward heuristic.

    ``first`` is what was said first in the session; ``failed`` hears why the model
    did not write it, and ``count`` gets each model that was asked.
    """
    if configured == LLM:
        llm = None
        try:
            llm = llm_factory()
            text = await llm_text(llm, messages, compaction, first) if llm else ""
        except Exception as exc:  # noqa: BLE001 - a failed call falls back
            logger.warning("summary llm call failed", error=str(exc))
            text = ""
            if failed is not None:
                refusal = refusal_of(exc, llm) if llm else None
                failed(refusal.plain() if refusal else str(exc) or type(exc).__name__)
        finally:
            if llm is not None and count is not None:
                count(llm)
        if text:
            return text, LLM
    if configured in (LLM, COMPACTION) and compaction:
        text = compaction_text(compaction)
        if text:
            return text, COMPACTION
    return heuristic_text(messages, first), HEURISTIC


async def summarize(
    store: Any,
    settings: SummarySettings,
    *,
    llm_factory: Callable[[], Any],
    reason: str = TURN,
    agent: str | None = None,
    compaction: str = "",
    new_turns: int = 0,
    failed: Callable[[str], None] | None = None,
    count: Callable[[Any], None] | None = None,
) -> dict | None:
    """Refresh ``store``'s summary if due; returns the written record or None.

    ``agent`` is the agent whose event fired; only the primary agent's turns
    count, ``new_turns`` of them finished since the last call. ``MANUAL``
    regenerates even over a user summary or with the source ``off``. ``failed`` hears
    why the model did not write it, and ``count`` gets each model that was asked.
    """
    meta = await store.run(store.load_meta)
    primary = primary_agent(meta)
    if not primary or (agent is not None and agent != primary):
        return None
    turns = await store.run(_soon, store, count_turns, store, new_turns)
    current = read_summary(meta)
    if settings.source == OFF and reason != MANUAL:
        return None
    if current.get("source") == USER and reason != MANUAL:
        return None
    if not is_due(current, turns, settings.every_n_turns, reason):
        return None
    messages = await store.run(said_with, store, primary)
    configured = LLM if settings.source == OFF else settings.source
    if reason != MANUAL and kept_by(store.path, meta.get("started_by")):
        # What a Gem lives in is not listed, so nobody reads its summary.
        configured = HEURISTIC
    if configured == LLM and not current:
        quick = heuristic_text(messages)
        if quick:
            current = await store.run(
                _soon, store, write_summary, store, quick, HEURISTIC, turns
            )
    first = await store.run(
        first_said_in,
        store,
        meta,
        lambda name: messages if name == primary else said_with(store, name),
    )
    text, source = await compose(
        configured, messages, compaction, llm_factory, first, failed, count
    )
    if not text:
        return None
    if reason != MANUAL and not should_replace(current, source, configured):
        # The better one stays, and the next try comes when it is due again.
        await store.run(tried_at, store, turns)
        return None
    return await store.run(_soon, store, write_summary, store, text, source, turns)
