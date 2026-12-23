"""Record who started a session, in the file of the node that runs it."""

from typing import TYPE_CHECKING

from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.node.sessions.editing import add_owner
from kohakuterrarium.studio.node.sessions.here import sessions_here
from kohakuterrarium.studio.sessions.handles import Session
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
        if sessions_here(service, [sid]):
            await add_owner(local_service(service), name=sid, owner=owner)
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
