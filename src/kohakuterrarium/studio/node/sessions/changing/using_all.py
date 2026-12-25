"""A session from elsewhere gets all that its file names, when the user says so."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.foreign.left_out import parts_left_out, parts_to_allow
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.own.parts import add_seals, sealed_in
from kohakuterrarium.session.own.seals import whose
from kohakuterrarium.studio.node.sessions.changing.reloading import reloading
from kohakuterrarium.studio.node.sessions.changing.rereading import is_at_work
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_resume
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _members(engine: Any, session_id: str) -> list[Any]:
    """The creatures of a session of which none is at work."""
    graph = engine.get_graph(session_id)
    members = [engine.get_creature(cid) for cid in graph.creature_ids]
    if any(is_at_work(creature) for creature in members):
        raise ConflictError("A creature of the session is still at work")
    return members


@node_op("sessions.use_all_parts")
async def use_all_parts(service: Any, *, session_id: str) -> dict[str, Any]:
    """Load the session again with what was left out of it; it stays so.

    The conversation, the ids and the team stay. Raises :class:`ConflictError` while a
    creature works.
    """
    engine = service.engine
    session_id, store = require_open_store(engine, session_id)
    if not any(parts_left_out(one.agent) for one in _members(engine, session_id)):
        return {"session_id": session_id}
    path = Path(store.path)
    with reloading(engine, session_id):
        async with one_resume(path):
            await stop_session(service, session_id=session_id)
            try:
                session = await resume_session(service, path, use_all_parts=True)
            except BaseException:
                logger.exception("Session not loaded with all parts", path=str(path))
                await resume_session(service, path)
                raise
    return {"session_id": session.session_id}


@node_op("sessions.allow_parts")
async def allow_parts(service: Any, *, session_id: str) -> dict[str, Any]:
    """Note in the session that all that was left out of it may be used.

    It is used from the next resume on. Raises :class:`ConflictError` while a creature
    works.
    """
    session_id, store = require_open_store(service.engine, session_id)
    left: dict[bool, set[str]] = {True: set(), False: set()}
    for creature in _members(service.engine, session_id):
        found = {part.fingerprint for part in parts_to_allow(creature.agent)}
        left[limits_of(creature.agent) is not None] |= found
    for limited, fingerprints in left.items():
        await store.run(add_seals, store, sorted(fingerprints), limited=limited)
    return {"left_out": any(left.values())}


@node_op("sessions.sealed_parts")
async def sealed_parts(service: Any, *, said: dict[str, Any]) -> list[str]:
    """The fingerprints among ``said``, the seals of a session, that are of this node."""
    owner = whose(service.engine.session_dir or "")
    return sorted(await asyncio.to_thread(sealed_in, said, owner))


__all__ = ["allow_parts", "sealed_parts", "use_all_parts"]
