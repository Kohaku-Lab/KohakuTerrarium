"""Have a node let go of the files of sessions that are about to be deleted."""

from collections.abc import Sequence
from typing import Any

from kohakuterrarium.session.files import session_key
from kohakuterrarium.studio.node.sessions.here import ask_here, runs_here
from kohakuterrarium.studio.persistence.one_resume import one_deletion
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def let_go(service: Any, paths: Sequence[Any]) -> list[str]:
    """End the starts and resumes of these files here; the sessions that run with them."""
    if not paths or not runs_here(service):
        return []
    try:
        return await ask_here(service, "sessions.let_go", paths=[str(p) for p in paths])
    except NodeLostError as exc:
        logger.info("no node holds the files of a session", error=str(exc))
        return []


@node_op("sessions.let_go")
async def let_go_op(service: Any, *, paths: Sequence[str]) -> list[str]:
    """What :func:`let_go` does, where the engine is.

    Who started or resumed one of them hears that the session was deleted.
    """
    async with one_deletion(*paths):
        await _live.end_starts(paths)
    keys = {session_key(path) for path in paths}
    stores = service.engine._session_stores
    return [sid for sid, store in stores.items() if session_key(store.path) in keys]


__all__ = ["let_go", "let_go_op"]
