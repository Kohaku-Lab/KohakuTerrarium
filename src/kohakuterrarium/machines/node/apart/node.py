"""This computer as the host of a laboratory while its creatures run in another process."""

import asyncio
import secrets
from dataclasses import asdict, replace
from pathlib import Path

from kohakuterrarium.laboratory._internal.door import NodeDoor
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory._internal.transport.loopback import (
    LOOPBACK,
    LoopbackTransport,
)
from kohakuterrarium.machines.node.apart.keeper import (
    ASLEEP,
    BUSY,
    READY,
    STOPPED,
    AtWork,
    NodeKeeper,
    NodeStatus,
    WasDoing,
    nobody_at_work,
    nothing_known,
)
from kohakuterrarium.machines.node.apart.order import FRESH, NodeOrder, Rights
from kohakuterrarium.machines.node.directory import DirectoryEar
from kohakuterrarium.machines.node.host import HostNode, OnJoin
from kohakuterrarium.session.run_state import end_node_boot, new_node_boot
from kohakuterrarium.terrarium.multi_node.bridges import hear_again
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.limits import Limits
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network import host_api

logger = get_logger(__name__)

# The operation that takes changed rights into a running node process.
SET_RIGHTS = "node.set_rights"
SET_PEERS = "node.set_peers"
# The operation that says why a node process has to go on.
STAYS_FOR = "node.stays_for"
STAYS_FOR_SECONDS = 10.0
# Every request names the rights of its account; they are compared this often.
RIGHTS_SECONDS = 1.0


class ApartNode(HostNode):
    """The host of an account, and the process its creatures run in.

    The process starts with :meth:`begin`, or when something needs it; requests wait
    until it is there. ``order`` has what stays the same for every start; ``at_work``
    and ``was_doing`` are those of :class:`NodeKeeper`.
    """

    def __init__(
        self,
        session_dir: str | Path,
        order: NodeOrder,
        *,
        at_work: AtWork = nobody_at_work,
        was_doing: WasDoing = nothing_known,
        version: str = "",
        on_join: OnJoin | None = None,
        while_there: OnJoin | None = None,
    ) -> None:
        super().__init__(
            None,
            session_dir,
            version=version,
            on_join=self._joined,
            while_there=while_there,
        )
        self._after_join = on_join
        self.directory = OwnDirectory(asleep=True)
        self.service.use_node_process(self.directory)
        self._adapters += (DirectoryEar(self.laboratory, self.directory),)
        self._base = order
        self._rights = order.rights
        # The rights somebody asked for last, until they are compared.
        self._wanted: tuple[bool, Limits | None] | None = None
        self._telling: asyncio.Task | None = None
        self._token = ""
        self._boot = ""
        self._door = NodeDoor(LoopbackTransport(), self._host_of)
        self._opening = asyncio.Lock()
        self.keeper = NodeKeeper(
            self.laboratory, self._order, at_work=at_work, was_doing=was_doing
        )
        self.keeper.on_change.append(self._state_changed)
        self.directory.on_change.append(self._sessions_changed)
        self.directory.is_silent = lambda: self.keeper.status.state == BUSY
        self._hearing: asyncio.Task | None = None
        self.laboratory.expect_own_node(self.keeper.ready, lambda: self.keeper.closes)

    async def _host_of(self, token: str) -> HostEngine | None:
        known = bool(self._token) and secrets.compare_digest(token, self._token)
        return self.laboratory if known else None

    async def _order(self, why: str, left_out: tuple[str, ...]) -> NodeOrder:
        # A request can ask for the process while the node still opens.
        await self.open()
        # A token of its own keeps a process of before from coming back.
        self._token = secrets.token_urlsafe(32)
        end_node_boot(self._boot)
        self._boot = new_node_boot()
        return replace(
            self._base,
            port=self._door.server.port,
            token=self._token,
            rights=self._rights,
            why=why,
            boot_id=self._boot,
            brings_back=self._base.brings_back or why != FRESH,
            left_out=left_out,
            has_peers=self.has_workers(),
        )

    async def _joined(self, service: MultiNodeTerrariumService, node_id: str) -> None:
        """Let the creatures here know that there are other machines."""
        self.keeper.wake()
        if self.laboratory.has_own_node:
            try:
                await service.node_call(
                    SET_PEERS, {"has_peers": True}, node=HOST_NODE_ID
                )
            except Exception:
                logger.exception("the node process does not know of other machines")
        if self._after_join is not None:
            await self._after_join(service, node_id)

    async def open(self) -> HostEngine:
        async with self._opening:
            laboratory = await super().open()
            if not self._door.is_open:
                await self._door.open(LOOPBACK, 0)
                host_api.announce(self._door.server.port, host_api.LAB)
            return laboratory

    def has_creatures(self) -> bool:
        return bool(self.directory.creatures())

    async def begin(self) -> None:
        await self.open()
        self.keeper.wake()

    @property
    def is_limited(self) -> bool:
        return self._rights.folders is not None

    @property
    def acts_for_host(self) -> bool:
        return self._rights.host_resources and self._rights.folders is None

    def wake(self) -> None:
        if self.keeper.status.state == ASLEEP and self._membership is not None:
            loop = self._membership.get_loop()
            loop.call_soon_threadsafe(self.keeper.wake)

    def log_paths(self) -> list[Path]:
        return [*self.keeper.log_paths]

    async def stays_for(self) -> list[str]:
        """Why its process has to go on; empty when nothing would be missed."""
        if self.has_workers():
            return ["another machine"]
        if self.keeper.status.state != READY:
            return ["it is not ready"]
        return await self.service.node_call(
            STAYS_FOR, node=HOST_NODE_ID, timeout=STAYS_FOR_SECONDS
        )

    def set_rights(self, host_resources: bool, limits: Limits | None) -> None:
        self._wanted = (host_resources, limits)
        # Before the node is open, the first start tells the rights.
        if self._membership is not None:
            loop = self._membership.get_loop()
            loop.call_soon_threadsafe(self._look_at_rights)

    def _look_at_rights(self) -> None:
        if self._telling is None or self._telling.done():
            self._telling = asyncio.create_task(self._tell_rights())

    async def _tell_rights(self) -> None:
        """Tell the process its rights when they changed, as often as somebody asks."""
        while self._wanted is not None:
            wanted, self._wanted = self._wanted, None
            rights = await asyncio.to_thread(Rights.of, *wanted)
            if rights != self._rights:
                self._rights = rights
                if self.laboratory.has_own_node:
                    try:
                        await self.service.node_call(
                            SET_RIGHTS, asdict(rights), node=HOST_NODE_ID
                        )
                    except Exception:
                        logger.exception("the node process does not know its rights")
            await asyncio.sleep(RIGHTS_SECONDS)

    def _state_changed(self, status: NodeStatus) -> None:
        logger.info("node process", state=status.state, pid=status.pid)
        if status.exit_code is not None and status.pid is None:
            self.record.own_node_ended(self.service)
        self.directory.asleep = status.state == ASLEEP
        if status.pid is None:
            self.directory.is_current = False
        if status.state == STOPPED:
            end_node_boot(self._boot)

    def _sessions_changed(self, _graph_ids: set[str]) -> None:
        """Hear the channels of teams again whose sessions here came back."""
        if self.record.unheard and (self._hearing is None or self._hearing.done()):
            self._hearing = asyncio.create_task(hear_again(self.service))

    async def stop(self) -> None:
        if not self._stopped:
            for task in (self._telling, self._hearing):
                if task is not None:
                    task.cancel()
            await self.keeper.stop()
            async with self._opening:
                if self._door.is_open:
                    host_api.withdraw(self._door.server.port)
                    await self._door.close()
        await super().stop()


__all__ = ["SET_PEERS", "SET_RIGHTS", "ApartNode"]
