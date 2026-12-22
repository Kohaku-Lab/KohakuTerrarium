"""Record who started a session, in the file of the node that runs it."""

from typing import TYPE_CHECKING

from kohakuterrarium.session.store.owners import add_owners
from kohakuterrarium.studio._runtime import host_engine_or_none
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.registry import get_session_store
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService

logger = get_logger(__name__)


async def record_owner(
    service: "TerrariumService", session: Session, owner: str
) -> None:
    """Note ``owner`` (an opaque name) as the one who started ``session``.

    A session whose owner cannot be saved keeps running without one.
    """
    if not owner:
        return
    sid = session.session_id
    try:
        store = get_session_store(service, sid)
        if store is None:
            engine = host_engine_or_none(service)
            store = getattr(engine, "_session_stores", {}).get(sid)
        if store is not None:
            await store.run(add_owners, store, [owner])
            return
        response = await service._host.request(
            to_node=session.home_node,
            namespace="terrarium.session",
            type="add_owner",
            body={"session_id": sid, "owner": owner},
            timeout=30.0,
        )
        if response.get("ok") is not True:
            raise RuntimeError(str(response.get("error")))
    except Exception as exc:  # noqa: BLE001 - the session itself has started
        logger.warning("session owner not saved", session_id=sid, error=str(exc))


__all__ = ["record_owner"]
