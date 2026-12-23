"""What a service of several machines runs on this computer, read at once."""

from collections.abc import Collection
from pathlib import Path
from typing import Any

from kohakuterrarium.session.resume.target import active_resume_graph
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.node.sessions.handles import has_session, session_creatures


def sessions_here(service: Any, session_ids: Collection[str]) -> list[str]:
    """Those of ``session_ids`` that run on this computer."""
    here = local_service(service)
    if here is None:
        return []
    return [sid for sid in session_ids if has_session(here.engine, sid)]


def creatures_here(service: Any, session_ids: Collection[str]) -> list[dict[str, Any]]:
    """The status of the creatures of those sessions that run on this computer."""
    here = local_service(service)
    return [
        creature
        for sid in sessions_here(service, session_ids)
        for creature in session_creatures(here.engine, sid, node_id=here.node_id)
    ]


def is_creature_here(service: Any, creature_id: str) -> bool:
    """Whether this computer runs a creature."""
    here = local_service(service)
    return here is not None and creature_id in here.engine


def running_here(service: Any, path: Path) -> tuple[str, str] | None:
    """The session id and the node of the saved session ``path``, if it runs here."""
    here = local_service(service)
    graph_id = active_resume_graph(here.engine, path) if here is not None else None
    return None if graph_id is None else (graph_id, here.node_id)


def stores_here(service: Any) -> dict[str, SessionStore]:
    """The open files of the sessions that run on this computer, by session."""
    here = local_service(service)
    return {} if here is None else dict(here.engine._session_stores)


__all__ = [
    "creatures_here",
    "is_creature_here",
    "running_here",
    "sessions_here",
    "stores_here",
]
