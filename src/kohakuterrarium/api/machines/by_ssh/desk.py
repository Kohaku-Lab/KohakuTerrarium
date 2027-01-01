"""What this server does for machines that come over SSH: they are paired ones."""

import asyncio
import time
from typing import TYPE_CHECKING, Any

from kohakuterrarium.api.machines.hosts import Hosts
from kohakuterrarium.laboratory._internal.handshake import NotYetError
from kohakuterrarium.laboratory.pairing.joined import Joined
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.machines.machines import Machines
    from kohakuterrarium.machines.by_ssh.line import ServerLine
    from kohakuterrarium.machines.by_ssh.record import Server

public_of = deferred("kohakuterrarium.laboratory.pairing.keys:public_of")
read_earlier = deferred("kohakuterrarium.laboratory.pairing.earlier:read_earlier")
shown_of = deferred("kohakuterrarium.laboratory.pairing.earlier:shown_of")

logger = get_logger(__name__)

# Beside the time a machine has to send everything: that in which its work ends.
_ANSWER_S, _SOON_S = 30.0, 0.1


class SshDesk:
    """Pairs a server without a number to compare: the user's own SSH vouches for it."""

    def __init__(self, app_state: Any) -> None:
        self._app = app_state
        self._hosts = Hosts(app_state)

    @property
    def _machines(self) -> "Machines":
        return self._app.remote_access.machines

    async def host_key(self) -> str:
        return public_of(await self._machines.paired.host_key())

    async def knows(self, pairing: str) -> bool:
        return await self._machines.paired.is_known(pairing)

    async def pair(
        self, server: "Server", key: str, address: str, before: list[dict[str, str]]
    ) -> tuple[str, str]:
        kept = [Joined(**one) for one in before]
        shown = read_earlier({"key": key, **shown_of("", key, kept, (), ())})
        machine = await self._machines.paired.pair(
            *(server.name, key, server.account, address, shown),
            is_also=server.pairing or server.before,
        )
        self._machines.note_change()
        return machine.id, machine.name

    async def stays_off(self, server: "Server") -> bool:
        try:
            host = await self._hosts.by_account(server.account)
        except NotYetError:
            return False
        name = server.name
        return host.parted.holds(name) or host.blocked.blocks(name)

    async def let_back(self, server: "Server") -> bool:
        host = await self._hosts.by_account(server.account)
        return host.take_back(server.name)

    async def part(self, server: "Server") -> None:
        host = await self._hosts.by_account(server.account)
        if server.name in host.alive_clients():
            await host.part_client(server.name)
        else:
            host.parted.add(server.name)

    async def hand_over(self, server: "Server", within: float) -> bool:
        host = await self._hosts.by_account(server.account)
        # It is let in a moment before it is one of the clients.
        until = time.monotonic() + _ANSWER_S
        while server.name not in host.alive_clients() and time.monotonic() < until:
            await asyncio.sleep(_SOON_S)
        answer = await host.request(
            to_node=server.name,
            namespace="terrarium.session",
            type="hand_over",
            body={"within": within},
            timeout=within + _ANSWER_S,
        )
        if error := answer.get("error"):
            logger.warning("a server could not hand over", error=str(error))
        return answer.get("taken") is True

    async def serve(self, line: "ServerLine", address: str) -> None:
        await self._machines.serve(line, address)


__all__ = ["SshDesk"]
