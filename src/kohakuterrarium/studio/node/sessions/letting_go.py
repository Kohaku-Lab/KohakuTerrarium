"""Have a node let go of the files of sessions that are deleted, stopped or ended."""

from collections.abc import Sequence
from typing import Any

from kohakuterrarium.session.files import session_key
from kohakuterrarium.studio.node.sessions.here import ask_here, runs_here
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_end
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def let_go(service: Any, paths: Sequence[Any], how: str = "deleted") -> list[str]:
    """End the starts and resumes of these files here; the sessions that run with them.

    ``how`` is what becomes of them, which who started or resumed one is told.
    """
    if not paths or not runs_here(service):
        return []
    try:
        asked = {"paths": [str(path) for path in paths], "how": how}
        return await ask_here(service, "sessions.let_go", **asked)
    except NodeLostError as exc:
        logger.info("no node holds the files of a session", error=str(exc))
        return []


@node_op("sessions.let_go")
async def let_go_op(
    service: Any, *, paths: Sequence[str], how: str = "deleted"
) -> list[str]:
    """What :func:`let_go` does, where the engine is."""
    async with one_end(*paths, how=how):
        await _live.end_starts(service.engine, paths, how)
    keys = {session_key(path) for path in paths}
    stores = service.engine._session_stores
    return [sid for sid, store in stores.items() if session_key(store.path) in keys]


__all__ = ["let_go", "let_go_op"]
