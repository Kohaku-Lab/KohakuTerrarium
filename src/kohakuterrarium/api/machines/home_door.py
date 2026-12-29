"""The door of the home network, where a machine shows the pass code."""

from typing import Any

from kohakuterrarium.api.machines.hosts import Hosts
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.handshake import refuse
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.protocol import HelloPayload
from kohakuterrarium.laboratory._internal.transport.base import Connection
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class HomeDoor(Door):
    """Keeps the name of a paired machine for that one, also when it is off or removed."""

    def __init__(self, app_state: Any) -> None:
        super().__init__(WebSocketTransport(), Hosts(app_state).by_token)
        self._app = app_state

    async def _let_in(
        self, host: HostEngine, conn: Connection, hello: HelloPayload
    ) -> None:
        remote = getattr(self._app, "remote_access", None)
        if remote is None or not await remote.machines.paired.keeps_name(
            host, hello.client_name, hello.machine
        ):
            await host.accept(conn, hello)
            return
        host.note_code(hello)
        logger.warning(
            "rejecting client: a paired machine has this name",
            client_name=hello.client_name,
        )
        detail = "a machine that was paired has this name"
        await refuse(conn, hello, reason="name_conflict", detail=detail)


__all__ = ["HomeDoor"]
