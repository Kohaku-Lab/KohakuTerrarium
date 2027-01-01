"""The views of a session, by name: built from an open store or from a file."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.files.known_as import file_name_of, title_in
from kohakuterrarium.studio.persistence.viewer.calls import build_call_payload
from kohakuterrarium.studio.persistence.viewer.events import build_events_payload
from kohakuterrarium.studio.persistence.viewer.exchanges import build_exchanges_payload
from kohakuterrarium.studio.persistence.viewer.export import build_export
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.persistence.viewer.subagents import (
    build_subagent_conversation_payload,
    build_subagent_runs_payload,
)
from kohakuterrarium.studio.persistence.viewer.summary import (
    build_subagent_usage,
    build_summary_payload,
)
from kohakuterrarium.studio.persistence.viewer.timeline import build_timeline_payload
from kohakuterrarium.studio.persistence.viewer.tree import build_tree_payload
from kohakuterrarium.studio.persistence.viewer.turns import build_turns_payload


@dataclass(frozen=True)
class View:
    """``build(store, session_name, **args)``; ``whole_log`` reads every event."""

    build: Callable[..., dict[str, Any]]
    whole_log: bool = True


def _export(store: SessionStore, name: str, *, format: str, agent: str | None) -> dict:
    content_type, body = build_export(store, name, format, agent)
    name = file_name_of(title_in(store), name)
    return {"name": name, "content_type": content_type, "body": body}


VIEWS: dict[str, View] = {
    "call": View(build_call_payload, whole_log=False),
    "events": View(build_events_payload),
    "exchanges": View(build_exchanges_payload, whole_log=False),
    "export": View(_export),
    "subagent_conversation": View(build_subagent_conversation_payload, whole_log=False),
    "subagent_runs": View(build_subagent_runs_payload, whole_log=False),
    "subagent_usage": View(build_subagent_usage, whole_log=False),
    "summary": View(build_summary_payload),
    "timeline": View(build_timeline_payload),
    "tree": View(build_tree_payload, whole_log=False),
    "turns": View(build_turns_payload),
}


def view_named(name: str) -> View:
    found = VIEWS.get(name)
    if found is None:
        raise InvalidRequestError(f"unknown session view {name!r}")
    return found


def read_view(path: Path, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Build a view of a saved session; opens and closes the file (blocking)."""
    view = view_named(name)
    store = SessionStore.open_to_read(path)
    try:
        return view.build(store, normalize_session_stem(path), **args)
    finally:
        store.close(update_status=False)


def read_views(path: Path, asked: Iterable[tuple[str, dict[str, Any]]]) -> list[dict]:
    """Several views of a saved session, each with its arguments, from one opening of the
    file (blocking)."""
    store = SessionStore.open_to_read(path)
    try:
        stem = normalize_session_stem(path)
        return [view_named(name).build(store, stem, **args) for name, args in asked]
    finally:
        store.close(update_status=False)


__all__ = ["VIEWS", "View", "read_view", "read_views", "view_named"]
