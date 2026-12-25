"""Let ``/fork`` copy a whole team from any of its machines: the host has all its files."""

from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.client import (
    RequestRefusedError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.protocols import LabNode, LabRegistrar
from kohakuterrarium.terrarium.service.node.link import pack_error, unpack_error
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

fork_whole_team = deferred(
    "kohakuterrarium.studio.sessions.cluster.fork_command:fork_whole_team"
)

logger = get_logger(__name__)

NAMESPACE = "studio.fork"
TEAM = "team"

# It waits for what the other machines wrote last, and copies every file.
FORK_SECONDS = 600.0


class StudioForkHostAdapter:
    """Forks on the host; the asking machine is the one its connection names."""

    def __init__(self, service: Any, session_dir: Path, lab_node: LabRegistrar) -> None:
        self._service = service
        self._session_dir = session_dir
        self._node = lab_node
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def detach(self) -> None:
        self._node.unregister_app_extension(NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        body = msg.body or {}
        try:
            forked = await fork_whole_team(
                self._service,
                self._session_dir,
                msg.sender_node,
                creature_id=body["creature_id"],
                event_id=body.get("event_id"),
                name=body.get("name"),
            )
        except Exception as exc:  # noqa: BLE001 - it is the answer to who typed it
            logger.warning("Fork failed", error=str(exc), exc_info=True)
            return {"failed": pack_error(exc)}
        return {"forked": forked}


class StudioForkLink:
    """The way of ``/fork`` from the engine a creature runs in to the host."""

    def __init__(self, engine: Any, lab_node: LabNode) -> None:
        self._engine = engine
        self._node = lab_node
        engine._fork_link = self

    def detach(self) -> None:
        if getattr(self._engine, "_fork_link", None) is self:
            self._engine._fork_link = None

    async def fork(
        self, creature_id: str, event_id: int | None, name: str | None
    ) -> dict[str, Any] | None:
        """Fork the team of a creature; None when its own session is all there is to copy.

        The errors of the host arrive as their own class.
        """
        body = {"creature_id": creature_id, "event_id": event_id, "name": name}
        try:
            reply = await self._node.request(
                to_node=HOST_NODE_ID,
                namespace=NAMESPACE,
                type=TEAM,
                body=body,
                timeout=FORK_SECONDS,
            )
        except (RequestRefusedError, ServiceNotAvailableError) as exc:
            logger.info("the host does not fork teams", reason=str(exc))
            return None
        if "failed" in reply:
            raise unpack_error(reply["failed"])
        return reply["forked"]


__all__ = ["NAMESPACE", "StudioForkHostAdapter", "StudioForkLink"]
