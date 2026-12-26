"""Session-summary titles for persisted user-audience side conversations."""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.studio.identity.session_summary import OFF, SummarySettings
from kohakuterrarium.studio.persistence.session_index.exchange import flatten_text
from kohakuterrarium.studio.sessions.summary.record import USER, should_replace
from kohakuterrarium.studio.sessions.summary.writer import TURN, compose, is_due

_PRIVATE_INSTRUCTIONS = "[Private context fork instructions]"


def side_messages(messages: list[dict], inherited: Any) -> list[dict]:
    """Only side-thread messages, excluding inherited context and fork instructions."""
    if isinstance(inherited, bool) or not isinstance(inherited, int) or inherited < 0:
        return []
    return [
        message
        for message in messages[inherited:]
        if isinstance(message, dict)
        and not flatten_text(message.get("content"), 2000)
        .lstrip()
        .startswith(_PRIVATE_INSTRUCTIONS)
    ]


def _current(meta: dict) -> dict:
    if not meta.get("title_at_turn") and meta.get("title_source") != USER:
        return {}
    return {
        "text": meta.get("title", ""),
        "source": meta.get("title_source", "heuristic"),
        "at_turn": meta.get("title_at_turn", 0),
    }


def _load(store: Any, parent: str, event: dict) -> tuple[dict, list] | None:
    """What is known of a side conversation that is over, and what was said in it."""
    meta = store.load_subagent_meta(parent, event["name"], event["run"])
    if (
        not meta
        or meta.get("audience") != "user"
        or meta.get("job_id") != event["job_id"]
        or meta.get("side_turn", 1) != event.get("side_turn", 1)
        or meta.get("status") == "running"
    ):
        return None
    known, said = store.load_subagent_run(parent, event["name"], event["run"])
    own = side_messages(said or [], known.get("inherited_message_count"))
    return (meta, own) if said else None


def _write(
    store: Any,
    parent: str,
    event: dict,
    snapshot: tuple[dict, list],
    text: str,
    source: str,
    configured: str,
) -> dict | None:
    """Keep the title, or without ``text`` only that one was tried at this turn."""
    latest = _load(store, parent, event)
    if latest is None:
        return None
    meta, said = latest
    previous, previously_said = snapshot
    if (
        said != previously_said
        or meta.get("inherited_message_count")
        != previous.get("inherited_message_count")
        or (text and not should_replace(_current(meta), source, configured))
    ):
        return None
    meta = {**meta, "title_at_turn": event.get("side_turn", 1)}
    if text:
        meta |= {"title": text, "title_source": source}
    store.save_subagent(parent, event["name"], event["run"], meta)
    return meta


async def summarize_side(
    store: Any,
    settings: SummarySettings,
    *,
    parent: str,
    event: dict,
    llm_factory: Callable[[], Any],
    count: Callable[[Any], None] | None = None,
) -> dict | None:
    """Refresh one side title with the session summary source, model and cadence."""
    if settings.source == OFF:
        return None
    snapshot = await store.run(_load, store, parent, event)
    if snapshot is None:
        return None
    meta, messages = snapshot
    current = _current(meta)
    if meta.get("title_source") == USER or not is_due(
        current, event.get("side_turn", 1), settings.every_n_turns, TURN
    ):
        return None
    if not messages:
        return None
    text, source = await compose(
        settings.source, messages, "", llm_factory, count=count
    )
    if not text or not should_replace(current, source, settings.source):
        text = ""
    written = await store.run(
        _write, store, parent, event, snapshot, text, source, settings.source
    )
    return written if text else None
